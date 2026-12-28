"""U.S. Treasury Daily Par Yield Curve Rates (CSV per calendar year, from 1990).

Works of the U.S. Government are not subject to copyright (17 U.S.C. §105). Treasury's site-policies page
does not publish an explicit data license; see docs/data-sources.md.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import Source, for_source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
    "{year}/all?type={curve}&field_tdr_date_value={year}&page&_format=csv"
)
FIRST_YEAR = {"daily_treasury_yield_curve": 1990, "daily_treasury_real_yield_curve": 2003}


def parse_csv(text: str, column_to_key: dict[str, str]) -> list[Obs]:
    """Parse one year's CSV. Columns vary by year (tenors were added/removed); blanks/N/A are skipped."""
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "Date" not in reader.fieldnames:
        raise SourceError(f"Unexpected Treasury CSV header: {reader.fieldnames}")
    out = []
    for row in reader:
        d = datetime.strptime(row["Date"], "%m/%d/%Y").date()
        for col, key in column_to_key.items():
            v = (row.get(col) or "").strip()
            if not v or v.upper() == "N/A":
                continue  # tenor not published that day: no observation, not a zero
            out.append(Obs(key, d, float(v)))
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    today = date.today()
    curves: dict[str, dict[str, str]] = {}
    for i in for_source(Source.TREASURY):
        curve, col = i.source_series_id.split(":", 1)
        curves.setdefault(curve, {})[col] = i.key
    res = FetchResult()
    with client() as c:
        for curve, column_to_key in curves.items():
            latest = [store.series(k) for k in column_to_key.values()]
            if backfill or any(df.empty for df in latest):
                years = list(range(FIRST_YEAR[curve], today.year + 1))
            else:
                last = min(df["period"].max() for df in latest)
                years = list(range(min(last.year, today.year), today.year + 1))
            for y in years:
                r = request(c, "GET", URL.format(year=y, curve=curve))
                if r.status_code != 200:
                    raise SourceError(f"Treasury {curve} {y}: HTTP {r.status_code}")
                res.raw_paths.append(archive_raw("treasury", f"{curve}-{y}.csv", r.content))
                if not r.text.strip():
                    continue  # year with no data published (e.g. before a curve existed)
                res.observations += parse_csv(r.text, column_to_key)
            res.notes.append(f"{curve} {years[0]}-{years[-1]}")
    return res
