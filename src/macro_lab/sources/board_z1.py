"""Financial Accounts of the United States (Z.1), household and nonprofit sector balance sheet (Board XML file).

Release page: https://www.federalreserve.gov/releases/z1/ (read 2026-12-19; 2026:Q3 release of 2026-12-10, next
release 2027-03-11). The page offers "Data Download XML | CSV | JSON"; we use the XML zip
`releases/z1/data/FRB_Z1_xml.zip` (37.7 MB zip, one 621 MB SDMX compact `Z1_data.xml`, ~41,700 series, full
history), which is the release-page file the Board's DDP-retirement FAQ names as the continuing machine-readable
access. It is parsed with `board_release.parse_release_xml` (streamed; ~15 s), so UNIT / UNIT_MULT / FREQ are
validated per series. Series identifiers are the Z.1 codes (`FL152090005.Q` = households and nonprofit
organizations; net worth). In the 2026:Q3 release the household balance sheet formerly numbered B.101 appears as
table "S1M.b Households and nonprofit organizations" (table numbering changed; the series codes did not).

Concepts and caveats:
- Levels (FL/LM prefixes) are end-of-quarter amounts outstanding, millions of dollars, **not seasonally
  adjusted**; LM series are at market value (equities, real estate), so they move with asset prices.
- `FA156012005.Q` (disposable personal income) is a flow at a seasonally adjusted annual rate, from BEA.
- `FL152090006.Q` is the Board's own ratio, net worth as a percentage of disposable personal income.
- Before 1952 the XML carries year-end values only (1945:Q4, 1946:Q4, ... stored on the Q4 period); quarterly
  observations start in 1952. Each quarterly release revises history (we keep every vintage).
- The sector combines households with nonprofit organizations; the Board's distributional accounts
  (`board_dfa.py`) split household wealth by group.

Terms: Board disclaimer (https://www.federalreserve.gov/disclaimer.htm, read 2026-12-19): public domain "unless
otherwise indicated"; cite the Board. The Z.1 release page, its technical Q&A page and the XML header indicate no
other terms (searched for proprietary/copyright/license/permission/restriction; none). Some Z.1 inputs are
compiled from third-party data, but the published Z.1 series carry no restriction notice. Attribution: "Source:
Board of Governors of the Federal Reserve System, Financial Accounts of the United States (Z.1)."

Registry convention: `source_series_id` = "Z1:<series code>". `fetch` writes only keys the registry assigns to
source "fed_z1", so it is inert until the registry is changed.
"""

from __future__ import annotations

from macro_lab.http import SourceError, client
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.sources.board_files import conditional_get, record_download, split_series_id
from macro_lab.sources.board_release import BASE, FREQ_QUARTERLY, open_data_member, parse_release_xml
from macro_lab.store import Store

SOURCE_VALUE = "fed_z1"
URL = BASE + "z1/data/FRB_Z1_xml.zip"

_USD = ("Currency", "1000000", FREQ_QUARTERLY)
# Series this adapter knows how to validate: code -> expected (UNIT, UNIT_MULT, FREQ), verified 2026-12-19.
EXPECT: dict[str, tuple[str, str, str]] = {
    "FL152090005.Q": _USD,  # net worth
    "FL154090005.Q": _USD,  # total financial assets
    "FL154190005.Q": _USD,  # total liabilities
    "FL153165105.Q": _USD,  # one-to-four-family residential mortgages (liability)
    "FL153166000.Q": _USD,  # consumer credit (liability)
    "LM155035015.Q": _USD,  # households' owner-occupied real estate at market value
    "LM153064105.Q": _USD,  # corporate equities held directly, market value
    "FA156012005.Q": _USD,  # disposable personal income, SAAR
    "FL152090006.Q": ("Percent", "1", FREQ_QUARTERLY),  # net worth as % of disposable personal income
}


def wanted() -> dict[str, str]:
    out: dict[str, str] = {}
    for i in INDICATORS:
        if i.source.value == SOURCE_VALUE:
            _, code = split_series_id(i.source_series_id, ("Z1",), i.key)
            out[code] = i.key
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    want = wanted()
    if not want:
        return FetchResult(notes=["fed_z1: no Z.1 indicators registered"])
    unknown = set(want) - set(EXPECT)
    if unknown:
        raise SourceError(
            f"Z.1: record expected UNIT/UNIT_MULT/FREQ in board_z1.EXPECT for {sorted(unknown)}"
        )
    with client(timeout=600) as c:
        r = conditional_get(c, store, URL, want.values(), backfill)
    if r is None:
        return FetchResult(not_modified=True, notes=["Z1: not modified"])
    with open_data_member(r.content) as f:
        obs = parse_release_xml(f, want, EXPECT)
    raw, lm = record_download(store, SOURCE_VALUE, "z1", URL, r, obs)
    return FetchResult(
        observations=obs,
        raw_paths=[raw],
        source_published_at=lm,
        notes=[f"Z1: {len(obs)} obs (Last-Modified {r.headers.get('last-modified')})"],
    )
