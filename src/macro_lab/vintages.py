"""True historical release vintages from the BEA Data Archive (see docs/vintages.md, "Implementation (v0.3)").

Kept separate from `observations` (latest-vintage backfill + forward-observed values) on purpose: every row here is
a value as printed in one archived release, with the publication date the sheet itself states.

Integrity rules:
- Append-only. A (series_key, period, vintage_id) row is never updated; a re-parse that disagrees with a stored row
  is counted as a conflict and logged, not written.
- `published_date` comes only from the sheet's "Data published <date>" line. Folder dates differ (e.g. folder
  `Advance_April-26-2024` holds T10106 "published April 25, 2024" and T20804-M "published April 26, 2024").
  A sheet without a parseable line is stored with NULL published_date and flagged; it is excluded from the
  release-order and as-of views.
- Values are stored exactly as printed, in the units printed (billions before the 2013 comprehensive update,
  millions after; chained-dollar and index reference years change at benchmark revisions). No rebasing.
- Non-numeric cells ('.....', '---') are kept as `raw_value` with NULL `value`.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from macro_lab import config
from macro_lab.http import SourceError, client
from macro_lab.sources import bea_archive as A
from macro_lab.store import Store, utcnow

SOURCE = "bea_archive"
PARSER_VERSION = "bea_archive/1"
GROWTH_KEY = "GDP_GROWTH_SAAR_PUBLISHED"


@dataclass(frozen=True)
class VintageSpec:
    series_key: str  # registry key (or GROWTH_KEY, vintage-only)
    code: str  # BEA series code (current form; legacy one-digit suffixes are matched too)
    section: int  # NIPA section workbook
    table: str  # preferred table id, e.g. 10106 (= Table 1.1.6)
    freq: str  # Q | M


SPECS: list[VintageSpec] = [
    VintageSpec("GDP", "A191RX", 1, "10106", "Q"),
    VintageSpec(GROWTH_KEY, "A191RL", 1, "10101", "Q"),
    VintageSpec("GDP_NOMINAL", "A191RC", 1, "10105", "Q"),
    VintageSpec("PCE_REAL", "DPCERX", 2, "20806", "M"),
    VintageSpec("DPI_REAL", "A067RX", 2, "20600", "M"),
    VintageSpec("PCE_CORE", "DPCCRG", 2, "20804", "M"),
    VintageSpec("PCE_PRICE", "DPCERG", 2, "20804", "M"),
    VintageSpec("SAVING_RATE", "A072RC", 2, "20600", "M"),
]
SPEC_BY_KEY = {s.series_key: s for s in SPECS}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS release_vintages (
    series_key VARCHAR NOT NULL,
    period DATE NOT NULL,                -- first day of the reference quarter/month
    vintage_id VARCHAR NOT NULL,         -- '<published_date|unknown-date>@<archive folder>'
    value DOUBLE,                        -- as printed; NULL when the cell is a non-numeric marker
    raw_value VARCHAR,                   -- the printed text when it is not a number ('.....', '---')
    release_label VARCHAR NOT NULL,      -- archive folder name, e.g. Second_November-25-2026
    estimate_kind VARCHAR NOT NULL,      -- GDP estimate the folder is named after (Advance/Second/Third/...)
    release_quarter VARCHAR NOT NULL,    -- quarter that GDP estimate is for, e.g. 2026Q3
    published_date DATE,                 -- from the sheet's "Data published" line only; NULL if absent
    archive_folder VARCHAR NOT NULL,     -- e.g. 2026/Q3/Second_November-25-2026
    source_file_url VARCHAR NOT NULL,
    sheet VARCHAR NOT NULL,
    source_series_code VARCHAR NOT NULL, -- code as printed (legacy suffix kept, e.g. A191RX1)
    line_number VARCHAR,
    extraction_method VARCHAR NOT NULL,
    file_sha256 VARCHAR NOT NULL,
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (series_key, period, vintage_id)
);
CREATE TABLE IF NOT EXISTS release_vintage_sheets (
    series_key VARCHAR NOT NULL,
    source_file_url VARCHAR NOT NULL,
    sheet VARCHAR NOT NULL,
    vintage_id VARCHAR NOT NULL,
    archive_folder VARCHAR NOT NULL,
    published_date DATE,
    published_line VARCHAR,              -- the sheet's own line, verbatim (whitespace collapsed)
    file_created_line VARCHAR,
    table_title VARCHAR,
    units_line VARCHAR,                  -- sheet-level units, verbatim (row-level units may differ, e.g. A072RC)
    range_line VARCHAR,
    source_series_code VARCHAR,
    line_number VARCHAR,
    description VARCHAR,
    n_values INTEGER,
    first_period DATE,
    last_period DATE,
    flags VARCHAR,                       -- JSON list: published_date_missing, fallback_sheet, legacy_code, ...
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (series_key, source_file_url, sheet)
);
CREATE TABLE IF NOT EXISTS release_vintage_files (
    source_file_url VARCHAR PRIMARY KEY,
    archive_folder VARCHAR NOT NULL,
    file_name VARCHAR NOT NULL,
    file_sha256 VARCHAR,
    size_bytes BIGINT,
    fetched_at TIMESTAMP,
    parsed_at TIMESTAMP,
    status VARCHAR NOT NULL,             -- ok | partial | error
    n_rows_inserted INTEGER,
    n_conflicts INTEGER,
    local_path VARCHAR,                  -- full file kept only with keep_files=True
    extract_path VARCHAR,                -- gzip CSV of the extracted cells (always kept)
    detail VARCHAR                       -- JSON: series not found, parse errors, conflict samples
);
CREATE TABLE IF NOT EXISTS release_vintage_folders (
    archive_folder VARCHAR PRIMARY KEY,
    listed_at TIMESTAMP NOT NULL,
    files VARCHAR NOT NULL               -- JSON list of top-level file names
);
"""

_ROW_COLS = [
    "series_key",
    "period",
    "vintage_id",
    "value",
    "raw_value",
    "release_label",
    "estimate_kind",
    "release_quarter",
    "published_date",
    "archive_folder",
    "source_file_url",
    "sheet",
    "source_series_code",
    "line_number",
    "extraction_method",
    "file_sha256",
    "ingested_at",
]


def ensure_schema(store: Store) -> None:
    if getattr(store, "read_only", False):
        return
    store.con.execute(SCHEMA_SQL)


def vintage_id(published: date | None, folder: A.ReleaseFolder) -> str:
    return f"{published.isoformat() if published else 'unknown-date'}@{folder.posix}"


def raw_root() -> Path:
    return config.raw_dir() / SOURCE


# ------------------------------------------------------------------ parsing one workbook
@dataclass
class FileOutcome:
    rows: list[dict] = field(default_factory=list)
    sheets: list[dict] = field(default_factory=list)
    not_found: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    extract_lines: list[list] = field(default_factory=list)


def parse_workbook(
    content: bytes,
    ext: str,
    folder: A.ReleaseFolder,
    url: str,
    specs: list[VintageSpec],
    ingested_at=None,
) -> FileOutcome:
    """Extract every wanted series from one archived workbook. Pure: no I/O besides reading `content`."""
    ingested_at = ingested_at or utcnow()
    sha = hashlib.sha256(content).hexdigest()
    out = FileOutcome()
    wb = A.Workbook(content, ext)
    try:
        cache: dict[str, list[tuple]] = {}

        def rows_of(name: str) -> list[tuple]:
            if name not in cache:
                cache[name] = wb.rows(name)
            return cache[name]

        for spec in specs:
            hit = None
            for name in A.iter_sheet_names(wb, spec.table, spec.freq):
                try:
                    rows = rows_of(name)
                    meta = A.sheet_meta(name, rows)
                    if meta.frequency is not None and meta.frequency != spec.freq:
                        continue
                    ex = A.extract_series(rows, spec.freq, spec.code)
                except (ValueError, IndexError) as e:
                    out.errors.append(f"{spec.series_key} {name}: {e}")
                    continue
                if ex is not None and ex.values:
                    hit = (name, meta, ex)
                    break
            if hit is None:
                out.not_found.append(spec.series_key)
                continue
            name, meta, ex = hit
            tf = A.sheet_table_and_freq(name)
            flags = []
            if meta.published_date is None:
                flags.append(
                    "published_date_missing" if meta.published_line is None else "published_date_unparsed"
                )
            if tf is None or tf[0] != spec.table:
                flags.append("fallback_sheet")
            if ex.code != spec.code:
                flags.append("legacy_code")
            vid = vintage_id(meta.published_date, folder)
            periods = []
            for label, cell in ex.values.items():
                p = A.period_date(label)
                periods.append(p)
                val, raw = A.numeric(cell)
                out.rows.append(
                    {
                        "series_key": spec.series_key,
                        "period": p,
                        "vintage_id": vid,
                        "value": val,
                        "raw_value": raw,
                        "release_label": folder.label,
                        "estimate_kind": folder.estimate_kind,
                        "release_quarter": folder.release_quarter,
                        "published_date": meta.published_date,
                        "archive_folder": folder.posix,
                        "source_file_url": url,
                        "sheet": name,
                        "source_series_code": ex.code,
                        "line_number": ex.line_number,
                        "extraction_method": f"{wb.method}|{PARSER_VERSION}",
                        "file_sha256": sha,
                        "ingested_at": ingested_at,
                    }
                )
                out.extract_lines.append([spec.series_key, ex.code, name, meta.published_line, label, cell])
            out.sheets.append(
                {
                    "series_key": spec.series_key,
                    "source_file_url": url,
                    "sheet": name,
                    "vintage_id": vid,
                    "archive_folder": folder.posix,
                    "published_date": meta.published_date,
                    "published_line": meta.published_line,
                    "file_created_line": meta.file_created_line,
                    "table_title": meta.title,
                    "units_line": meta.units_line,
                    "range_line": meta.range_line,
                    "source_series_code": ex.code,
                    "line_number": ex.line_number,
                    "description": ex.description,
                    "n_values": len(ex.values),
                    "first_period": min(periods),
                    "last_period": max(periods),
                    "flags": json.dumps(flags),
                    "ingested_at": ingested_at,
                }
            )
    finally:
        wb.close()
    return out


# ------------------------------------------------------------------ persistence
def _insert_rows(store: Store, rows: list[dict]) -> tuple[int, int, list[dict]]:
    """Append rows not yet stored. Returns (inserted, conflicts, conflict samples). Never overwrites."""
    if not rows:
        return 0, 0, []
    df = pd.DataFrame(rows, columns=_ROW_COLS)
    df["period"] = pd.to_datetime(df["period"]).dt.date
    df["published_date"] = pd.to_datetime(df["published_date"]).dt.date
    if df.duplicated(["series_key", "period", "vintage_id"]).any():
        dups = df[df.duplicated(["series_key", "period", "vintage_id"], keep=False)]
        same = dups.groupby(["series_key", "period", "vintage_id"])["value"].nunique(dropna=False).max() <= 1
        if not same:
            raise SourceError("Conflicting duplicate rows within one batch")
        df = df.drop_duplicates(["series_key", "period", "vintage_id"])
    con = store.con
    con.register("_rv_incoming", df)
    try:
        conflicts = con.execute(
            """SELECT i.series_key, i.period, i.vintage_id, r.value AS stored, i.value AS incoming
               FROM _rv_incoming i JOIN release_vintages r USING (series_key, period, vintage_id)
               WHERE r.value IS DISTINCT FROM i.value OR r.raw_value IS DISTINCT FROM i.raw_value"""
        ).df()
        before = con.execute("SELECT count(*) FROM release_vintages").fetchall()[0][0]
        cols = ", ".join(_ROW_COLS)
        con.execute(
            f"""INSERT INTO release_vintages ({cols})
                SELECT {cols} FROM _rv_incoming i
                ANTI JOIN release_vintages r USING (series_key, period, vintage_id)"""
        ).fetchall()
        after = con.execute("SELECT count(*) FROM release_vintages").fetchall()[0][0]
    finally:
        con.unregister("_rv_incoming")
    return after - before, len(conflicts), conflicts.head(5).astype(str).to_dict("records")


def _insert_sheets(store: Store, sheets: list[dict]) -> None:
    for s in sheets:
        store.con.execute(
            f"INSERT OR IGNORE INTO release_vintage_sheets ({', '.join(s)}) VALUES ({', '.join('?' * len(s))})",
            list(s.values()),
        )


def _write_extract(folder: A.ReleaseFolder, name: str, url: str, sha: str, lines: list[list]) -> str:
    d = raw_root() / folder.posix.replace(" ", "_")
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.extract.csv.gz"
    buf = io.StringIO()
    buf.write(f"# source={url} sha256={sha} parser={PARSER_VERSION} extracted_at={utcnow().isoformat()}\n")
    w = csv.writer(buf)
    w.writerow(["series_key", "source_series_code", "sheet", "published_line", "period_label", "cell"])
    w.writerows(lines)
    with gzip.open(p, "wt") as f:
        f.write(buf.getvalue())
    return str(p)


def ingest_file(
    store: Store,
    folder: A.ReleaseFolder,
    sf: A.SectionFile,
    content: bytes,
    specs: list[VintageSpec],
    local_path: str | None = None,
    fetched_at=None,
) -> dict:
    """Parse one downloaded workbook and append its rows. Usable offline (tests feed synthetic bytes)."""
    ensure_schema(store)
    url = folder.file_url(sf.name)
    sha = hashlib.sha256(content).hexdigest()
    now = utcnow()
    try:
        out = parse_workbook(content, sf.ext, folder, url, specs, ingested_at=now)
    except Exception as e:  # unreadable workbook: record it, keep crawling
        _record_file(
            store,
            folder,
            sf,
            url,
            sha,
            len(content),
            fetched_at,
            now,
            "error",
            0,
            0,
            local_path,
            None,
            {"error": f"{type(e).__name__}: {e}"},
        )
        return {"url": url, "status": "error", "inserted": 0, "error": str(e)}
    extract = _write_extract(folder, sf.name, url, sha, out.extract_lines) if out.extract_lines else None
    inserted, n_conf, samples = _insert_rows(store, out.rows)
    _insert_sheets(store, out.sheets)
    status = "ok" if not out.errors else "partial"
    detail = {"not_found": out.not_found, "errors": out.errors[:20], "conflict_samples": samples}
    _record_file(
        store,
        folder,
        sf,
        url,
        sha,
        len(content),
        fetched_at,
        now,
        status,
        inserted,
        n_conf,
        local_path,
        extract,
        detail,
    )
    return {
        "url": url,
        "status": status,
        "inserted": inserted,
        "conflicts": n_conf,
        "not_found": out.not_found,
        "errors": out.errors,
    }


def _record_file(
    store,
    folder,
    sf,
    url,
    sha,
    size,
    fetched_at,
    parsed_at,
    status,
    inserted,
    conflicts,
    local_path,
    extract_path,
    detail,
) -> None:
    store.con.execute(
        "INSERT OR REPLACE INTO release_vintage_files VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            url,
            folder.posix,
            sf.name,
            sha,
            size,
            fetched_at,
            parsed_at,
            status,
            inserted,
            conflicts,
            local_path,
            extract_path,
            json.dumps(detail, default=str),
        ],
    )


# ------------------------------------------------------------------ crawl / load
def _specs_for(series: list[str] | None) -> list[VintageSpec]:
    if not series:
        return list(SPECS)
    unknown = sorted(set(series) - set(SPEC_BY_KEY))
    if unknown:
        raise ValueError(f"No archive spec for {unknown}; known: {sorted(SPEC_BY_KEY)}")
    return [SPEC_BY_KEY[k] for k in series]


def load_archive(
    store: Store,
    since_year: int = 2018,
    until_year: int | None = None,
    series: list[str] | None = None,
    include_hist: bool = False,
    keep_files: bool = False,
    refresh_listing: bool = False,
    reparse: bool = False,
    max_folders: int | None = None,
    log: Callable[[str], None] = print,
) -> dict:
    """Crawl the archive's NIPA release folders whose reference year is in [since_year, until_year] and append the
    wanted series of Sections 1-2. Re-runs skip files already parsed OK (no download) unless `reparse`.

    - include_hist: also read 2010-2017 `SectionNALL_Hist.xls` (periods before 1969).
    - keep_files: keep full workbooks under data/raw/bea_archive/ (~4-8 MB each); by default only a gzip CSV of
      the extracted cells is kept, plus each full file's SHA-256.
    - refresh_listing: re-list folders whose file listing is already stored (archived folders do not change).
    """
    ensure_schema(store)
    specs = _specs_for(series)
    sections = {s.section for s in specs}
    run_id, _ = store.start_run(SOURCE)
    summary = {
        "run_id": run_id,
        "folders": 0,
        "files_parsed": 0,
        "files_skipped": 0,
        "rows_inserted": 0,
        "conflicts": 0,
        "errors": [],
        "not_found": {},
    }
    try:
        with client(timeout=180) as c:
            ac = A.ArchiveClient(c)
            folders, _ = ac.list_folders()
            folders = [
                f for f in folders if f.year >= since_year and (until_year is None or f.year <= until_year)
            ]
            if max_folders:
                folders = folders[:max_folders]
            log(f"{len(folders)} release folders in range")
            for k, folder in enumerate(folders, 1):
                names = _folder_files(store, ac, folder, refresh_listing)
                files = A.section_files(names, sections, include_hist)
                if not files:
                    summary["errors"].append(f"{folder.posix}: no Section {sorted(sections)} workbook")
                for sf in files:
                    url = folder.file_url(sf.name)
                    prev = store.con.execute(
                        "SELECT status, file_sha256 FROM release_vintage_files WHERE source_file_url=?", [url]
                    ).fetchone()
                    if prev and prev[0] == "ok" and not reparse:
                        summary["files_skipped"] += 1
                        continue
                    content, local, fetched_at = _get_file(ac, folder, sf, url, keep_files)
                    file_specs = [s for s in specs if s.section == sf.section]
                    res = ingest_file(store, folder, sf, content, file_specs, local, fetched_at)
                    summary["files_parsed"] += 1
                    summary["rows_inserted"] += res["inserted"]
                    summary["conflicts"] += res.get("conflicts", 0)
                    if res.get("error") or res.get("errors"):
                        summary["errors"].append(f"{url}: {res.get('error') or res.get('errors')[:3]}")
                    for key in res.get("not_found", []):
                        if not sf.is_hist:
                            summary["not_found"].setdefault(key, []).append(folder.posix)
                    log(
                        f"[{k}/{len(folders)}] {folder.posix} {sf.name}: +{res['inserted']} rows"
                        + (f", not found {res['not_found']}" if res.get("not_found") else "")
                    )
                summary["folders"] += 1
        summary["requests"] = ac.n_requests
        status = "ok" if not summary["errors"] else "partial"
        store.finish_run(run_id, status, detail=json.dumps(_short(summary), default=str))
    except Exception as e:
        store.finish_run(run_id, "error", detail=f"{type(e).__name__}: {e}")
        raise
    return summary


def _short(summary: dict) -> dict:
    s = dict(summary)
    s["errors"] = s["errors"][:20]
    s["not_found"] = {k: len(v) for k, v in s["not_found"].items()}
    return s


def _folder_files(store: Store, ac: A.ArchiveClient, folder: A.ReleaseFolder, refresh: bool) -> list[str]:
    row = store.con.execute(
        "SELECT files FROM release_vintage_folders WHERE archive_folder=?", [folder.posix]
    ).fetchone()
    if row and not refresh:
        return json.loads(row[0])
    names = ac.list_files(folder)
    store.con.execute(
        "INSERT OR REPLACE INTO release_vintage_folders VALUES (?, ?, ?)",
        [folder.posix, utcnow(), json.dumps(names)],
    )
    return names


def _get_file(ac: A.ArchiveClient, folder: A.ReleaseFolder, sf: A.SectionFile, url: str, keep: bool):
    p = raw_root() / folder.posix.replace(" ", "_") / sf.name
    if p.exists():
        return p.read_bytes(), str(p), None
    content = ac.download(url)
    fetched = utcnow()
    if keep:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        tmp.write_bytes(content)
        tmp.replace(p)
        return content, str(p), fetched
    return content, None, fetched


# ------------------------------------------------------------------ derived views
def _as_dates(df: pd.DataFrame, cols=("period", "published_date")) -> pd.DataFrame:
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c]).dt.date
    return df


def releases(store: Store, series_key: str, period: date | None = None) -> pd.DataFrame:
    """Every archived value for a series (optionally one period), one row per distinct publication date.

    Rows from different archive folders carrying the same published_date are the same publication; they collapse
    to the earliest folder, and `n_folders` / `values_disagree` say how many copies there were and whether any
    copy differed. Rows with NULL published_date or NULL value are excluded (see `undated_sheets`)."""
    ensure_schema(store)
    cond, args = ("AND period = ?", [period]) if period else ("", [])
    df = store.con.execute(
        f"""WITH r AS (
              SELECT * FROM release_vintages
              WHERE series_key = ? AND published_date IS NOT NULL AND value IS NOT NULL {cond}),
            g AS (
              SELECT series_key, period, published_date,
                     arg_min(value, archive_folder) AS value,
                     arg_min(vintage_id, archive_folder) AS vintage_id,
                     arg_min(estimate_kind, archive_folder) AS estimate_kind,
                     arg_min(archive_folder, archive_folder) AS archive_folder,
                     count(*) AS n_folders,
                     count(DISTINCT value) > 1 AS values_disagree
              FROM r GROUP BY series_key, period, published_date)
            SELECT g.*, row_number() OVER (PARTITION BY period ORDER BY published_date) AS release_number,
                   count(*) OVER (PARTITION BY period) AS n_releases
            FROM g ORDER BY period, published_date""",
        [series_key, *args],
    ).df()
    return _as_dates(df)


def release_table(store: Store, series_key: str) -> pd.DataFrame:
    """Per period: first, second, third and latest archived value with their publication dates.

    `complete_history` is True only when the period is later than the last period of the series' earliest stored
    vintage, i.e. we saw its first appearance. When False, 'first' means first *archived* (earlier releases predate the data
    loaded), not first published. Values keep their printed units: compare levels only within a benchmark."""
    r = releases(store, series_key)
    if r.empty:
        return pd.DataFrame()
    first_vintage = r["published_date"].min()
    first_cover_end = r.loc[r["published_date"] == first_vintage, "period"].max()
    rows = []
    for period, g in r.groupby("period", sort=True):
        g = g.sort_values("published_date")
        rec = {"period": period, "n_releases": len(g), "complete_history": bool(period > first_cover_end)}
        for i, name in enumerate(["first", "second", "third"]):
            if len(g) > i:
                rec[name] = g.iloc[i]["value"]
                rec[f"{name}_published"] = g.iloc[i]["published_date"]
            else:
                rec[name], rec[f"{name}_published"] = None, None
        rec["latest"] = g.iloc[-1]["value"]
        rec["latest_published"] = g.iloc[-1]["published_date"]
        rec["any_copy_disagrees"] = bool(g["values_disagree"].any())
        rows.append(rec)
    return pd.DataFrame(rows)


def as_published_on(store: Store, series_key: str, on: date) -> pd.DataFrame:
    """The series as it stood in the latest archive snapshot published on or before `on`.

    The snapshot is the archive folder whose newest publication date for the series is the latest one <= `on`
    (ties between copies: first folder name). All of that folder's dated rows for the series are returned, including re-carried early history
    whose own "Data published" date is older (2010-2017 `_Hist` files). Periods absent from that snapshot stay
    absent: nothing is filled from other releases."""
    ensure_schema(store)
    row = store.con.execute(
        """WITH f AS (
               SELECT archive_folder, max(published_date) AS folder_published FROM release_vintages
               WHERE series_key=? AND published_date IS NOT NULL GROUP BY archive_folder)
           SELECT archive_folder FROM f WHERE folder_published <= ?
           ORDER BY folder_published DESC, archive_folder LIMIT 1""",
        [series_key, on],
    ).fetchall()
    folder = row[0][0] if row else None
    if folder is None:
        return pd.DataFrame(columns=["period", "value", "raw_value", "published_date", "vintage_id"])
    df = store.con.execute(
        """SELECT period, value, raw_value, published_date, vintage_id, archive_folder, sheet, source_series_code
           FROM release_vintages
           WHERE series_key=? AND archive_folder=? AND published_date IS NOT NULL AND published_date <= ?
           QUALIFY row_number() OVER (PARTITION BY period ORDER BY published_date DESC) = 1
           ORDER BY period""",
        [series_key, folder, on],
    ).df()
    return _as_dates(df)


def undated_sheets(store: Store) -> pd.DataFrame:
    ensure_schema(store)
    return store.con.execute(
        "SELECT * FROM release_vintage_sheets WHERE published_date IS NULL ORDER BY archive_folder"
    ).df()


def summary(store: Store) -> pd.DataFrame:
    """Per series: rows, distinct publications, folders, vintage date range, period range, flagged sheets."""
    ensure_schema(store)
    return store.con.execute(
        """SELECT v.series_key, count(*) AS n_rows, count(DISTINCT v.published_date) AS n_publications,
                  count(DISTINCT v.archive_folder) AS n_folders,
                  min(v.published_date) AS first_published, max(v.published_date) AS last_published,
                  min(v.period) AS first_period, max(v.period) AS last_period,
                  count(*) FILTER (WHERE v.published_date IS NULL) AS n_rows_undated,
                  (SELECT count(*) FROM release_vintage_sheets s
                    WHERE s.series_key = v.series_key AND s.flags <> '[]') AS n_flagged_sheets
           FROM release_vintages v GROUP BY v.series_key ORDER BY v.series_key"""
    ).df()


def cli_load(
    since_year: int = 2018,
    until_year: int | None = None,
    series: list[str] | None = None,
    include_hist: bool = False,
    keep_files: bool = False,
    db_path: str | None = None,
) -> str:
    """CLI-ready wrapper: opens the store (MACRO_DB_PATH or `db_path`), loads, returns a printable summary."""
    with Store(Path(db_path) if db_path else None) as store:
        res = load_archive(
            store,
            since_year=since_year,
            until_year=until_year,
            series=series,
            include_hist=include_hist,
            keep_files=keep_files,
        )
        table = summary(store)
    lines = [
        f"run {res['run_id']}: folders={res['folders']} files_parsed={res['files_parsed']} "
        f"skipped={res['files_skipped']} rows_inserted={res['rows_inserted']} conflicts={res['conflicts']} "
        f"requests={res.get('requests')}",
        table.to_string(index=False),
    ]
    if res["not_found"]:
        lines.append(
            "not found: " + ", ".join(f"{k} in {len(v)} folders" for k, v in res["not_found"].items())
        )
    if res["errors"]:
        lines.append(f"{len(res['errors'])} errors, e.g. {res['errors'][:3]}")
    return "\n".join(lines)
