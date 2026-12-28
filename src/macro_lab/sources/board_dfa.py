"""Distributional Financial Accounts (DFA) of the United States (Federal Reserve Board), CSV download.

Overview page: https://www.federalreserve.gov/releases/z1/dataviz/dfa/ (read 2026-12-19, "Last Update: December
18, 2026"). "Download the full data set here: Raw Data: CSV (ZIP)" ->
`releases/z1/dataviz/download/zips/dfa.zip` (0.9 MB; 27 files). Quarterly from 1989:Q3 to the latest Z.1 quarter.

What the DFA are (quoting the page): they "use distributional information from the SCF to allocate the Financial
Accounts aggregate measures of assets and liabilities to different wealth, income, and other socioeconomic
sub-populations", interpolating the triennial Survey of Consumer Finances between survey years "and forecasting
these balance sheets for each quarter beyond the most recent survey year". So quarterly movements within a group
are largely the Z.1 aggregates distributed with slowly moving shares, and the most recent quarters are model
extrapolations until the next SCF is incorporated. The whole history is re-estimated with each update.

Files used (all the same column layout: Date "1989:Q3", Category, Net worth, Assets, ..., Liabilities, Home
mortgages, Consumer credit, Other liabilities):
- `dfa-networth-levels.csv` / `dfa-networth-shares.csv`: wealth percentile groups TopPt1 (top 0.1%),
  RemainingTop1 (99-99.9), Next9 (90-99), Next40 (50-90), Bottom50.
- `dfa-income-levels.csv` / `dfa-income-shares.csv`: income percentile groups pct99to100 ... pct00to20.
Levels are millions of dollars (verified: the five wealth groups' net worth sums to $186.0 trillion for 2026:Q3,
the household-only part of Z.1 net worth; the Z.1 household *and nonprofit* total is $196.3 trillion); shares
are percent of the household total. Not seasonally adjusted (end-of-quarter balance sheet values).

Terms: Board disclaimer (https://www.federalreserve.gov/disclaimer.htm, read 2026-12-19): public domain "unless
otherwise indicated"; cite the Board. The DFA pages indicate no other terms (searched for proprietary /
copyright / license / permission / restriction; none). Inputs are Board products (Z.1 and SCF). Attribution:
"Source: Board of Governors of the Federal Reserve System, Distributional Financial Accounts."

Registry convention: `source_series_id` = "DFA:<table>:<Category>:<column>", e.g.
"DFA:networth-levels:Bottom50:Net worth". `fetch` writes only keys the registry assigns to source "fed_dfa",
so it is inert until the registry is changed.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date

from macro_lab.http import SourceError, client
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.sources.board_files import conditional_get, record_download, split_series_id
from macro_lab.sources.board_release import BASE
from macro_lab.store import Obs, Store

SOURCE_VALUE = "fed_dfa"
URL = BASE + "z1/dataviz/download/zips/dfa.zip"

WEALTH_GROUPS = frozenset({"TopPt1", "RemainingTop1", "Next9", "Next40", "Bottom50"})
INCOME_GROUPS = frozenset({"pct99to100", "pct80to99", "pct60to80", "pct40to60", "pct20to40", "pct00to20"})
# table -> the exact set of categories it must contain (a redefinition of groups fails the fetch)
TABLES: dict[str, frozenset[str]] = {
    "networth-levels": WEALTH_GROUPS,
    "networth-shares": WEALTH_GROUPS,
    "income-levels": INCOME_GROUPS,
    "income-shares": INCOME_GROUPS,
}
MAX_MEMBER = 50_000_000


def parse_quarter(label: str) -> date:
    m = re.fullmatch(r"(\d{4}):Q([1-4])", label.strip())
    if not m:
        raise SourceError(f"DFA: unrecognised Date {label!r}")
    return date(int(m.group(1)), 3 * int(m.group(2)) - 2, 1)


def parse_table(text: str, table: str, wanted: dict[tuple[str, str], str]) -> list[Obs]:
    """Parse one DFA CSV. `wanted` maps (Category, column) -> registry key."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise SourceError(f"DFA {table}: empty file")
    cols = set(rows[0])
    if not {"Date", "Category"} <= cols:
        raise SourceError(f"DFA {table}: missing Date/Category columns")
    missing_cols = {c for _, c in wanted} - cols
    if missing_cols:
        raise SourceError(f"DFA {table}: columns {sorted(missing_cols)} not found")
    cats = {r["Category"] for r in rows}
    if cats != TABLES[table]:
        raise SourceError(f"DFA {table}: categories changed to {sorted(cats)}")
    out: list[Obs] = []
    seen: set[tuple[str, date]] = set()
    for r in rows:
        p = parse_quarter(r["Date"])
        for (cat, col), key in wanted.items():
            if r["Category"] != cat:
                continue
            raw = (r[col] or "").strip()
            if not raw:
                raise SourceError(f"DFA {table} {r['Date']} {cat} {col}: blank value")
            if (key, p) in seen:
                raise SourceError(f"DFA {table}: duplicate {r['Date']} {cat}")
            seen.add((key, p))
            out.append(Obs(key, p, float(raw)))
    absent = set(wanted.values()) - {o.series_key for o in out}
    if absent:
        raise SourceError(f"DFA {table}: no rows for {sorted(absent)}")
    return sorted(out, key=lambda o: (o.series_key, o.period))


def parse_zip(content: bytes, wanted: dict[str, dict[tuple[str, str], str]]) -> list[Obs]:
    """`wanted`: table -> {(Category, column): key}. Reads `dfa-<table>.csv` members of the zip."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as e:
        raise SourceError(f"DFA download is not a zip: {content[:80]!r}") from e
    names = {i.filename: i for i in zf.infolist()}
    obs: list[Obs] = []
    for table, w in wanted.items():
        name = f"dfa-{table}.csv"
        if name not in names:
            raise SourceError(f"DFA zip no longer contains {name}")
        if names[name].file_size > MAX_MEMBER:
            raise SourceError(f"DFA {name} is {names[name].file_size} bytes")
        obs += parse_table(zf.read(name).decode("utf-8-sig"), table, w)
    return obs


def wanted() -> dict[str, dict[tuple[str, str], str]]:
    out: dict[str, dict[tuple[str, str], str]] = {}
    for i in INDICATORS:
        if i.source.value != SOURCE_VALUE:
            continue
        _, rest = split_series_id(i.source_series_id, ("DFA",), i.key)
        parts = rest.split(":")
        if len(parts) != 3 or parts[0] not in TABLES or parts[1] not in TABLES[parts[0]]:
            raise SourceError(f"{i.key}: bad DFA series id {i.source_series_id!r}")
        out.setdefault(parts[0], {})[(parts[1], parts[2])] = i.key
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    want = wanted()
    if not want:
        return FetchResult(notes=["fed_dfa: no DFA indicators registered"])
    keys = [k for w in want.values() for k in w.values()]
    with client(timeout=120) as c:
        r = conditional_get(c, store, URL, keys, backfill)
    if r is None:
        return FetchResult(not_modified=True, notes=["DFA: not modified"])
    obs = parse_zip(r.content, want)
    raw, lm = record_download(store, SOURCE_VALUE, "dfa", URL, r, obs)
    return FetchResult(
        observations=obs,
        raw_paths=[raw],
        source_published_at=lm,
        notes=[f"DFA: {len(obs)} obs (Last-Modified {r.headers.get('last-modified')})"],
    )
