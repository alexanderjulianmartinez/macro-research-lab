"""Official US economic release calendar.

Distinctions kept explicit (see docs/release-calendar.md):
- scheduled_at_utc / scheduled_local_et: what the agency planned. Not proof that anything was published then.
- previous_scheduled_at + release_schedule_history: revised dates are preserved, never overwritten silently.
- actual_published_at: NULL unless a source explicitly states the publication time.
- first_observed_at (computed): when *we* first stored a new/revised observation for a linked indicator after the
  scheduled time. An upper bound on availability, not a publication timestamp.
- reference_period: only as stated by the agency; NULL otherwise.
- Only current/upcoming schedules are stored (from ~5 weeks back); no historical schedule is reconstructed.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from macro_lab import config
from macro_lab.http import SourceError, client, request
from macro_lab.sources import schedules as S
from macro_lab.store import Store, archive_raw, utcnow

LOOKBACK_DAYS = 35
OBSERVE_WINDOW_DAYS = 7  # for releases without a stated reference period

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS release_schedule (
    release_id VARCHAR PRIMARY KEY,
    source_agency VARCHAR NOT NULL,
    data_source VARCHAR NOT NULL,          -- ingestion source the release feeds (bls, bea, census, dol, fed, treasury)
    release_name VARCHAR NOT NULL,
    indicator_keys VARCHAR NOT NULL,       -- JSON list of registry keys
    reference_period VARCHAR,              -- as stated by the agency ('YYYY-MM' / 'YYYY-Qn'); NULL if not stated
    scheduled_at_utc TIMESTAMP NOT NULL,
    scheduled_local_et VARCHAR NOT NULL,
    schedule_basis VARCHAR NOT NULL,       -- official_calendar | official_rule
    feed VARCHAR NOT NULL,
    source_url VARCHAR NOT NULL,
    notes VARCHAR,
    actual_published_at TIMESTAMP,         -- only when a source explicitly states it
    previous_scheduled_at TIMESTAMP,       -- last different scheduled time, when the date was revised
    withdrawn_at TIMESTAMP,                -- set when a future entry disappears from its feed (kept, not deleted)
    first_seen_at TIMESTAMP NOT NULL,
    last_seen_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS release_schedule_history (
    release_id VARCHAR NOT NULL,
    scheduled_at_utc TIMESTAMP NOT NULL,
    schedule_basis VARCHAR NOT NULL,
    feed VARCHAR NOT NULL,
    seen_at TIMESTAMP NOT NULL,            -- first time this version of the schedule was seen
    PRIMARY KEY (release_id, seen_at)
);
"""


def ensure_schema(store: Store) -> None:
    if getattr(store, "read_only", False):
        return
    store.con.execute(SCHEMA_SQL)


# ---------------------------------------------------------------- upsert
def upsert(
    store: Store,
    releases: list[S.ScheduledRelease],
    feed: str,
    seen_at: datetime | None = None,
    reconcile: bool = True,
) -> dict[str, int]:
    """Insert/update one feed's releases. Date changes are appended to history; future entries of the same feed that
    vanished are marked withdrawn (never deleted)."""
    ensure_schema(store)
    seen_at = seen_at or utcnow()
    counts = {"new": 0, "rescheduled": 0, "unchanged": 0, "withdrawn": 0}
    ids = set()
    for r in releases:
        if r.release_id in ids:
            continue
        ids.add(r.release_id)
        row = store.con.execute(
            "SELECT scheduled_at_utc, schedule_basis, feed FROM release_schedule WHERE release_id=?",
            [r.release_id],
        ).fetchone()
        sched = r.scheduled_utc
        if row is None:
            store.con.execute(
                "INSERT INTO release_schedule VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,?,?)",
                [
                    r.release_id,
                    r.source_agency,
                    r.data_source,
                    r.release_name,
                    json.dumps(r.indicator_keys),
                    r.reference_period,
                    sched,
                    r.scheduled_local_text,
                    r.schedule_basis,
                    feed,
                    r.source_url,
                    r.notes,
                    r.actual_published_at,
                    seen_at,
                    seen_at,
                ],
            )
            store.con.execute(
                "INSERT INTO release_schedule_history VALUES (?,?,?,?,?)",
                [r.release_id, sched, r.schedule_basis, feed, seen_at],
            )
            counts["new"] += 1
            continue
        old_sched, old_basis, old_feed = row
        if old_basis == "official_calendar" and r.schedule_basis == "official_rule":
            continue  # a published calendar date always outranks a standing rule
        if old_sched != sched:
            store.con.execute(
                """UPDATE release_schedule SET scheduled_at_utc=?, scheduled_local_et=?, previous_scheduled_at=?,
                   schedule_basis=?, feed=?, source_url=?, release_name=?, notes=?, last_seen_at=?, withdrawn_at=NULL
                   WHERE release_id=?""",
                [
                    sched,
                    r.scheduled_local_text,
                    old_sched,
                    r.schedule_basis,
                    feed,
                    r.source_url,
                    r.release_name,
                    r.notes,
                    seen_at,
                    r.release_id,
                ],
            )
            store.con.execute(
                "INSERT INTO release_schedule_history VALUES (?,?,?,?,?)",
                [r.release_id, sched, r.schedule_basis, feed, seen_at],
            )
            counts["rescheduled"] += 1
        else:
            store.con.execute(
                """UPDATE release_schedule SET last_seen_at=?, withdrawn_at=NULL, schedule_basis=?, feed=?,
                   release_name=?, notes=? WHERE release_id=?""",
                [seen_at, r.schedule_basis, feed, r.release_name, r.notes, r.release_id],
            )
            counts["unchanged"] += 1
        # Linkage metadata (which ingestion source/indicators a release feeds) is ours, not the agency's: keep current.
        store.con.execute(
            "UPDATE release_schedule SET data_source=?, indicator_keys=? WHERE release_id=?",
            [r.data_source, json.dumps(r.indicator_keys), r.release_id],
        )
        if r.actual_published_at is not None:
            store.con.execute(
                "UPDATE release_schedule SET actual_published_at=? WHERE release_id=?",
                [r.actual_published_at, r.release_id],
            )
    if reconcile:
        stale = store.con.execute(
            "SELECT release_id FROM release_schedule WHERE feed=? AND scheduled_at_utc > ? AND withdrawn_at IS NULL",
            [feed, seen_at],
        ).fetchall()
        for (rid,) in stale:
            if rid not in ids:
                store.con.execute(
                    "UPDATE release_schedule SET withdrawn_at=? WHERE release_id=?", [seen_at, rid]
                )
                counts["withdrawn"] += 1
    return counts


# ---------------------------------------------------------------- fetch
def _get(c, url: str) -> str:
    r = request(c, "GET", url)
    if r.status_code != 200:
        raise SourceError(f"HTTP {r.status_code} for {url}")
    archive_raw("calendar", url.split("//", 1)[1].split("/", 1)[0].replace(".", "_"), r.content)
    return r.text


def _window(releases: list[S.ScheduledRelease], today: date) -> list[S.ScheduledRelease]:
    cutoff = today - timedelta(days=LOOKBACK_DAYS)
    return [r for r in releases if r.scheduled_et.date() >= cutoff]


def refresh_calendar(store: Store, today: date | None = None) -> list[str]:
    """Fetch every official calendar; each feed is independent. Returns human-readable notes."""
    ensure_schema(store)
    today = today or datetime.now(S.ET).date()
    notes: list[str] = []

    def run(feed: str, fn: Callable[[], list[S.ScheduledRelease]]) -> None:
        try:
            rel = _window(fn(), today)
            c = upsert(store, rel, feed)
            notes.append(
                f"{feed}: {len(rel)} releases (new={c['new']}, rescheduled={c['rescheduled']}, "
                f"withdrawn={c['withdrawn']})"
            )
        except Exception as e:  # recorded; other feeds continue
            notes.append(f"{feed}: ERROR {type(e).__name__}: {e}")

    covered: dict[str, set[str]] = {"h41": set(), "g17": set(), "g19": set()}
    with client() as c:
        run("bea_ics", lambda: S.bea_releases(_get(c, S.BEA_ICS_URL)))
        run("census_calendar", lambda: S.census_releases(_get(c, S.CENSUS_URL)))
        run("fomc_calendar", lambda: S.fomc_releases(_get(c, S.FOMC_URL)))

        def statcal() -> list[S.ScheduledRelease]:
            rel, cov = S.fed_statcal_releases(_get(c, S.FED_STATCAL_URL))
            covered.update(cov)
            return rel

        run("fed_statcal", statcal)
        run("fed_g17_dates", lambda: S.g17_releases(_get(c, S.FED_G17_URL)))
        run("treasurydirect", lambda: S.treasury_auctions(_get(c, S.TREASURYDIRECT_URL)))
    run("fed_h41_rule", lambda: S.h41_rule(today, covered["h41"]))
    run("dol_rule", lambda: S.dol_rule(today))
    bls_file = config.data_dir() / "calendars" / "bls.ics"
    if bls_file.exists():
        run("bls_ics_import", lambda: S.bls_releases(bls_file.read_text()))
    else:
        notes.append(
            f"bls: not fetched — bls.gov refuses automated clients (HTTP 403). Save the BLS schedule ICS "
            f"({S.BLS_SCHEDULE_URL}) to {bls_file} to import it."
        )
    return notes


# ---------------------------------------------------------------- query + status
def _period_start(p: str | None) -> date | None:
    if not isinstance(p, str) or not p:  # NULL arrives from pandas as NaN
        return None
    if "-Q" in p:
        y, q = p.split("-Q")
        return date(int(y), 3 * (int(q) - 1) + 1, 1)
    y, m = p.split("-")
    return date(int(y), int(m), 1)


def _first_observed(
    store: Store, keys: list[str], scheduled: datetime, period: str | None, now: datetime
) -> datetime | None:
    if not keys:
        return None
    ph = ",".join("?" * len(keys))
    ps = _period_start(period)
    if ps is not None:
        sql = (
            f"SELECT min(observed_at) FROM observations WHERE series_key IN ({ph}) AND period = ? "
            "AND change_kind IN ('new','revision') AND observed_at >= ? AND observed_at <= ?"
        )
        params = [*keys, ps, scheduled, now]
    else:
        sql = (
            f"SELECT min(observed_at) FROM observations WHERE series_key IN ({ph}) "
            "AND change_kind IN ('new','revision') AND observed_at >= ? AND observed_at < ? AND observed_at <= ?"
        )
        params = [*keys, scheduled, scheduled + timedelta(days=OBSERVE_WINDOW_DAYS), now]
    row = store.con.execute(sql, params).fetchone()
    return row[0] if row and row[0] is not None else None


def releases(store: Store, start: datetime, end: datetime, now: datetime | None = None) -> pd.DataFrame:
    """Releases scheduled in [start, end) (naive UTC) with status computed as of `now` (naive UTC)."""
    ensure_schema(store)
    now = now or utcnow()
    df = store.con.execute(
        "SELECT * FROM release_schedule WHERE scheduled_at_utc >= ? AND scheduled_at_utc < ? ORDER BY scheduled_at_utc, release_id",
        [start, end],
    ).df()
    if df.empty:
        return df.assign(status=pd.Series(dtype=str), first_observed_at=pd.Series(dtype="datetime64[ns]"))
    statuses, observed = [], []
    for _, r in df.iterrows():
        keys = json.loads(r["indicator_keys"])
        sched = pd.Timestamp(r["scheduled_at_utc"]).to_pydatetime()
        fo = None
        if pd.notna(r["withdrawn_at"]):
            st = "withdrawn"
        elif sched > now:
            st = "scheduled"
        elif not keys:
            st = "unlinked"
        else:
            fo = _first_observed(store, keys, sched, r["reference_period"], now)
            st = "observed" if fo is not None else "due"
        statuses.append(st)
        observed.append(fo)
    df["indicator_keys"] = df["indicator_keys"].map(json.loads)
    df["status"] = statuses
    df["first_observed_at"] = pd.to_datetime(pd.Series(observed, dtype=object))
    return df


def upcoming(store: Store, days: int = 14, now: datetime | None = None) -> pd.DataFrame:
    now = now or utcnow()
    df = releases(store, now, now + timedelta(days=days), now)
    return df[df["status"] != "withdrawn"] if not df.empty else df


def due_sources(store: Store, now: datetime) -> set[str]:
    """Ingestion sources with a linked release earlier on `now`'s ET calendar day that has not been observed yet.

    `now` is naive UTC (aware datetimes are converted)."""
    if now.tzinfo is not None:
        now = now.astimezone(UTC).replace(tzinfo=None)
    local = now.replace(tzinfo=UTC).astimezone(S.ET)
    day_start = (
        datetime.combine(local.date(), datetime.min.time(), tzinfo=S.ET).astimezone(UTC).replace(tzinfo=None)
    )
    df = releases(store, day_start, now + timedelta(microseconds=1), now)
    if df.empty:
        return set()
    return set(df.loc[df["status"] == "due", "data_source"])


def history(store: Store, release_id: str) -> pd.DataFrame:
    ensure_schema(store)
    return store.con.execute(
        "SELECT * FROM release_schedule_history WHERE release_id=? ORDER BY seen_at", [release_id]
    ).df()
