"""FOMC federal funds target (range) history from the Board's open market operations pages.

https://www.federalreserve.gov/monetarypolicy/openmarket.htm (2003-present) and openmarket_archive.htm
(1990-2002). Board website information is public domain unless otherwise indicated; the Board asks to be
cited as the source (https://www.federalreserve.gov/disclaimer.htm, verified 2026-12-17).

Dates are the effective dates listed by the Board. Announcement timestamps are not on these pages.
"""

from __future__ import annotations

import html
import re
from datetime import datetime

from macro_lab.http import SourceError, client, request
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

PAGES = [
    "https://www.federalreserve.gov/monetarypolicy/openmarket.htm",
    "https://www.federalreserve.gov/monetarypolicy/openmarket_archive.htm",
]

_YEAR_BLOCK = re.compile(r"<h4>\s*(\d{4})\s*</h4>(.*?)</table>", re.S)
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_DATE = re.compile(r"([A-Z][a-z]+)\s+(\d{1,2})")
_LEVEL = re.compile(r"(\d+(?:\.\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?))?")


def _text(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def _bp(s: str) -> int | None:
    s = s.strip()
    if s.isdigit():
        return int(s)
    return 0 if s in ("...", "") else None  # "..." = no change; ranges like "75-100" are not a single number


def _change(inc: str, dec: str) -> int | None:
    a, b = _bp(inc), _bp(dec)
    return None if a is None or b is None else a - b


def parse_page(page: str) -> list[dict]:
    """Return decisions as dicts: effective date, lower, upper, change_bp (from the increase/decrease columns)."""
    out = []
    for year, block in _YEAR_BLOCK.findall(page):
        for row in _ROW.findall(block):
            cells = [_text(c) for c in _CELL.findall(row)]
            if len(cells) != 4:
                continue
            m = _DATE.search(cells[0])
            lv = _LEVEL.search(cells[3])
            if not m or not lv:
                raise SourceError(f"Unparseable FOMC row {cells}")
            eff = datetime.strptime(f"{m.group(1)} {m.group(2)} {year}", "%B %d %Y").date()
            lo = float(lv.group(1))
            hi = float(lv.group(2)) if lv.group(2) else lo
            out.append({"date": eff, "lower": lo, "upper": hi, "change_bp": _change(cells[1], cells[2])})
    return out


def validate(decisions: list[dict]) -> list[str]:
    """Cross-check levels against the published increase/decrease columns. Returns human-readable warnings."""
    warnings = []
    ds = sorted(decisions, key=lambda d: d["date"])
    for prev, cur in zip(ds, ds[1:], strict=False):
        implied = round((cur["upper"] - prev["upper"]) * 100)
        if cur["change_bp"] is not None and implied != cur["change_bp"]:
            warnings.append(
                f"{cur['date']}: level change {implied}bp != published change {cur['change_bp']}bp"
            )
    if len({d["date"] for d in ds}) != len(ds):
        raise SourceError("Duplicate FOMC effective dates")
    return warnings


def to_observations(decisions: list[dict]) -> list[Obs]:
    out = []
    for d in decisions:
        out.append(Obs("FFR_LOWER", d["date"], d["lower"]))
        out.append(Obs("FFR_UPPER", d["date"], d["upper"]))
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    decisions: list[dict] = []
    with client() as c:
        for url in PAGES:
            r = request(c, "GET", url)
            if r.status_code != 200:
                raise SourceError(f"Fed {url}: HTTP {r.status_code}")
            res.raw_paths.append(archive_raw("fed", url.rsplit("/", 1)[1], r.content))
            decisions += parse_page(r.text)
    if len(decisions) < 50:
        raise SourceError(f"Only {len(decisions)} FOMC decisions parsed; page layout may have changed")
    res.notes += validate(decisions)
    res.observations = to_observations(decisions)
    res.notes.append(
        f"{len(decisions)} FOMC target changes {min(d['date'] for d in decisions)}..{max(d['date'] for d in decisions)}"
    )
    return res
