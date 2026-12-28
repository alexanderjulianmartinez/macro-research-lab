"""Federal Reserve Board H.8, Assets and Liabilities of Commercial Banks in the United States (release XML zip).

Source file: https://www.federalreserve.gov/releases/h8/data/FRB_H8_xml.zip, linked from the H.8 landing page
(the Board-hosted, non-DDP path that remains after the DDP retirement; see docs/fed-ddp-migration.md). One SDMX-ML
1.0 compact file (H8_data.xml, ~80 MB uncompressed, ~8 MB zipped) with the full history, parsed with the helpers of
`sources/board_release.py` (imported, not modified).

Terms: Board website information is public domain unless otherwise indicated; cite the Board
(https://www.federalreserve.gov/disclaimer.htm, "Last Update: August 02, 2024", read 2026-12-19). The H.8 is a
Board statistical release; no non-Board material is involved.

What the H.8 publishes (https://www.federalreserve.gov/releases/h8/about.htm, read 2026-12-19): "Monthly levels are
pro rata averages of weekly data"; weekly levels are "as of close-of-business Wednesday". "All percent changes have
been adjusted to remove the effects of nonbank structure activity of $5 billion or more", and "Past levels are
adjusted proportionally based on a ratio calculated at the time of the panel shift or merger" (subset data). The
published LEVELS are therefore NOT break-adjusted for every reclassification, while the published annualized
growth rates (series ending ...NCBCMG, "annual growth rate (break adjusted)") are. Growth computed from stored levels
can differ materially from the Board's break-adjusted growth (2026-11: consumer loans 4.7% y/y from levels vs 5.6%
from the Board's monthly rates), so both are stored and reports prefer the break-adjusted rates. The release is
"typically available to the public by 4:15 p.m. each Friday"; history is revised (benchmarks, seasonal factors).

Period convention (as board_release): monthly observations (dated at month end in the XML) are stored as the first
day of the month.

`fetch` writes only keys that the registry assigns to the "fed_board_h8" source and that are listed in SERIES, so it
is inert until the registry is changed. Unit, multiplier and frequency are validated on every fetch.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.sources.board_release import BASE, FREQ_MONTHLY, open_data_member, parse_release_xml
from macro_lab.store import Store, archive_raw

SOURCE_VALUE = "fed_board_h8"  # registry Source enum value this adapter serves
PATH = "h8/data/FRB_H8_xml.zip"
URL = BASE + PATH
RELEASE_PREFIX = "H8"  # registry source_series_id is "H8:<SERIES_NAME>"

LEVEL = ("Currency", "1000000", FREQ_MONTHLY)  # millions of dollars, monthly average
GROWTH = ("Percent:_Per_Year", "1", FREQ_MONTHLY)  # annualized percent change, break adjusted


@dataclass(frozen=True)
class Series:
    key: str
    sid: str  # H.8 SERIES_NAME (all commercial banks, seasonally adjusted)
    expect: tuple[str, str, str]  # UNIT, UNIT_MULT, FREQ


SERIES = [
    Series("BANK_CREDIT", "B1001NCBAM", LEVEL),
    Series("CI_LOANS", "B1023NCBAM", LEVEL),
    Series("CONSUMER_LOANS_BANKS", "B1029NCBAM", LEVEL),
    Series("CC_LOANS_BANKS", "B1247NCBAM", LEVEL),
    Series("RE_LOANS", "B1026NCBAM", LEVEL),
    Series("RRE_LOANS", "B1221NCBAM", LEVEL),
    Series("CRE_LOANS", "B3219NCBAM", LEVEL),
    Series("BANK_CREDIT_GROWTH", "B1001NCBCMG", GROWTH),
    Series("CI_LOANS_GROWTH", "B1023NCBCMG", GROWTH),
    Series("CONSUMER_LOANS_BANKS_GROWTH", "B1029NCBCMG", GROWTH),
    Series("CC_LOANS_BANKS_GROWTH", "B1247NCBCMG", GROWTH),
    Series("RE_LOANS_GROWTH", "B1026NCBCMG", GROWTH),
    Series("RRE_LOANS_GROWTH", "B1221NCBCMG", GROWTH),
    Series("CRE_LOANS_GROWTH", "B3219NCBCMG", GROWTH),
]
BY_KEY = {s.key: s for s in SERIES}
EXPECT = {s.sid: s.expect for s in SERIES}


def registered() -> dict[str, str]:
    """{H.8 series id: registry key} for keys registered to this source; ids must match SERIES."""
    out: dict[str, str] = {}
    for i in INDICATORS:
        if i.source.value != SOURCE_VALUE:
            continue
        spec = BY_KEY.get(i.key)
        if spec is None:
            raise SourceError(f"{i.key}: not an H.8 series known to sources/board_h8.py")
        if i.source_series_id != f"{RELEASE_PREFIX}:{spec.sid}":
            raise SourceError(f"{i.key}: registry id {i.source_series_id!r} != H8:{spec.sid}")
        out[spec.sid] = i.key
    return out


def parse_zip(zip_bytes: bytes, wanted: dict[str, str]):
    with open_data_member(zip_bytes) as f:
        return parse_release_xml(f, wanted, {sid: EXPECT[sid] for sid in wanted})


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    wanted = registered()
    if not wanted:
        return FetchResult(notes=["fed_board_h8: no H.8 indicators registered"])
    cached = store.cache_get(URL)
    have_history = all(not store.series(k).empty for k in wanted.values())
    headers = {}
    if cached and have_history and not backfill:
        if cached["etag"]:
            headers["If-None-Match"] = cached["etag"]
        if cached["last_modified"]:
            headers["If-Modified-Since"] = cached["last_modified"]
    with client(timeout=300) as c:
        r = request(c, "GET", URL, headers=headers)
    if r.status_code == 304:
        return FetchResult(not_modified=True, notes=[f"H8: not modified since {cached['last_modified']}"])
    if r.status_code != 200:
        raise SourceError(f"Board H8 XML: HTTP {r.status_code}")
    sha = hashlib.sha256(r.content).hexdigest()
    lm = r.headers.get("last-modified")
    obs = parse_zip(r.content, wanted)
    header = f"# source={URL} last_modified={lm} etag={r.headers.get('etag')} zip_sha256={sha}\n"
    extract = "\n".join(f"{o.series_key},{o.period},{o.value}" for o in obs)
    raw = archive_raw(SOURCE_VALUE, "H8-extract.csv", (header + extract).encode())
    store.cache_put(URL, r.headers.get("etag"), lm, sha)
    return FetchResult(
        observations=obs,
        raw_paths=[raw],
        source_published_at=parsedate_to_datetime(lm).replace(tzinfo=None) if lm else None,
        notes=[f"H8: {len(obs)} obs (Last-Modified {lm})"],
    )
