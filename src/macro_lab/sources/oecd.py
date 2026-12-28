"""OECD Data Explorer SDMX REST API (sdmx.oecd.org): United Kingdom and China GDP, CPI, unemployment, rates, IP.

Terms (OECD Terms and Conditions, https://www.oecd.org/en/about/terms-conditions.html; oecd.org returns HTTP 403
(Cloudflare) to both our client and the web-fetch tool, so the text was checked on 2026-12-19 via search-engine
excerpts of that official page and the OECD Open Access policy page, not a direct fetch): for data, "You can
extract from, download, copy, adapt, print, distribute, share and embed Data for any purpose, even for commercial
use. You must give appropriate credit to the OECD by using the citation associated with the relevant Data, or, if
no specific citation is available, [...] OECD (year), (dataset name), (data source) DOI or URL (accessed on
(date))." Third-party data may carry additional restrictions that the user must check. Under the OECD Open Access
policy, content published from 1 July 2024 is generally CC BY 4.0. No key, registration or personal details.

Rate limits (OECD "API best practices and recommendations" explainer, also only readable via search excerpts):
the current page says API access is limited to 60 data downloads per hour (blocked temporarily beyond that); an
older copy says 20 queries per minute and 20 downloads per hour. We stay under the stricter figure: 5 requests per
full run (one per dataflow, all series of a dataflow batched), a pause between requests, and no automatic retry on
HTTP 429 (retrying a rate-limit block only extends it).

Endpoint: https://sdmx.oecd.org/public/rest/data/{agency},{dsd}@{flow},{version}/{key}?format=csvfile. Every row's
dimension columns are checked against the requested series; UNIT_MULT, BASE_PER and REF_YEAR_PRICE (where given)
are validated so a rebasing fails loudly instead of revising the whole history. OBS_STATUS other than A is kept as
the footnote.

`fetch` writes only the keys below that the registry assigns to the "oecd" source, so it is inert until the
registry is changed.
"""

from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass, field
from datetime import date

from macro_lab.http import SourceError, client
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

API = "https://sdmx.oecd.org/public/rest/data/"
SOURCE_VALUE = "oecd"  # registry Source enum value this adapter serves
PAUSE_SECONDS = 4.0  # between requests (politeness; far below either published limit)

# SDMX cross-domain code list CL_OBS_STATUS (as used by OECD .Stat Suite).
_CODES = {
    "B": "Time series break",
    "D": "Definition differs",
    "E": "Estimated value",
    "F": "Forecast value",
    "G": "Experimental value",
    "I": "Imputed value",
    "K": "Data included in another category",
    "L": "Missing value; data exist but were not collected",
    "M": "Missing value; data cannot exist",
    "N": "Not significant",
    "O": "Missing value",
    "P": "Provisional value",
    "Q": "Missing value; suppressed",
    "S": "Strike and other special events",
    "U": "Low reliability",
    "V": "Unvalidated value",
}
STATUS_TEXT: dict[str, str | None] = {"A": None, "": None} | {
    k: f"OBS_STATUS={k} ({v})" for k, v in _CODES.items()
}


@dataclass(frozen=True)
class Flow:
    ref: str  # agency,dsd@flow,version
    dims: tuple[str, ...]  # dimension ids in DSD order (excluding TIME_PERIOD)


QNA = Flow(
    "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1",
    (
        "FREQ",
        "ADJUSTMENT",
        "REF_AREA",
        "SECTOR",
        "COUNTERPART_SECTOR",
        "TRANSACTION",
        "INSTR_ASSET",
        "ACTIVITY",
        "EXPENDITURE",
        "UNIT_MEASURE",
        "PRICE_BASE",
        "TRANSFORMATION",
        "TABLE_IDENTIFIER",
    ),
)
PRICES = Flow(
    "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0",
    (
        "REF_AREA",
        "FREQ",
        "METHODOLOGY",
        "MEASURE",
        "UNIT_MEASURE",
        "EXPENDITURE",
        "ADJUSTMENT",
        "TRANSFORMATION",
    ),
)
LFS = Flow(
    "OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0",
    ("REF_AREA", "MEASURE", "UNIT_MEASURE", "TRANSFORMATION", "ADJUSTMENT", "SEX", "AGE", "ACTIVITY", "FREQ"),
)
_STES_DIMS = (
    "REF_AREA",
    "FREQ",
    "MEASURE",
    "UNIT_MEASURE",
    "ACTIVITY",
    "ADJUSTMENT",
    "TRANSFORMATION",
    "TIME_HORIZ",
    "METHODOLOGY",
)
FINMARK = Flow("OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0", _STES_DIMS)
INDSERV = Flow("OECD.SDD.STES,DSD_STES@DF_INDSERV,4.3", _STES_DIMS)
FLOWS = (QNA, PRICES, LFS, FINMARK, INDSERV)


@dataclass(frozen=True)
class Series:
    key: str  # our registry key
    flow: Flow
    sdmx_key: str  # dot-separated dimension values in DSD order
    attrs: dict[str, str] = field(
        default_factory=dict
    )  # expected attribute values (UNIT_MULT, BASE_PER, ...)

    @property
    def sid(self) -> str:
        return f"{self.flow.ref}/{self.sdmx_key}"


SERIES = [
    # United Kingdom
    Series(
        "OECD_GB_GDP_REAL",
        QNA,
        "Q.Y.GBR.S1.S1.B1GQ._Z._Z._Z.XDC.L.N.T0102",
        {"UNIT_MULT": "6", "REF_YEAR_PRICE": "2024"},
    ),
    Series("OECD_GB_CPI_YOY", PRICES, "GBR.M.N.CPI.PA._T.N.GY", {"UNIT_MULT": "0"}),
    Series("OECD_GB_CPI_CORE_YOY", PRICES, "GBR.M.N.CPI.PA._TXCP01_NRG.N.GY", {"UNIT_MULT": "0"}),
    Series("OECD_GB_UNRATE", LFS, "GBR.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M", {"UNIT_MULT": "0"}),
    Series("OECD_GB_IRLT", FINMARK, "GBR.M.IRLT.PA._Z._Z._Z._Z.N", {"UNIT_MULT": "0"}),
    Series("OECD_GB_IP", INDSERV, "GBR.M.PRVM.IX.BTE.Y._Z._Z.N", {"UNIT_MULT": "0", "BASE_PER": "2015"}),
    # China (growth rates only where NBS publishes no level; see docs/international.md)
    Series("OECD_CN_GDP_YOY", QNA, "Q.Y.CHN.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102", {"UNIT_MULT": "0"}),
    Series("OECD_CN_GDP_QOQ", QNA, "Q.Y.CHN.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102", {"UNIT_MULT": "0"}),
    Series("OECD_CN_CPI_YOY", PRICES, "CHN.M.N.CPI.PA._T.N.GY", {"UNIT_MULT": "0"}),
    Series("OECD_CN_IRLT", FINMARK, "CHN.M.IRLT.PA._Z._Z._Z._Z.N", {"UNIT_MULT": "0"}),
]
BY_KEY = {s.key: s for s in SERIES}


def flow_key(flow: Flow, specs: list[Series]) -> str:
    """Combine series keys of one dataflow into one SDMX key (`+` per dimension, e.g. GBR+CHN)."""
    parts = [s.sdmx_key.split(".") for s in specs]
    if any(len(p) != len(flow.dims) for p in parts):
        raise SourceError(f"OECD {flow.ref}: series key length does not match {len(flow.dims)} dimensions")
    return ".".join("+".join(dict.fromkeys(col)) for col in zip(*parts, strict=True))


def flow_url(flow: Flow, specs: list[Series]) -> str:
    return f"{API}{flow.ref}/{flow_key(flow, specs)}?format=csvfile"


def parse_period(p: str) -> date:
    p = p.strip()
    if len(p) == 7 and p[5] == "Q":
        return date(int(p[:4]), 3 * int(p[6]) - 2, 1)
    if len(p) == 7 and p[4] == "-":
        return date(int(p[:4]), int(p[5:7]), 1)
    raise SourceError(f"OECD: unrecognised TIME_PERIOD {p!r}")


def parse_csv(text: str, flow: Flow, specs: list[Series]) -> dict[str, list[Obs]]:
    """Parse one dataflow payload; rows for series we did not ask for (cross-product of `+` keys) are ignored."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise SourceError(f"OECD {flow.ref}: empty payload")
    missing = (set(flow.dims) | {"TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"}) - set(rows[0])
    if missing:
        raise SourceError(f"OECD {flow.ref}: missing columns {sorted(missing)}")
    by_key = {s.sdmx_key: s for s in specs}
    out: dict[str, list[Obs]] = {s.key: [] for s in specs}
    for r in rows:
        spec = by_key.get(".".join(r[d] for d in flow.dims))
        if spec is None:
            continue
        for attr, want in spec.attrs.items():
            got = r.get(attr, "") or ("0" if attr == "UNIT_MULT" else "")  # blank multiplier means 10^0
            if got != want:
                raise SourceError(f"OECD {spec.sid}: {attr} changed to {r.get(attr)!r} (expected {want!r})")
        status = r["OBS_STATUS"].strip()
        if status not in STATUS_TEXT:
            raise SourceError(f"OECD {spec.sid}: unknown OBS_STATUS {status!r}")
        raw = r["OBS_VALUE"].strip()
        period = parse_period(r["TIME_PERIOD"])
        value = None if raw in ("", "NaN") else float(raw)
        out[spec.key].append(
            Obs(spec.key, period, value, STATUS_TEXT[status] or (None if value is not None else "no value"))
        )
    for obs in out.values():
        obs.sort(key=lambda o: o.period)
        while obs and obs[0].value is None:
            obs.pop(0)
    return out


def fetch_series(keys: list[str], pause: float = PAUSE_SECONDS) -> FetchResult:
    """Full history per dataflow (all payloads are small: monthly/quarterly series since the 1950s-1990s)."""
    res = FetchResult()
    first = True
    with client() as c:
        for flow in FLOWS:
            specs = [BY_KEY[k] for k in keys if BY_KEY[k].flow == flow]
            if not specs:
                continue
            if not first:
                time.sleep(pause)
            first = False
            name = flow.ref.split(",")[1].split("@")[1].lower()
            try:
                try:
                    r = c.get(flow_url(flow, specs))
                except Exception as e:  # transport errors: report, don't retry (rate limit is per download)
                    raise SourceError(f"OECD {flow.ref}: {e}") from e
                if r.status_code == 429:
                    raise SourceError(
                        f"OECD {flow.ref}: HTTP 429 rate limited (Retry-After {r.headers.get('retry-after')})"
                    )
                if r.status_code != 200:
                    raise SourceError(f"OECD {flow.ref}: HTTP {r.status_code} {r.text[:200]!r}")
                res.raw_paths.append(archive_raw("oecd", f"{name}.csv", r.content))
                parsed = parse_csv(r.text, flow, specs)
            except SourceError as e:
                res.errors.append(str(e))
                continue
            for spec in specs:
                obs = parsed[spec.key]
                if not obs:
                    res.errors.append(f"OECD {spec.sid}: no observations returned")
                    continue
                res.observations += obs
                res.notes.append(f"{spec.key} {len(obs)} obs")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store | None = None, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["oecd: no OECD indicators registered"])
    return fetch_series(keys)
