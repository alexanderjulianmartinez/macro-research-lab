"""Source-aware scheduled operation (run by launchd; see ops/ and docs/operations.md).

Each invocation decides, per source, whether a fetch is warranted now, using:
1. the official release calendar: a linked release scheduled earlier today (ET) that is not yet observed -> fetch;
2. a per-source daily window (the source's usual publication time) -> at most one routine fetch per ET business day;
3. rate limits: BLS fetches are skipped when the daily quota guard would be exceeded (bls.py also enforces it).
BEA uses conditional GET, so checking it every run costs one 304 per table. Census zips are large and are fetched
only when a Census release is due or the last successful fetch is older than 7 days.

Afterwards it evaluates hypotheses (appending only on change), writes the daily briefing once per business day
(first run at/after DAILY_REPORT_AFTER) and the weekly report once per ISO week (first run on/after Friday
WEEKLY_REPORT_AFTER), saves the assessment with the weekly report and writes the advisory export.
Every invocation is recorded in job_runs, including skips and failures.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from datetime import time as dtime
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd

from macro_lab.registry import Source, for_source
from macro_lab.store import Store, utcnow

ET = ZoneInfo("America/New_York")

# Earliest ET time for the routine (non-calendar) fetch of each source on a business day.
DAILY_WINDOW: dict[Source, dtime] = {
    Source.NYFED: dtime(8, 30),  # SOFR published ~08:00 ET for the prior business day
    Source.BLS: dtime(8, 40),  # BLS releases at 08:30 ET; no machine-readable calendar (blocked), so daily
    Source.DOL: dtime(8, 40),  # ETA 539 file; trails the Thursday news release
    Source.FED: dtime(14, 30),  # FOMC statements at 14:00 ET on decision days
    Source.FED_BOARD: dtime(16, 45),  # not used: fetched every run (conditional GET), like BEA
    Source.TREASURY: dtime(18, 0),  # daily par yield curves, end of day
    Source.ECB: dtime(11, 0),  # reference FX ~16:00 CET (10:00 ET); yield curves next day ~midday CET
    Source.FREDDIE: dtime(12, 15),  # PMMS Thursdays ~12:00 ET
    Source.FED_Z1: dtime(12, 30),  # Z.1 quarterly at 12:00 ET; conditional GET makes daily checks cheap
    Source.FED_DSR: dtime(12, 30),  # quarterly, release day; conditional GET
    Source.FED_DFA: dtime(13, 0),  # quarterly, about a week after Z.1; conditional GET
    Source.FED_BOARD_H8: dtime(16, 45),  # H.8 Fridays ~16:15 ET; conditional GET other days
    Source.FED_BOARD_EBP: dtime(12, 0),  # monthly staff update; small file
    Source.FED_BOARD_KW: dtime(12, 0),  # posted weekly; small file
    Source.NYFED_ACM: dtime(12, 0),  # ~10 MB, no ETag: at most once per business day
    Source.OFR: dtime(10, 0),  # daily, two business days' lag
    Source.STATCAN: dtime(8, 45),  # releases 08:30 ET
    Source.BOC: dtime(17, 0),  # FX ~16:30 ET
    Source.MOF_JAPAN: dtime(19, 0),  # JGB CSV ~18:30 ET (08:30 JST next day)
    Source.ESTAT: dtime(20, 0),  # Japanese releases 08:30-08:50 JST
    Source.ESRI: dtime(20, 0),
    Source.BOJ: dtime(21, 0),
    Source.EUROSTAT: dtime(6, 0),  # releases 11:00 CET
    Source.BIS: dtime(10, 0),  # roughly weekly updates
    Source.OECD: dtime(9, 0),  # rate-limited API: at most once per day, 5 requests per run
}
WEEKDAY_ONLY: dict[Source, int] = {Source.FREDDIE: 3}  # Thursday
CENSUS_MAX_AGE = timedelta(days=7)
DAILY_REPORT_AFTER = dtime(18, 0)
WEEKLY_REPORT_DAY, WEEKLY_REPORT_AFTER = 4, dtime(18, 0)  # Friday evening (or any later run that week)


@dataclass
class Plan:
    fetch: list[Source] = field(default_factory=list)
    skip: dict[str, str] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)


def _et(now_utc: datetime) -> datetime:
    return now_utc.replace(tzinfo=UTC).astimezone(ET)


def _et_day_start_utc(now_utc: datetime) -> datetime:
    local = _et(now_utc)
    return datetime.combine(local.date(), dtime(0), tzinfo=ET).astimezone(UTC).replace(tzinfo=None)


def _last_ok(store: Store, source: Source) -> datetime | None:
    r = store.last_successful_run(source.value)
    return None if r is None else pd.Timestamp(r["started_at"]).to_pydatetime()


def plan(
    store: Store, now_utc: datetime, due: set[str] | None = None, bls_remaining: int | None = None
) -> Plan:
    """Pure decision logic given the store's run history, calendar-due sources and the BLS quota left."""
    from macro_lab.ingest import opted_out
    from macro_lab.sources import bls

    p = Plan()
    local = _et(now_utc)
    business_day = local.weekday() < 5
    day_start = _et_day_start_utc(now_utc)
    due = due or set()
    if bls_remaining is None:
        bls_remaining = bls.DAILY_LIMIT[bls.api_version()] - bls.SAFETY_MARGIN - store.api_calls_today("bls")
    for src in Source:
        last = _last_ok(store, src)
        # A routine fetch counts only if it happened after today's publication window opened (ET).
        window = DAILY_WINDOW.get(src)
        window_utc = (
            day_start
            if window is None
            else (datetime.combine(local.date(), window, tzinfo=ET).astimezone(UTC).replace(tzinfo=None))
        )
        fetched_today = last is not None and last >= window_utc
        if not for_source(src):
            p.skip[src.value] = "no indicators registered (legacy source)"
            continue
        if reason := opted_out(src):
            p.skip[src.value] = reason
            continue
        if src in (Source.BEA, Source.FED_BOARD):
            p.fetch.append(src)
            p.reasons[src.value] = "conditional GET every run (304 when unchanged)"
            continue
        if src == Source.CENSUS:
            if src.value in due:
                p.fetch.append(src)
                p.reasons[src.value] = "release due per Census calendar"
            elif last is None or now_utc - last > CENSUS_MAX_AGE:
                p.fetch.append(src)
                p.reasons[src.value] = "last fetch older than 7 days"
            else:
                p.skip[src.value] = "no Census release due"
            continue
        if src.value in due:
            if src == Source.BLS and bls_remaining < 2:
                p.skip[src.value] = f"release due but BLS quota nearly exhausted ({bls_remaining} left)"
                continue
            p.fetch.append(src)
            p.reasons[src.value] = "linked release scheduled earlier today, not yet observed"
            continue
        if not business_day:
            p.skip[src.value] = "weekend"
            continue
        if src in WEEKDAY_ONLY and local.weekday() != WEEKDAY_ONLY[src] and last is not None:
            p.skip[src.value] = "weekly source; not its publication day"
            continue
        if fetched_today:
            p.skip[src.value] = "already fetched since today's window opened"
            continue
        if local.time() < DAILY_WINDOW[src]:
            p.skip[src.value] = f"before daily window {DAILY_WINDOW[src]:%H:%M} ET"
            continue
        if src == Source.BLS and bls_remaining < 2:
            p.skip[src.value] = f"BLS quota nearly exhausted ({bls_remaining} left)"
            continue
        p.fetch.append(src)
        p.reasons[src.value] = "routine daily check"
    return p


def _open_store(attempts: int = 10, wait: float = 15.0) -> Store:
    """The dashboard may hold the DuckDB file briefly; retry instead of failing the job."""
    for i in range(attempts):
        try:
            return Store()
        except duckdb.IOException:
            if i == attempts - 1:
                raise
            time.sleep(wait)
    raise RuntimeError("unreachable")


def _calendar_refreshed_today(store: Store, now_utc: datetime) -> bool:
    row = store.con.execute("SELECT max(last_seen_at) FROM release_schedule").fetchone()
    return bool(row and row[0] and row[0] >= _et_day_start_utc(now_utc))


def reports_due(store: Store, now_utc: datetime) -> tuple[bool, bool]:
    local = _et(now_utc)
    day_start = _et_day_start_utc(now_utc)
    d = store.reports("daily", limit=1)
    daily_due = (
        local.weekday() < 5
        and local.time() >= DAILY_REPORT_AFTER
        and (d.empty or pd.Timestamp(d["created_at"].iloc[0]) < pd.Timestamp(day_start))
    )
    week_start = day_start - timedelta(days=local.weekday())
    w = store.reports("weekly", limit=1)
    weekly_due = (
        local.weekday() > WEEKLY_REPORT_DAY
        or (local.weekday() == WEEKLY_REPORT_DAY and local.time() >= WEEKLY_REPORT_AFTER)
    ) and (w.empty or pd.Timestamp(w["created_at"].iloc[0]) < pd.Timestamp(week_start))
    return daily_due, weekly_due


def run(force_reports: bool = False, dry_run: bool = False) -> tuple[str, list[str]]:
    from macro_lab import briefing, export
    from macro_lab import hypotheses as H
    from macro_lab import release_calendar as cal
    from macro_lab.ingest import refresh_source
    from macro_lab.report import rel
    from macro_lab.report import write as write_assessment

    lines: list[str] = []
    store = _open_store()
    job_id = store.start_job("scheduled")
    status = "ok"
    try:
        now = utcnow()
        if not _calendar_refreshed_today(store, now) and not dry_run:
            try:
                lines += [f"calendar: {x}" for x in cal.refresh_calendar(store)]
            except Exception as e:  # calendar failure must not stop data refresh
                status = "partial"
                lines.append(f"calendar error: {type(e).__name__}: {e}")
        due = cal.due_sources(store, now)
        p = plan(store, now, due)
        lines += [f"skip {k}: {v}" for k, v in p.skip.items()]
        for src in p.fetch:
            lines.append(f"fetch {src.value}: {p.reasons[src.value]}")
            if dry_run:
                continue
            r = refresh_source(store, src)
            w = r.result
            lines.append(
                f"  -> {r.status} new={w.new} revised={w.revised} backfill={w.backfill} {r.detail[:160]}"
            )
            if r.status in ("error", "partial"):
                status = "partial"
        if dry_run:
            store.finish_job(job_id, "skipped", "dry run\n" + "\n".join(lines))
            return "skipped", lines
        rows = H.evaluate_and_record(store)
        lines.append(
            "hypotheses: "
            + ", ".join(f"{r['hypothesis_id']}={r['status']}{'*' if r['recorded'] else ''}" for r in rows)
        )
        try:
            from macro_lab import signals as S

            readings = S.evaluate_all(store)
            lines.append(
                f"signals: {S.record(store, readings)} new rows; forward evaluations "
                f"{S.evaluate_forward(store)}; "
                + ", ".join(f"{r.definition.signal_id}={r.state}" for r in readings)
            )
        except Exception as e:  # signals must not stop reports
            status = "partial"
            lines.append(f"signals error: {type(e).__name__}: {e}")
        daily_due, weekly_due = reports_due(store, utcnow())
        if daily_due or force_reports:
            content, meta = briefing.daily(store)
            lines.append(f"daily report: {briefing.save(store, 'daily', content)} {meta}")
        if weekly_due or force_reports:
            content, extra = briefing.weekly(store)
            lines.append(f"weekly report: {briefing.save(store, 'weekly', content)}")
            a = extra["assessment"]
            path = write_assessment(a)
            store.save_assessment(a, rel(path))
            lines.append(f"assessment: {rel(path)}")
            lines.append(f"export: {export.write(store, a, extra['tensions'], extra['hypotheses'])}")
            from macro_lab import research_reports

            lines += [f"research report: {x}" for x in research_reports.save_weekly(store)]
    except Exception as e:
        status = "error"
        lines.append(f"job error: {type(e).__name__}: {e}")
    finally:
        store.finish_job(job_id, status, "\n".join(lines)[:20000])
        store.close()
    return status, lines
