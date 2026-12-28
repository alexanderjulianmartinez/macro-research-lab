"""Federal Reserve Board Data Download Program (DDP): H.15, H.4.1, G.17, G.19, SLOOS, charge-off/delinquency.

Board website information is public domain unless otherwise indicated; cite the Board
(https://www.federalreserve.gov/disclaimer.htm, verified 2026-12-17).

DDP serves CSV "packages" identified by an opaque hash per release. We request the package and keep only the
columns whose unique series identifiers (e.g. RESPPA_N.WW) we registered, failing loudly if an identifier or its
expected unit/multiplier disappears. NOTE: the Board has announced that DDP preformatted packages retire on
2027-03-31 and DDP pages are removed 2027-07-01 (per Fed release pages, seen 2026-12-17); this adapter must be
migrated before then (see docs/data-sources.md).
"""

from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass
from datetime import date, datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import Source, for_source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

BASE = "https://www.federalreserve.gov/datadownload/"
MISSING = {"ND", "NC", "NA", "N/A", ""}


@dataclass(frozen=True)
class Package:
    rel: str
    hash: str
    # series identifier -> expected (unit, multiplier) as printed in the package header
    expect: dict[str, tuple[str, str]]


PACKAGES = [
    Package("H15", "c5025f4bbbed155a6f17c587772ed69e", {"RIFSPFF_N.D": ("Percent:_Per_Year", "1")}),
    Package(
        "H41",
        "f52e72511be65e16f71d4f5858951312",
        {
            "RESH4R_N.WW": ("Currency", "1000000"),
            "RESPPLLDT_N.WW": ("Currency", "1000000"),
            "RESPPLLRD_N.WW": ("Currency", "1000000"),
        },
    ),
    Package("H41", "95f48646a08920cfaebeeb8eae925dea", {"RESPPA_N.WW": ("Currency", "1000000")}),
    Package("G17", "403cc340ea3a19566b30770b9e4793ab", {"IP.B50001.S": ("Index:_2022_100", "1")}),
    Package("G19", "56a37b655eef16e2ede83467282a6e95", {"DTCTL.M": ("Currency", "1000000")}),
    Package("SLOOS", "e64f07187815f0e7ed89237d8cb91eeb", {"SUBLPDCILS_N.Q": ("Percentage", "1")}),
    Package(
        "CHGDEL", "e77af32404312ad2d45dd60dfa36477a", {"STFBQDC%STFBAILC_XEOP_MA.Q": ("Percentage", "1")}
    ),
]


def parse_period(p: str) -> date:
    p = p.strip()
    if "Q" in p:
        y, q = p.split("Q")
        return date(int(y), 3 * (int(q) - 1) + 1, 1)
    if len(p) == 7:  # YYYY-MM
        return date(int(p[:4]), int(p[5:7]), 1)
    return datetime.strptime(p, "%Y-%m-%d").date()


def parse_package(text: str, wanted: dict[str, str], expect: dict[str, tuple[str, str]]) -> list[Obs]:
    """Parse a DDP CSV (seriescolumn layout). `wanted` maps series identifier -> registry key."""
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 6 or rows[0][:1] != ["Series Description"]:
        raise SourceError(f"Unexpected DDP payload: {text[:120]!r}")
    meta = {r[0].strip().rstrip(":").strip(): r for r in rows[:5]}
    ids = rows[5]
    if ids[:1] != ["Time Period"]:
        raise SourceError(f"Unexpected DDP header row: {ids[:3]}")
    out = []
    for sid, key in wanted.items():
        if sid not in ids:
            raise SourceError(f"DDP package no longer contains {sid}")
        col = ids.index(sid)
        unit, mult = meta["Unit"][col].strip(), meta["Multiplier"][col].strip()
        if sid in expect and (unit, mult) != expect[sid]:
            raise SourceError(f"DDP {sid}: unit/multiplier changed to {unit}/{mult}, expected {expect[sid]}")
        for r in rows[6:]:
            if len(r) <= col:
                continue
            v = r[col].strip()
            if v.upper() in MISSING:
                continue  # no observation that period (holiday, not yet published)
            out.append(Obs(key, parse_period(r[0]), float(v)))
    return out


# DDP intermittently returns an empty 200 body; walk this ladder of equivalent requests (the store dedupes).
LADDER = [("", ""), ("", "01/01/1950"), ("260", ""), ("60", "")]


def _download(c, pkg: Package) -> str:
    for lastobs, start in LADDER:
        url = (
            f"{BASE}Output.aspx?rel={pkg.rel}&series={pkg.hash}&lastobs={lastobs}&from={start}&to="
            "&filetype=csv&label=include&layout=seriescolumn&type=package"
        )
        r = request(c, "GET", url)
        if r.status_code == 200 and r.text.strip():
            return r.text
        time.sleep(3)
    raise SourceError(f"DDP {pkg.rel}/{pkg.hash[:8]}: empty response after {len(LADDER)} attempts")


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    inds = for_source(Source.FED_DDP)
    by_sid = {i.source_series_id.split(":", 1)[1]: i for i in inds}
    res = FetchResult()
    with client(timeout=180) as c:
        for pkg in PACKAGES:
            wanted = {sid: by_sid[sid].key for sid in pkg.expect if sid in by_sid}
            try:
                request(
                    c, "GET", f"{BASE}Choose.aspx?rel={pkg.rel}"
                )  # establishes the session cookie DDP requires
                text = _download(c, pkg)
                obs = parse_package(text, wanted, pkg.expect)
            except SourceError as e:  # keep the other packages; unit/format changes still surface as errors
                res.errors.append(f"{pkg.rel}/{pkg.hash[:8]}: {e}")
                continue
            # Archive only our columns: the large H.4.1 package has ~600 series.
            extract = "\n".join(f"{o.series_key},{o.period},{o.value}" for o in obs)
            res.raw_paths.append(
                archive_raw("fed_ddp", f"{pkg.rel}-{pkg.hash[:8]}-extract.csv", extract.encode())
            )
            res.observations += obs
            res.notes.append(f"{pkg.rel}: {len(obs)} obs")
            time.sleep(1.0)  # be gentle with the Board's servers
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res
