"""DuckDB persistence: append-only observations with forward-observed vintages.

Integrity rules (see docs/methodology.md):
- Observations are never updated or deleted. A changed value for an existing period is appended as a
  `revision` row with the ingestion timestamp; the earlier value stays queryable.
- `observed_at` is when *we* first saw a value. For `new` and `revision` rows it is an upper bound on when
  the value became public. For `backfill` rows (history loaded at first contact) it says nothing about
  original publication: those values are latest-vintage and must not be treated as point-in-time.
- A missing observation is stored as NULL with a footnote, never as zero or a carried-forward value.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from macro_lab import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id VARCHAR PRIMARY KEY,
    source VARCHAR NOT NULL,
    started_at TIMESTAMP NOT NULL,
    finished_at TIMESTAMP,
    status VARCHAR NOT NULL,          -- running | ok | unchanged | error
    n_new INTEGER DEFAULT 0,
    n_backfill INTEGER DEFAULT 0,
    n_revised INTEGER DEFAULT 0,
    n_unchanged INTEGER DEFAULT 0,
    source_published_at TIMESTAMP,    -- e.g. HTTP Last-Modified of a BEA flat file; NULL if unknown
    raw_paths VARCHAR,                -- JSON list of archived raw payloads
    detail VARCHAR
);
CREATE TABLE IF NOT EXISTS observations (
    series_key VARCHAR NOT NULL,
    period DATE NOT NULL,             -- first day of the reference period (or the date for daily/event data)
    value DOUBLE,                     -- NULL = source reports the observation as unavailable
    footnote VARCHAR,
    observed_at TIMESTAMP NOT NULL,   -- ingestion time of first sighting of this value
    change_kind VARCHAR NOT NULL,     -- backfill | new | revision
    run_id VARCHAR NOT NULL,
    source_published_at TIMESTAMP,
    PRIMARY KEY (series_key, period, observed_at)
);
CREATE TABLE IF NOT EXISTS http_cache (
    url VARCHAR PRIMARY KEY,
    etag VARCHAR,
    last_modified VARCHAR,
    sha256 VARCHAR,
    fetched_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS api_calls (
    day DATE NOT NULL,                -- America/New_York calendar day
    source VARCHAR NOT NULL,
    n INTEGER NOT NULL,
    PRIMARY KEY (day, source)
);
CREATE TABLE IF NOT EXISTS job_runs (
    job_id VARCHAR PRIMARY KEY,
    job VARCHAR NOT NULL,
    started_at TIMESTAMP NOT NULL,
    finished_at TIMESTAMP,
    status VARCHAR NOT NULL,          -- running | ok | partial | error | skipped
    detail VARCHAR
);
CREATE TABLE IF NOT EXISTS reports (
    report_id VARCHAR PRIMARY KEY,
    kind VARCHAR NOT NULL,            -- daily | weekly | assessment | tensions | export
    created_at TIMESTAMP NOT NULL,
    data_as_of TIMESTAMP,
    methodology_version VARCHAR,
    path VARCHAR NOT NULL,
    sha256 VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS hypothesis_evaluations (
    evaluation_id VARCHAR PRIMARY KEY,
    hypothesis_id VARCHAR NOT NULL,
    definition_sha256 VARCHAR NOT NULL, -- hash of the frozen definition evaluated against
    evaluated_at TIMESTAMP NOT NULL,
    data_as_of TIMESTAMP,
    status VARCHAR NOT NULL,          -- open | on_track | at_risk | invalidated | confirmed | unresolved
    detail JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS assessments (
    assessment_id VARCHAR PRIMARY KEY,
    created_at TIMESTAMP NOT NULL,
    data_as_of TIMESTAMP NOT NULL,
    methodology_version VARCHAR NOT NULL,
    inputs_sha256 VARCHAR NOT NULL,
    report_path VARCHAR,
    payload JSON NOT NULL
);
"""


@dataclass(frozen=True)
class Obs:
    series_key: str
    period: date
    value: float | None
    footnote: str | None = None


@dataclass
class WriteResult:
    new: int = 0
    backfill: int = 0
    revised: int = 0
    unchanged: int = 0


def utcnow() -> datetime:
    # Naive UTC timestamps throughout the store.
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def _same(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-9)


class Store:
    def __init__(self, path: Path | None = None, read_only: bool = False):
        self.path = Path(path or config.db_path())
        if read_only and not self.path.exists():
            Store(
                self.path
            ).close()  # fresh install: create an empty store so read-only commands report "no data"
        if not read_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.read_only = read_only
        self.con = duckdb.connect(str(self.path), read_only=read_only)
        if not read_only:
            self.con.execute(SCHEMA)
            from macro_lab.release_calendar import SCHEMA_SQL
            from macro_lab.research.framework import SCHEMA_SQL as RESEARCH_SQL
            from macro_lab.signals import SCHEMA_SQL as SIGNALS_SQL
            from macro_lab.vintages import SCHEMA_SQL as VINTAGES_SQL

            self.con.execute(SCHEMA_SQL)
            self.con.execute(RESEARCH_SQL)
            self.con.execute(VINTAGES_SQL)
            self.con.execute(SIGNALS_SQL)

    def close(self) -> None:
        self.con.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------- ingest runs ----------
    def start_run(self, source: str) -> tuple[str, datetime]:
        started = utcnow()
        run_id = (
            f"{source}-{started:%Y%m%dT%H%M%S}-{hashlib.sha1(str(datetime.now()).encode()).hexdigest()[:6]}"
        )
        self.con.execute(
            "INSERT INTO ingest_runs (run_id, source, started_at, status) VALUES (?, ?, ?, 'running')",
            [run_id, source, started],
        )
        return run_id, started

    def finish_run(
        self,
        run_id: str,
        status: str,
        result: WriteResult | None = None,
        detail: str = "",
        raw_paths: list[str] | None = None,
        source_published_at: datetime | None = None,
    ) -> None:
        r = result or WriteResult()
        self.con.execute(
            """UPDATE ingest_runs SET finished_at=?, status=?, n_new=?, n_backfill=?, n_revised=?, n_unchanged=?,
               detail=?, raw_paths=?, source_published_at=? WHERE run_id=?""",
            [
                utcnow(),
                status,
                r.new,
                r.backfill,
                r.revised,
                r.unchanged,
                detail,
                json.dumps(raw_paths or []),
                source_published_at,
                run_id,
            ],
        )

    def runs(self, limit: int = 20) -> pd.DataFrame:
        return self.con.execute("SELECT * FROM ingest_runs ORDER BY started_at DESC LIMIT ?", [limit]).df()

    def last_successful_run(self, source: str) -> pd.Series | None:
        df = self.con.execute(
            "SELECT * FROM ingest_runs WHERE source=? AND status IN ('ok','unchanged') ORDER BY started_at DESC LIMIT 1",
            [source],
        ).df()
        return None if df.empty else df.iloc[0]

    # ---------- observations ----------
    def write_observations(
        self,
        obs: Iterable[Obs],
        run_id: str,
        observed_at: datetime,
        source_published_at: datetime | None = None,
    ) -> WriteResult:
        obs = list(obs)
        result = WriteResult()
        if not obs:
            return result
        keys = sorted({o.series_key for o in obs})
        current = self._current_values(keys)
        max_period = {k: (max(v) if v else None) for k, v in current.items()}
        rows = []
        seen: set[tuple[str, date]] = set()
        for o in obs:
            ident = (o.series_key, o.period)
            if ident in seen:
                raise ValueError(f"Duplicate observation in one batch: {ident}")
            seen.add(ident)
            existing = current.get(o.series_key, {})
            if o.period in existing:
                if _same(existing[o.period], o.value):
                    result.unchanged += 1
                    continue
                kind = "revision"
                result.revised += 1
            else:
                mp = max_period.get(o.series_key)
                if mp is not None and o.period > mp:
                    kind = "new"
                    result.new += 1
                else:
                    kind = "backfill"
                    result.backfill += 1
            rows.append(
                (o.series_key, o.period, o.value, o.footnote, observed_at, kind, run_id, source_published_at)
            )
        if rows:
            self.con.executemany("INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        return result

    def _current_values(self, keys: list[str]) -> dict[str, dict[date, float | None]]:
        out: dict[str, dict[date, float | None]] = {k: {} for k in keys}
        if not keys:
            return out
        df = self.con.execute(
            f"""SELECT series_key, period, value FROM observations
                WHERE series_key IN ({",".join("?" * len(keys))})
                QUALIFY row_number() OVER (PARTITION BY series_key, period ORDER BY observed_at DESC) = 1""",
            keys,
        ).fetchall()
        for k, p, v in df:
            out[k][p] = v
        return out

    def series(self, series_key: str, as_of: datetime | None = None) -> pd.DataFrame:
        """Latest known value per period, optionally as the store knew it at `as_of`.

        Returns columns: period, value, footnote, observed_at, change_kind, source_published_at, n_vintages.
        """
        params: list = [series_key]
        cond = ""
        if as_of is not None:
            cond = "AND observed_at <= ?"
            params.append(as_of)
        return self.con.execute(
            f"""SELECT period, value, footnote, observed_at, change_kind, source_published_at,
                       count(*) OVER (PARTITION BY period) AS n_vintages
                FROM observations WHERE series_key = ? {cond}
                QUALIFY row_number() OVER (PARTITION BY period ORDER BY observed_at DESC) = 1
                ORDER BY period""",
            params,
        ).df()

    def vintages(self, series_key: str, period: date | None = None) -> pd.DataFrame:
        if period is None:
            return self.con.execute(
                """SELECT * FROM observations WHERE series_key=? AND period IN (
                       SELECT period FROM observations WHERE series_key=? GROUP BY period HAVING count(*) > 1)
                   ORDER BY period, observed_at""",
                [series_key, series_key],
            ).df()
        return self.con.execute(
            "SELECT * FROM observations WHERE series_key=? AND period=? ORDER BY observed_at",
            [series_key, period],
        ).df()

    def coverage(self) -> pd.DataFrame:
        return self.con.execute(
            """SELECT series_key, min(period) AS first_period, max(period) AS last_period,
                      count(DISTINCT period) AS n_periods,
                      count(*) FILTER (WHERE change_kind='revision') AS n_revisions,
                      count(*) FILTER (WHERE change_kind='new') AS n_forward_observed,
                      max(observed_at) AS last_change_at
               FROM observations GROUP BY series_key ORDER BY series_key"""
        ).df()

    def data_as_of(self) -> datetime | None:
        row = self.con.execute("SELECT max(observed_at) FROM observations").fetchone()
        return row[0] if row else None

    # ---------- http cache (conditional GET) ----------
    def cache_get(self, url: str) -> dict | None:
        row = self.con.execute(
            "SELECT etag, last_modified, sha256 FROM http_cache WHERE url=?", [url]
        ).fetchone()
        return None if row is None else {"etag": row[0], "last_modified": row[1], "sha256": row[2]}

    def cache_put(self, url: str, etag: str | None, last_modified: str | None, sha256: str) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO http_cache VALUES (?, ?, ?, ?, ?)",
            [url, etag, last_modified, sha256, utcnow()],
        )

    # ---------- rate-limit accounting ----------
    def api_calls_today(self, source: str) -> int:
        row = self.con.execute(
            "SELECT n FROM api_calls WHERE day=? AND source=?", [et_today(), source]
        ).fetchone()
        return 0 if row is None else int(row[0])

    def count_api_call(self, source: str, n: int = 1) -> None:
        self.con.execute(
            "INSERT INTO api_calls VALUES (?, ?, ?) ON CONFLICT (day, source) DO UPDATE SET n = api_calls.n + excluded.n",
            [et_today(), source, n],
        )

    # ---------- jobs and reports ----------
    def start_job(self, job: str) -> str:
        started = utcnow()
        job_id = f"{job}-{started:%Y%m%dT%H%M%S}-{hashlib.sha1(str(datetime.now()).encode()).hexdigest()[:6]}"
        self.con.execute(
            "INSERT INTO job_runs VALUES (?, ?, ?, NULL, 'running', NULL)", [job_id, job, started]
        )
        return job_id

    def finish_job(self, job_id: str, status: str, detail: str = "") -> None:
        self.con.execute(
            "UPDATE job_runs SET finished_at=?, status=?, detail=? WHERE job_id=?",
            [utcnow(), status, detail, job_id],
        )

    def jobs(self, limit: int = 30) -> pd.DataFrame:
        return self.con.execute("SELECT * FROM job_runs ORDER BY started_at DESC LIMIT ?", [limit]).df()

    def record_report(
        self, report_id: str, kind: str, path: str, content: str, data_as_of=None, methodology=None
    ) -> None:
        self.con.execute(
            "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                report_id,
                kind,
                utcnow(),
                data_as_of,
                methodology,
                path,
                hashlib.sha256(content.encode()).hexdigest(),
            ],
        )

    def reports(self, kind: str | None = None, limit: int = 100) -> pd.DataFrame:
        if kind:
            return self.con.execute(
                "SELECT * FROM reports WHERE kind=? ORDER BY created_at DESC LIMIT ?", [kind, limit]
            ).df()
        return self.con.execute("SELECT * FROM reports ORDER BY created_at DESC LIMIT ?", [limit]).df()

    def observed_since(self, since: datetime) -> pd.DataFrame:
        """Rows first seen at or after `since` (new periods and revisions only; backfill excluded)."""
        return self.con.execute(
            """SELECT o.*, prev.value AS previous_value FROM observations o
               LEFT JOIN LATERAL (
                   SELECT value FROM observations p WHERE p.series_key=o.series_key AND p.period=o.period
                   AND p.observed_at < o.observed_at ORDER BY p.observed_at DESC LIMIT 1) prev ON TRUE
               WHERE o.observed_at >= ? AND o.change_kind IN ('new','revision')
               ORDER BY o.series_key, o.period""",
            [since],
        ).df()

    def record_hypothesis_evaluation(self, row: dict) -> None:
        self.con.execute(
            "INSERT INTO hypothesis_evaluations VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                row["evaluation_id"],
                row["hypothesis_id"],
                row["definition_sha256"],
                row["evaluated_at"],
                row["data_as_of"],
                row["status"],
                json.dumps(row["detail"], default=str),
            ],
        )

    def hypothesis_evaluations(self, hypothesis_id: str | None = None, limit: int = 200) -> pd.DataFrame:
        where, args = ("WHERE hypothesis_id=?", [hypothesis_id]) if hypothesis_id else ("", [])
        return self.con.execute(
            f"SELECT * FROM hypothesis_evaluations {where} ORDER BY evaluated_at DESC LIMIT ?", [*args, limit]
        ).df()

    # ---------- assessments ----------
    def save_assessment(self, payload: dict, report_path: str | None) -> None:
        self.con.execute(
            "INSERT INTO assessments VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                payload["assessment_id"],
                payload["created_at"],
                payload["data_as_of"],
                payload["methodology_version"],
                payload["inputs_sha256"],
                report_path,
                json.dumps(payload, default=str),
            ],
        )

    def assessments(self, limit: int = 20) -> pd.DataFrame:
        return self.con.execute(
            "SELECT assessment_id, created_at, data_as_of, methodology_version, report_path FROM assessments "
            "ORDER BY created_at DESC LIMIT ?",
            [limit],
        ).df()


def et_today() -> date:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("America/New_York")).date()


def archive_raw(source: str, name: str, content: bytes) -> str:
    """Keep the exact bytes a source returned (gzip) for provenance and reproducibility."""
    d = config.raw_dir() / source
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{utcnow():%Y%m%dT%H%M%S}-{name}.gz"
    with gzip.open(p, "wb") as f:
        f.write(content)
    return str(p)
