"""Cabinet Office (ESRI) Quarterly Estimates of GDP: Japan real GDP, seasonally adjusted, annualized level.

Terms (Cabinet Office "About this Homepage: Notice on Terms of Use, Links, etc.", https://www.cao.go.jp/en/notice-e.html,
"Last update: June 9, 2023", verified 2026-12-19; ESRI's Website Information page points to it): Content "may be
freely used, copied, publicly transmitted, translated or otherwise modified" ... "Commercial use of Content is also
permitted." "numerical data and data in Simple tables, graphs, and so forth are not subject to copyright." Users
"must cite the source", e.g. "Source: XX Survey (the Cabinet Office) (URL of the relevant page)", and must state
when content was edited. Based on the Government of Japan Standard Terms of Use 2.0 (CC BY 4.0-compatible).
Attribution: "Source: Quarterly Estimates of GDP (Cabinet Office, Economic and Social Research Institute)
(https://www.esri.cao.go.jp/en/sna/sokuhou/sokuhou_top.html). Growth rates are our calculations." No key.

Access: the CSV path changes with every release (e.g. .../files/2026/qe263_2/tables/gaku-jk2632.csv for the
2nd preliminary Jul-Sep 2026 estimate), so each run reads the English QE top page, follows its "Time series table"
link to the current release menu and takes the "Real, Seasonally Adjusted Series" CSV (`gaku-jk*.csv`) from it:
three GETs of official pages, no scraping workaround. The CSV's Last-Modified header is recorded as the source
publication time. Header checks (real SA series, chained 2020 yen, annual-rate note, GDP column) fail loudly on a
benchmark/base-year change instead of recording a whole-history revision.

`fetch` writes only the keys below that the registry assigns to the "esri" source (inert until registered).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

TOP = "https://www.esri.cao.go.jp/en/sna/sokuhou/sokuhou_top.html"
SOURCE_VALUE = "esri"  # registry Source enum value this adapter serves
UNIT = "Billions of Chained (2020) Yen"
_QUARTER = {"1- 3.": 1, "4- 6.": 2, "7- 9.": 3, "10-12.": 4}


@dataclass(frozen=True)
class Series:
    key: str
    column: str  # English column label (header row)
    sid: str = "gaku-jk (Real, Seasonally Adjusted Series): GDP (Expenditure Approach)"


SERIES = [Series("JP_GDP_REAL", "GDP(Expenditure Approach)")]
BY_KEY = {s.key: s for s in SERIES}


def find_menu_url(html: str, base: str = TOP) -> str:
    """QE top page -> the current release's time-series menu (…/files/YYYY/qeNNN[_N]/gdemenuea.html)."""
    links = re.findall(r'href="([^"]*/sokuhou/files/\d{4}/qe\d+(?:_\d+)?/gdemenuea\.html)"', html)
    if len(set(links)) != 1:
        raise SourceError(
            f"ESRI: expected one time-series menu link on the QE top page, found {sorted(set(links))}"
        )
    return urljoin(base, links[0])


def find_csv_url(html: str, base: str) -> str:
    """Release menu -> the 'Real, Seasonally Adjusted Series' level CSV (gaku-jk*.csv)."""
    links = re.findall(r'href="([^"]*/tables/gaku-jk\d+\.csv)"', html)
    if len(set(links)) != 1:
        raise SourceError(
            f"ESRI: expected one gaku-jk CSV link on the release menu, found {sorted(set(links))}"
        )
    return urljoin(base, links[0])


def release_id(url: str) -> str:
    m = re.search(r"/(qe\d+(?:_\d+)?)/", url)
    return m.group(1) if m else "unknown"


def parse_csv(text: str, spec: Series) -> list[Obs]:
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 10:
        raise SourceError("ESRI: CSV too short")
    head = " ".join(c for r in rows[:2] for c in r)
    if "実質季節調整系列" not in head or "Real, Seasonally Adjusted Series" not in head:
        raise SourceError("ESRI: not the real seasonally adjusted series table")
    if f"({UNIT})" not in head:
        raise SourceError(f"ESRI: unit changed (expected {UNIT!r}); header: {head[:200]!r}")
    if not any("年率" in (r[0] if r else "") for r in rows[-10:]):
        raise SourceError("ESRI: the 'shown at annual rates' (年率) note is missing")
    col = next((r.index(spec.column) for r in rows[:10] if spec.column in r), None)
    if col is None:
        raise SourceError(f"ESRI: column {spec.column!r} not found")
    obs: list[Obs] = []
    year: int | None = None
    for r in rows:
        if not r or not r[0].strip():
            continue
        m = re.fullmatch(r"\s*(?:(\d{4})/\s*)?(1- 3\.|4- 6\.|7- 9\.|10-12\.)\s*", r[0])
        if not m:
            continue
        if m.group(1):
            year = int(m.group(1))
        q = _QUARTER[m.group(2)]
        if year is None:
            raise SourceError(f"ESRI: quarter row before any year: {r[0]!r}")
        period = date(year, 3 * q - 2, 1)
        raw = r[col].replace(",", "").strip() if col < len(r) else ""
        if not raw:
            if obs:
                obs.append(Obs(spec.key, period, None, "no value in source"))
            continue
        try:
            obs.append(Obs(spec.key, period, float(raw)))
        except ValueError as e:
            raise SourceError(f"ESRI: bad value {raw!r} for {period}") from e
    while obs and obs[-1].value is None:
        obs.pop()
    if not obs:
        raise SourceError("ESRI: no observations")
    periods = [o.period for o in obs]
    if len(set(periods)) != len(periods) or periods != sorted(periods):
        raise SourceError("ESRI: quarters duplicated or out of order")
    return obs


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    """The level table is small (~40 KB) and fully revised each release, so it is always read whole."""
    res = FetchResult()
    with client() as c:
        r = request(c, "GET", TOP)
        if r.status_code != 200:
            raise SourceError(f"ESRI QE top page: HTTP {r.status_code}")
        menu = find_menu_url(r.text)
        r = request(c, "GET", menu)
        if r.status_code != 200:
            raise SourceError(f"ESRI release menu {menu}: HTTP {r.status_code}")
        url = find_csv_url(r.text, menu)
        r = request(c, "GET", url)
        if r.status_code != 200:
            raise SourceError(f"ESRI {url}: HTTP {r.status_code}")
        rel = release_id(url)
        res.raw_paths.append(archive_raw(SOURCE_VALUE, f"{rel}-{url.rsplit('/', 1)[-1]}", r.content))
        try:
            text = r.content.decode("cp932")
        except UnicodeDecodeError:
            text = r.content.decode("utf-8-sig")
        lm = r.headers.get("last-modified")
        for k in keys:
            try:
                obs = parse_csv(text, BY_KEY[k])
            except SourceError as e:
                res.errors.append(str(e))
                continue
            res.observations += obs
            res.notes.append(
                f"{k} {len(obs)} obs (latest {obs[-1].period}) release {rel}, Last-Modified {lm}"
            )
        if lm and res.observations:
            res.source_published_at = parsedate_to_datetime(lm).replace(tzinfo=None)
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["esri: no ESRI indicators registered"])
    return fetch_series(keys, store, backfill)
