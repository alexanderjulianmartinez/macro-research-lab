"""Federal Reserve Board household debt service ratios (current DSR release) and the archived DSR/FOR series.

Two Board pages, read 2026-12-19:

1. **Household Debt Service Ratios** (current methodology), https://www.federalreserve.gov/releases/dsr/ —
   quarterly from 2005:Q1, "Household debt service payments as a percentage of disposable personal income;
   seasonally adjusted". Machine-readable file (non-DDP): `releases/dsr/data/FRB_dsr_xml.zip`, SDMX compact like
   the other release XML files, series `DSR_RATIO`, `MORTGAGE_DSR_RATIO`, `CONSUMER_DSR_RATIO` (UNIT "Percent",
   UNIT_MULT 1, FREQ 162 quarterly). About page (last update 2024-09-25): payments on mortgages, consumer loans
   (including student and auto loans) and lines of credit are "scheduled required payments reported in credit
   bureau data", divided by NIPA disposable personal income; mortgage DSR + consumer DSR = DSR; escrow (property
   tax and insurance bundled into mortgage payments) is included. Ringo (2024, FEDS Notes) says the credit bureau
   data are the FRBNY/Equifax Consumer Credit Panel, and the release publishes only the Board's aggregate ratios.
2. **Household Debt Service and Financial Obligations Ratios** (previous methodology, archived),
   https://www.federalreserve.gov/releases/housedebt/default.htm — "An archived version of the old DSR series
   will continue to be hosted [here], but will no longer be updated." DSR 1980:Q1-2024:Q1; the FOR was
   discontinued ("The final data update for the Financial Obligations Ratios (FOR) statistical release is
   2023:Q3"). The page links no XML/CSV file, only DDP (`Choose.aspx?rel=FOR`), which retires 2027-03-31, so we
   read the page's static HTML table (one GET; conditional GET thereafter). The old and new DSR measure
   different concepts (escrow, payment estimation); they are stored as separate keys and never spliced.

Terms: Board disclaimer (https://www.federalreserve.gov/disclaimer.htm, read 2026-12-19): "Unless otherwise
indicated, information on Board's website is in the public domain and may be copied and distributed without
permission. Please cite to the Board as the source of the information." Neither release page, the DSR about page
nor the XML file indicates otherwise (no third-party restriction is stated for the published ratios, although
the current DSR is computed from Equifax-sourced CCP records). Attribution: "Source: Board of Governors of the
Federal Reserve System."

Registry convention: `source_series_id` = "DSR:<SERIES_NAME>" (XML) or "HOUSEDEBT:<column>" (archived table,
columns FOR, DSR, DSR_MORTGAGE, DSR_CONSUMER). `fetch` writes only keys the registry assigns to source
"fed_dsr", so it is inert until the registry is changed.

Proposed G.19 addition (served by `board_release`, source `fed_board`, no new adapter needed): revolving credit
`G19:DTCTLR.M` and its seasonally adjusted flow `G19:DTCTLR_XDF_BA.M`. `G19_REVOLVING_EXPECT` holds the
attributes to add to `board_release.RELEASES["G19"].expect` so units are validated (not added here: that module
is not changed by this slice).
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime

from macro_lab.http import SourceError, client
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.sources.board_files import conditional_get, record_download, split_series_id
from macro_lab.sources.board_release import (
    BASE,
    FREQ_MONTHLY,
    FREQ_QUARTERLY,
    open_data_member,
    parse_release_xml,
)
from macro_lab.store import Obs, Store

SOURCE_VALUE = "fed_dsr"
DSR_URL = BASE + "dsr/data/FRB_dsr_xml.zip"
LEGACY_URL = BASE + "housedebt/default.htm"

DSR_EXPECT: dict[str, tuple[str, str, str]] = {
    sid: ("Percent", "1", FREQ_QUARTERLY) for sid in ("DSR_RATIO", "MORTGAGE_DSR_RATIO", "CONSUMER_DSR_RATIO")
}
# Archived table: TD `headers` attribute -> our column id, and the header text each id must carry.
LEGACY_COLUMNS = {"h2": "FOR", "h3 h4": "DSR", "h3 h5": "DSR_MORTGAGE", "h3 h6": "DSR_CONSUMER"}
LEGACY_HEADERS = {
    "h1": "Quarter",
    "h2": "FOR",
    "h3": "DSR",
    "h4": "Total",
    "h5": "Mortgage",
    "h6": "Consumer",
}
LEGACY_UNIT_TEXT = "as a percentage of disposable personal income; seasonally adjusted"

G19_REVOLVING_EXPECT: dict[str, tuple[str, str, str]] = {
    "DTCTLR.M": ("Currency", "1000000", FREQ_MONTHLY),  # revolving credit outstanding, SA level, $ millions
    "DTCTLR_XDF_BA.M": ("Currency", "1000000", FREQ_MONTHLY),  # SA flow (break-adjusted change), $ millions
}

_TAG = re.compile(r"<[^>]+>")


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", fragment))).strip()


def parse_quarter(label: str) -> date:
    """'1980:1' -> 1980-01-01 (first day of the quarter, the store's convention)."""
    m = re.fullmatch(r"(\d{4}):([1-4])", label.strip())
    if not m:
        raise SourceError(f"Board housedebt: unrecognised quarter {label!r}")
    return date(int(m.group(1)), 3 * int(m.group(2)) - 2, 1)


def parse_legacy_html(text: str, wanted: dict[str, str]) -> list[Obs]:
    """Parse the archived DSR/FOR table. `wanted` maps column id (FOR, DSR, ...) -> registry key.

    "ND" cells (no data: the FOR after 2023:Q3) are not observations. Header labels and the unit sentence are
    checked so that a re-laid-out page fails instead of shifting columns.
    """
    if LEGACY_UNIT_TEXT not in _text(text):
        raise SourceError("Board housedebt: unit statement not found (page changed?)")
    for hid, label in LEGACY_HEADERS.items():
        m = re.search(rf'<th[^>]*\bid="{hid}"[^>]*>(.*?)</th>', text, re.I | re.S)
        if not m or _text(m.group(1)) != label:
            raise SourceError(
                f"Board housedebt: header {hid} is {m and _text(m.group(1))!r}, expected {label!r}"
            )
    unknown = set(wanted) - set(LEGACY_COLUMNS.values())
    if unknown:
        raise SourceError(f"Board housedebt: unknown columns {sorted(unknown)}")
    out: dict[str, dict[date, float]] = {c: {} for c in wanted}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.I | re.S):
        cells = dict(
            (h, _text(v))
            for h, v in re.findall(r'<td[^>]*\bheaders="([^"]+)"[^>]*>(.*?)</td>', row, re.I | re.S)
        )
        if "h1" not in cells:
            continue
        period = parse_quarter(cells["h1"])
        for hdr, col in LEGACY_COLUMNS.items():
            if col not in wanted:
                continue
            raw = cells.get(hdr)
            if raw is None:
                raise SourceError(f"Board housedebt {cells['h1']}: missing column {col}")
            if raw == "ND":
                continue
            try:
                value = float(raw)
            except ValueError as e:
                raise SourceError(f"Board housedebt {cells['h1']} {col}: non-numeric {raw!r}") from e
            if period in out[col]:
                raise SourceError(f"Board housedebt: duplicate quarter {cells['h1']}")
            out[col][period] = value
    empty = [c for c, v in out.items() if not v]
    if empty:
        raise SourceError(f"Board housedebt: no observations for {empty}")
    return [Obs(wanted[c], p, v) for c, vals in out.items() for p, v in sorted(vals.items())]


def wanted_by_file() -> dict[str, dict[str, str]]:
    """Registered keys of this source grouped by file prefix -> {series/column id: key}."""
    groups: dict[str, dict[str, str]] = {}
    for i in INDICATORS:
        if i.source.value != SOURCE_VALUE:
            continue
        prefix, sid = split_series_id(i.source_series_id, ("DSR", "HOUSEDEBT"), i.key)
        groups.setdefault(prefix, {})[sid] = i.key
    return groups


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    groups = wanted_by_file()
    if not groups:
        return FetchResult(notes=["fed_dsr: no debt service indicators registered"])
    res = FetchResult()
    published: dict[str, datetime | None] = {}
    with client(timeout=120) as c:
        for prefix, wanted in groups.items():
            url = DSR_URL if prefix == "DSR" else LEGACY_URL
            try:
                r = conditional_get(c, store, url, wanted.values(), backfill)
                if r is None:
                    res.notes.append(f"{prefix}: not modified")
                    continue
                if prefix == "DSR":
                    unknown = set(wanted) - set(DSR_EXPECT)
                    if unknown:
                        raise SourceError(f"DSR: no expected unit/frequency recorded for {sorted(unknown)}")
                    with open_data_member(r.content) as f:
                        obs = parse_release_xml(f, wanted, DSR_EXPECT)
                else:
                    obs = parse_legacy_html(r.text, wanted)
            except SourceError as e:
                res.errors.append(f"{prefix}: {e}")
                continue
            raw, lm = record_download(store, SOURCE_VALUE, prefix.lower(), url, r, obs)
            res.raw_paths.append(raw)
            res.observations += obs
            published[prefix] = lm
            res.notes.append(f"{prefix}: {len(obs)} obs (Last-Modified {r.headers.get('last-modified')})")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    res.not_modified = not res.observations and not res.errors
    res.source_published_at = next(iter(published.values())) if len(published) == 1 else None
    return res
