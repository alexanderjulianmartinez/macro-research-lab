"""U.S. Census Bureau economic indicators via the keyless full-program files (econ_getzippedfile).

The Census Data API now requires a key; these zip files (one CSV per program) do not. Census data are works of
the U.S. Government (17 U.S.C. §105). Each file states "DATA UPDATED ON", recorded as the source publication time.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import Source, for_source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

URL = "https://www.census.gov/econ_getzippedfile/?programCode={program}"


def _sections(text: str) -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    current = None
    for row in csv.reader(io.StringIO(text)):
        if len(row) == 1 and row[0].isupper() and row[0].strip():
            current = row[0].strip()
            out[current] = []
        elif current and row:
            out[current].append(row)
    return out


def parse_program(text: str, wanted: dict[tuple[str, str], str]) -> tuple[list[Obs], datetime | None]:
    """`wanted` maps (category_code, data_type_code) -> registry key. Seasonally adjusted U.S. values only."""
    sec = _sections(text)

    def table(name: str) -> list[dict]:
        rows = sec.get(name) or []
        return [dict(zip(rows[0], r, strict=False)) for r in rows[1:]] if rows else []

    cats = {r["cat_code"]: r["cat_idx"] for r in table("CATEGORIES")}
    dts = {r["dt_code"]: r["dt_idx"] for r in table("DATA TYPES")}
    geos = {r["geo_code"]: r["geo_idx"] for r in table("GEO LEVELS")}
    periods = {r["per_idx"]: datetime.strptime(r["per_name"], "%b-%Y").date() for r in table("TIME PERIODS")}
    us = geos.get("US")
    target = {}
    for (cat, dt), key in wanted.items():
        if cat not in cats or dt not in dts:
            raise SourceError(f"Census program file lacks {cat}/{dt}")
        target[(cats[cat], dts[dt])] = key
    out = []
    for r in table("DATA"):
        k = (r["cat_idx"], r["dt_idx"])
        if k in target and r["et_idx"] == "0" and r["geo_idx"] == us and r["is_adj"] == "1":
            v = r["val"].strip()
            if v and v.replace(".", "", 1).replace("-", "", 1).isdigit():
                out.append(Obs(target[k], periods[r["per_idx"]], float(v)))
            else:
                out.append(Obs(target[k], periods[r["per_idx"]], None, f"Source value {v!r} (unavailable)"))
    updated = None
    if sec.get("DATA UPDATED ON"):
        raw = ",".join(sec["DATA UPDATED ON"][0]).strip()  # e.g. "Wednesday, 16-Dec-26 07:30:39 EST"
        try:
            updated = datetime.strptime(raw.rsplit(" ", 1)[0], "%A, %d-%b-%y %H:%M:%S")  # Eastern wall clock
        except ValueError:
            updated = None
    return out, updated


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    from zoneinfo import ZoneInfo

    by_program: dict[str, dict[tuple[str, str], str]] = {}
    for i in for_source(Source.CENSUS):
        program, cat, dt = i.source_series_id.split(":")
        by_program.setdefault(program, {})[(cat, dt)] = i.key
    res = FetchResult()
    published = []
    with client(timeout=120) as c:
        for program, wanted in by_program.items():
            r = request(c, "GET", URL.format(program=program))
            if r.status_code != 200:
                raise SourceError(f"Census {program}: HTTP {r.status_code}")
            res.raw_paths.append(archive_raw("census", f"{program}.zip", r.content))
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                name = next(n for n in z.namelist() if n.endswith(".csv"))
                text = z.read(name).decode("utf-8", errors="replace")
            obs, updated = parse_program(text, wanted)
            res.observations += obs
            if updated:
                utc = (
                    updated.replace(tzinfo=ZoneInfo("America/New_York"))
                    .astimezone(ZoneInfo("UTC"))
                    .replace(tzinfo=None)
                )
                published.append(utc)
            res.notes.append(f"{program}: {len(obs)} obs, data updated {updated}")
    res.source_published_at = max(published) if published else None
    return res
