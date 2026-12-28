"""Federal Reserve Board statistical-release XML files (successor to the Data Download Program).

The Board retires DDP preformatted packages on 2027-03-31 and removes DDP pages on 2027-07-01. Its DDP FAQ
(https://www.federalreserve.gov/data/ddp-retirement-frequently-asked-questions.htm, last update 2026-11-12,
read 2026-12-18) names the release-page XML files as the Board-hosted path that remains: "XML files for each
release will remain available on the landing page of the release ... To continue accessing release data on the
Board's site, use the XML file linked from the release landing page (for example,
https://www.federalreserve.gov/releases/h41/data/FRB_h41_xml.zip for the H.4.1)."

Terms: Board website information is public domain unless otherwise indicated; cite the Board
(https://www.federalreserve.gov/disclaimer.htm, read 2026-12-18). No robots.txt is published.

Each zip holds one SDMX-ML 1.0 "compact" data file with the release's full history, keyed by the same series
identifiers DDP used (e.g. RESPPA_N.WW), so registry `source_series_id` values ("H41:RESPPA_N.WW") carry over
unchanged. The files are overwritten in place on every release (no archived vintages are offered), so we
archive our extract of each download. Downloads use conditional GET (ETag / Last-Modified).

Period convention (identical to the DDP adapter): daily and weekly observations keep their date (H.4.1 weekly
dates are Wednesdays); monthly observations, which the XML dates at month end, are stored as the first day of
the month; quarterly observations (dated at quarter end) as the first day of the quarter.
"""

from __future__ import annotations

import hashlib
import io
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from typing import IO

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS, Indicator, Source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

BASE = "https://www.federalreserve.gov/releases/"
MAX_UNCOMPRESSED = 1_000_000_000  # refuse anything far beyond the ~130 MB H.4.1 file (zip-bomb guard)
MISSING_SENTINEL = "-9999"  # value the Board pairs with OBS_STATUS ND/NA/NC


@dataclass(frozen=True)
class Release:
    path: str  # under BASE
    # series identifier -> expected (UNIT, UNIT_MULT, FREQ) attributes of the <Series> element
    expect: dict[str, tuple[str, str, str]]


# FREQ codes used by the Board's SDMX files: 8 daily, 19 weekly (Wednesday), 129 monthly, 162 quarterly.
FREQ_DAILY, FREQ_WEEKLY, FREQ_MONTHLY, FREQ_QUARTERLY = "8", "19", "129", "162"

RELEASES: dict[str, Release] = {
    "H15": Release("h15/data/FRB_h15_xml.zip", {"RIFSPFF_N.D": ("Percent:_Per_Year", "1", FREQ_DAILY)}),
    "H41": Release(
        "h41/data/FRB_h41_xml.zip",
        {
            "RESPPA_N.WW": ("Currency", "1000000", FREQ_WEEKLY),
            "RESH4R_N.WW": ("Currency", "1000000", FREQ_WEEKLY),
            "RESPPLLDT_N.WW": ("Currency", "1000000", FREQ_WEEKLY),
            "RESPPLLRD_N.WW": ("Currency", "1000000", FREQ_WEEKLY),
        },
    ),
    "G17": Release("g17/data/FRB_g17_xml.zip", {"IP.B50001.S": ("Index:_2022_100", "1", FREQ_MONTHLY)}),
    "G19": Release(
        "g19/data/FRB_g19_xml.zip",
        {
            "DTCTL.M": ("Currency", "1000000", FREQ_MONTHLY),
            "DTCTLR.M": ("Currency", "1000000", FREQ_MONTHLY),  # revolving credit, SA level (v0.4)
            "DTCTLR_XDF_BA.M": ("Currency", "1000000", FREQ_MONTHLY),  # revolving flow, SA (v0.4)
        },
    ),
    "SLOOS": Release(
        "sloos/data/FRB_SLOOS_xml.zip",
        {
            "SUBLPDCILS_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDCISS_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDCLCS_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDCLAS_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDHMSE_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDRCSN_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDRCSC_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "SUBLPDCILD_N.Q": ("Percentage", "1", FREQ_QUARTERLY),
        },
    ),
    "CHGDEL": Release(
        "chgdel/data/FRB_CHGDEL_xml.zip",  # moved from chargeoff/ (301) in 2026
        {
            "STFBQDC%STFBAILC_XEOP_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQDCC%STFBAILCC_XEOP_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQDSS%STFBAILSS_XEOP_XDO_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQDSX%STFBAILSX_XEOP_XDO_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQDB%STFBAILB_XEOP_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQCCC%STFBAILCC_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQCSS%STFBAILSS_XDO_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQCSX%STFBAILSX_XDO_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
            "STFBQCB%STFBAILB_MA.Q": ("Percentage", "1", FREQ_QUARTERLY),
        },
    ),
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_time_period(value: str, freq: str) -> date:
    d = datetime.strptime(value.strip(), "%Y-%m-%d").date()
    if freq in (FREQ_DAILY, FREQ_WEEKLY):
        return d
    if freq == FREQ_MONTHLY:
        return date(d.year, d.month, 1)
    if freq == FREQ_QUARTERLY:
        if d.month not in (3, 6, 9, 12):
            raise SourceError(f"Quarterly TIME_PERIOD {value!r} is not a quarter-end date")
        return date(d.year, d.month - 2, 1)
    raise SourceError(f"Unsupported Board FREQ code {freq!r}")


def parse_release_xml(
    source: IO[bytes] | bytes, wanted: dict[str, str], expect: dict[str, tuple[str, str, str]]
) -> list[Obs]:
    """Stream-parse a Board SDMX compact data file. `wanted` maps series identifier -> registry key.

    Observations whose OBS_STATUS is not "A" (ND no data, NA not available, NC not calculated) are not
    observations, matching the DDP adapter. A series that appears in several datasets of the same file (G.17
    repeats the total index) must carry identical values everywhere, otherwise we refuse the file.
    """
    stream = io.BytesIO(source) if isinstance(source, bytes) else source
    found: dict[str, dict[date, float]] = {}
    current: str | None = None
    freq = ""
    seen_values: dict[date, float] = {}
    try:
        for event, el in ET.iterparse(stream, events=("start", "end")):
            tag = _local(el.tag)
            if event == "start":
                if tag == "Series":
                    sid = el.attrib.get("SERIES_NAME")
                    current = sid if sid in wanted else None
                    if current is not None:
                        unit, mult, freq = (
                            el.attrib.get("UNIT", ""),
                            el.attrib.get("UNIT_MULT", ""),
                            el.attrib.get("FREQ", ""),
                        )
                        if current in expect and (unit, mult, freq) != expect[current]:
                            raise SourceError(
                                f"Board {current}: UNIT/UNIT_MULT/FREQ changed to {unit}/{mult}/{freq}, "
                                f"expected {expect[current]}"
                            )
                        seen_values = {}
                continue
            if tag == "Obs" and current is not None:
                status, raw = el.attrib.get("OBS_STATUS", ""), el.attrib.get("OBS_VALUE", "").strip()
                if status != "A":
                    continue  # no observation that period (holiday, not yet published, discontinued)
                if raw == MISSING_SENTINEL or not raw:
                    raise SourceError(f"Board {current}: status A with missing value {raw!r}")
                seen_values[parse_time_period(el.attrib["TIME_PERIOD"], freq)] = float(raw)
            elif tag == "Series":
                if current is not None:
                    prior = found.get(current)
                    if prior is not None and prior != seen_values:
                        raise SourceError(f"Board {current}: duplicate series disagree within the file")
                    found[current] = seen_values
                current = None
                el.clear()
    except ET.ParseError as e:
        raise SourceError(f"Board XML could not be parsed: {e}") from e
    missing = set(wanted) - set(found)
    if missing:
        raise SourceError(f"Board XML no longer contains {sorted(missing)}")
    return [Obs(wanted[sid], p, v) for sid, vals in found.items() for p, v in sorted(vals.items())]


def open_data_member(zip_bytes: bytes) -> IO[bytes]:
    """Return the `*_data.xml` member of a release zip (names vary in case, e.g. sloos_data.xml)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise SourceError(f"Board release file is not a zip: {zip_bytes[:80]!r}") from e
    members = [i for i in zf.infolist() if i.filename.lower().endswith("_data.xml")]
    if len(members) != 1:
        raise SourceError(f"Expected one *_data.xml in Board zip, found {[m.filename for m in members]}")
    if members[0].file_size > MAX_UNCOMPRESSED:
        raise SourceError(f"Board zip member {members[0].filename} is {members[0].file_size} bytes")
    return zf.open(members[0])


def board_source() -> Source:
    """Registry source this adapter serves."""
    return Source.FED_BOARD


def indicators_by_release(inds: Iterable[Indicator]) -> dict[str, dict[str, str]]:
    """Group `REL:SERIES_ID` indicators by release -> {series id: key}; unknown releases are an error."""
    out: dict[str, dict[str, str]] = {}
    for i in inds:
        rel, _, sid = i.source_series_id.partition(":")
        if rel not in RELEASES:
            raise SourceError(f"{i.key}: no Board release file known for {rel!r}")
        out.setdefault(rel, {})[sid] = i.key
    return out


def fetch_release(c, store: Store, rel: str, wanted: dict[str, str], backfill: bool) -> tuple:
    """Fetch one release zip. Returns (observations, raw_path | None, last_modified datetime | None, note)."""
    spec = RELEASES[rel]
    url = BASE + spec.path
    cached = store.cache_get(url)
    have_history = all(not store.series(k).empty for k in wanted.values())
    headers = {}
    if cached and have_history and not backfill:
        if cached["etag"]:
            headers["If-None-Match"] = cached["etag"]
        if cached["last_modified"]:
            headers["If-Modified-Since"] = cached["last_modified"]
    r = request(c, "GET", url, headers=headers)
    if r.status_code == 304:
        return [], None, None, f"{rel}: not modified since {cached['last_modified'] if cached else '?'}"
    if r.status_code != 200:
        raise SourceError(f"Board {rel} XML: HTTP {r.status_code}")
    sha = hashlib.sha256(r.content).hexdigest()
    lm = r.headers.get("last-modified")
    with open_data_member(r.content) as f:
        obs = parse_release_xml(f, wanted, spec.expect)
    header = f"# source={url} last_modified={lm} etag={r.headers.get('etag')} zip_sha256={sha}\n"
    extract = "\n".join(f"{o.series_key},{o.period},{o.value}" for o in obs)
    raw = archive_raw("fed_board", f"{rel}-extract.csv", (header + extract).encode())
    store.cache_put(url, r.headers.get("etag"), lm, sha)
    published = parsedate_to_datetime(lm).replace(tzinfo=None) if lm else None
    return obs, raw, published, f"{rel}: {len(obs)} obs (Last-Modified {lm})"


def fetch(store: Store, backfill: bool = False, releases: list[str] | None = None) -> FetchResult:
    src = board_source()
    groups = indicators_by_release(i for i in INDICATORS if i.source == src)
    if releases is not None:
        groups = {k: v for k, v in groups.items() if k in releases}
    res = FetchResult()
    published: dict[str, datetime | None] = {}
    with client(timeout=300) as c:
        for rel, wanted in groups.items():
            try:
                obs, raw, lm, note = fetch_release(c, store, rel, wanted, backfill)
            except SourceError as e:  # keep the other releases; format/unit changes still surface as errors
                res.errors.append(f"{rel}: {e}")
                continue
            res.notes.append(note)
            if raw:
                res.raw_paths.append(raw)
            if obs:
                res.observations += obs
                published[rel] = lm
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    res.not_modified = not res.observations and not res.errors
    # One run writes one source_published_at. Only a single changed release file has an unambiguous time;
    # with several, the per-release Last-Modified stays in the notes and archived extracts (unknown != max).
    res.source_published_at = next(iter(published.values())) if len(published) == 1 else None
    return res
