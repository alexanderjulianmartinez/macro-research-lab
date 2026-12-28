"""Manual imports of official files that bls.gov will not serve to automated clients.

- BLS release calendar: an ICS the user downloads in a browser from https://www.bls.gov/schedule/news_release/bls.ics
  is validated and placed at data/calendars/bls.ics (a previous copy is archived, never overwritten).
- Historical releases: vintages the user downloads (e.g. BLS CES vintage workbook cesvin00.xlsx) are appended to
  `release_vintages` (append-only; conflicting values are refused). Two layouts are accepted:
  1. long CSV: series_key, period, value, published_date, source_url — one row per value as published;
  2. a CES vintage workbook: one row per release, one column per reference month. Release rows are used only when
     the row states its publication date; otherwise the publication date is stored as NULL (unknown) — dates are
     never inferred. Layouts that cannot be recognised are refused with an error.
No network access and no personal information are involved.
"""

from __future__ import annotations

import hashlib
import io
import re
import shutil
from datetime import date
from pathlib import Path

import pandas as pd

from macro_lab import config
from macro_lab import vintages as V
from macro_lab.http import SourceError
from macro_lab.registry import BY_KEY
from macro_lab.sources import schedules as S
from macro_lab.store import Store, utcnow

CESVIN_URL = "https://www.bls.gov/web/empsit/cesvin00.xlsx"


def import_bls_calendar(path: str | Path) -> dict:
    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    if "BEGIN:VCALENDAR" not in text:
        raise SourceError(f"{p} is not an ICS calendar")
    releases = S.bls_releases(text)
    if not releases:
        raise SourceError("ICS parsed but contains no recognised BLS releases")
    dest = config.data_dir() / "calendars" / "bls.ics"
    dest.parent.mkdir(parents=True, exist_ok=True)
    archived = None
    if dest.exists():
        if dest.read_bytes() == p.read_bytes():
            return {"status": "unchanged", "releases": len(releases), "path": str(dest)}
        archived = dest.with_name(f"bls-{utcnow():%Y%m%dT%H%M%S}.ics")
        dest.rename(archived)
    shutil.copyfile(p, dest)
    return {
        "status": "imported",
        "releases": len(releases),
        "path": str(dest),
        "archived_previous": str(archived) if archived else None,
    }


def _row(
    series_key: str,
    period,
    value,
    published: date | None,
    source_url: str,
    label: str,
    sha: str,
    method: str,
    sheet: str = "",
    code: str = "",
) -> dict:
    vid = f"{published.isoformat() if published else 'unknown-date'}@manual/{label}"
    return {
        "series_key": series_key,
        "period": pd.Timestamp(period).date(),
        "vintage_id": vid,
        "value": None if pd.isna(value) else float(value),
        "raw_value": None if not pd.isna(value) else "",
        "release_label": f"manual:{label}",
        "estimate_kind": "manual import",
        "release_quarter": "",
        "published_date": published,
        "archive_folder": f"manual/{label}",
        "source_file_url": source_url,
        "sheet": sheet,
        "source_series_code": code or series_key,
        "line_number": None,
        "extraction_method": method,
        "file_sha256": sha,
        "ingested_at": utcnow(),
    }


def import_long_csv(store: Store, path: str | Path, label: str) -> dict:
    content = Path(path).read_bytes()
    df = pd.read_csv(io.BytesIO(content))
    need = {"series_key", "period", "value", "published_date", "source_url"}
    if not need <= set(df.columns):
        raise SourceError(f"CSV needs columns {sorted(need)}; got {list(df.columns)}")
    unknown = sorted(set(df["series_key"]) - set(BY_KEY) - {V.GROWTH_KEY})
    if unknown:
        raise SourceError(f"Unknown series keys: {unknown}")
    if df["source_url"].isna().any():
        raise SourceError("Every row needs the official source_url it was transcribed from")
    sha = hashlib.sha256(content).hexdigest()
    rows = [
        _row(
            r.series_key,
            r.period,
            r.value,
            None if pd.isna(r.published_date) else pd.Timestamp(r.published_date).date(),
            r.source_url,
            label,
            sha,
            "manual-long-csv",
        )
        for r in df.itertuples()
    ]
    V.ensure_schema(store)
    inserted, conflicts, sample = V._insert_rows(store, rows)
    return {"rows": len(rows), "inserted": inserted, "conflicts": conflicts, "conflict_sample": sample[:3]}


_MONTH = re.compile(r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{4})$", re.I)


def _as_month(x) -> pd.Timestamp | None:
    if isinstance(x, pd.Timestamp | date):
        return pd.Timestamp(x).to_period("M").to_timestamp()
    s = str(x).strip()
    m = _MONTH.match(s)
    if m:
        return pd.Timestamp(f"{m.group(1)[:3]} 1 {m.group(2)}")
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", s):
        return pd.Timestamp(s).to_period("M").to_timestamp()
    return None


def parse_ces_vintages(content: bytes, series_key: str = "PAYROLLS") -> list[dict]:
    """Rows = releases, columns = reference months. The header row is the first row with ≥ 12 month labels; a
    release row's first cell must be a date (its publication date) — otherwise the row's date is unknown (NULL)."""
    sheets = pd.read_excel(io.BytesIO(content), sheet_name=None, header=None)
    sha = hashlib.sha256(content).hexdigest()
    for name, raw in sheets.items():
        hdr_idx = None
        for i in range(min(len(raw), 40)):
            months = [_as_month(v) for v in raw.iloc[i, 1:]]
            if sum(m is not None for m in months) >= 12:
                hdr_idx, cols = i, months
                break
        if hdr_idx is None:
            continue
        rows = []
        for i in range(hdr_idx + 1, len(raw)):
            first = raw.iloc[i, 0]
            if pd.isna(first):
                continue
            published = None
            if isinstance(first, pd.Timestamp | date):
                published = pd.Timestamp(first).date()
            else:
                try:
                    t = pd.to_datetime(str(first), errors="raise", format="mixed")
                    published = (
                        t.date()
                        if re.search(r"\d{1,2}[/-]\d{1,2}|\d{4}-\d{2}-\d{2}|\w+ \d{1,2},", str(first))
                        else None
                    )
                except (ValueError, TypeError):
                    published = None
            for j, m in enumerate(cols, start=1):
                if m is None:
                    continue
                v = pd.to_numeric(raw.iloc[i, j], errors="coerce")
                if pd.isna(v):
                    continue
                rows.append(
                    _row(
                        series_key,
                        m,
                        v,
                        published,
                        CESVIN_URL,
                        f"cesvin-{name}",
                        sha,
                        "manual-ces-vintage-workbook",
                        sheet=str(name),
                        code=str(first),
                    )
                )
        if rows:
            return rows
    raise SourceError(
        "No sheet with a row of ≥ 12 month labels followed by release rows: layout not recognised"
    )


def import_ces_vintages(store: Store, path: str | Path, series_key: str = "PAYROLLS") -> dict:
    rows = parse_ces_vintages(Path(path).read_bytes(), series_key)
    V.ensure_schema(store)
    inserted, conflicts, sample = V._insert_rows(store, rows)
    unknown = sum(r["published_date"] is None for r in rows)
    return {
        "rows": len(rows),
        "inserted": inserted,
        "conflicts": conflicts,
        "rows_with_unknown_publication_date": unknown,
        "conflict_sample": sample[:3],
    }
