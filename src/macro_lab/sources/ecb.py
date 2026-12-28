"""European Central Bank Data Portal (SDMX 2.1 REST API): euro area HICP, key ECB rates, yields, EUR/USD.

Terms (ECB website disclaimer and copyright, https://www.ecb.europa.eu/services/disclaimer/html/index.en.html,
verified 2026-12-18; the page shows no "last updated" date): "users of this website may make free use of the
information obtained directly from it" provided that, when distributed or reproduced, it "must appear accurately
and the ECB must be cited as the source", and that modifications (e.g. our derived growth rates) are "stated
explicitly". No key, registration or personal details are needed; no published rate limit was found.
Attribution: "Source: ECB Data Portal (European Central Bank)." HICP is compiled by Eurostat (CC BY 4.0, source
acknowledgement required); the ECB republishes it, and its seasonally adjusted HICP is computed by the ECB.

Endpoint: https://data-api.ecb.europa.eu/service/data/{flow}/{series key}?format=csvdata. Each CSV row carries the
series attributes (UNIT, UNIT_MULT, UNIT_INDEX_BASE); they are validated on every fetch so that a rebasing or unit
change fails loudly instead of being recorded as a revision of the whole history. OBS_STATUS other than "A"
(normal) is kept as the footnote. Blank rows before a series starts and blank holiday/weekend rows (status "H")
are not observations; other blanks inside a series are stored as NULL with the status as footnote.

NOTE: on 2026-02-04 the ECB discontinued its old ICP dataset (last observation Dec 2025) and replaced it with the
HICP dataset used here (index reference 2025 = 100), following Eurostat's methodological changes to the HICP.

`fetch` writes only the keys below that the registry assigns to the "ecb" source, so it is inert until the
registry is changed.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

API = "https://data-api.ecb.europa.eu/service/data/"
SOURCE_VALUE = "ecb"  # registry Source enum value this adapter serves
DAILY_LOOKBACK_DAYS = 400  # incremental window for business-daily series (catches late corrections)

# ECB code list CL_OBS_STATUS (data-api.ecb.europa.eu/service/codelist/ECB/CL_OBS_STATUS, read 2026-12-18).
_CODES = {
    "B": "Time series break",
    "D": "Definition differs",
    "E": "Estimated value",
    "F": "Forecast value",
    "G": "Experimental value",
    "H": "Missing value; holiday or weekend",
    "I": "Imputed value (CCSA definition)",
    "J": "Derogation",
    "K": "Data included in another category",
    "L": "Missing value; data exist but were not collected",
    "M": "Missing value; data cannot exist",
    "N": "Not significant",
    "P": "Provisional value",
    "Q": "Missing value; suppressed",
    "R": "Revised value",
    "S": "Strike and any special events",
    "U": "Low reliability",
    "V": "Unvalidated value",
}
STATUS_TEXT: dict[str, str | None] = {"A": None} | {k: f"OBS_STATUS={k} ({v})" for k, v in _CODES.items()}


@dataclass(frozen=True)
class Series:
    key: str  # our registry key
    flow: str  # SDMX dataflow, e.g. HICP
    sdmx_key: str  # series key within the flow
    unit: str  # expected UNIT attribute
    base: str = ""  # expected UNIT_INDEX_BASE for indices ("" = not checked)
    daily: bool = False  # business-daily series are fetched incrementally

    @property
    def full_key(self) -> str:
        return f"{self.flow}.{self.sdmx_key}"


SERIES = [
    Series("EA_HICP_YOY", "HICP", "M.U2.N.000000.4D0.ANR", "PCCH"),
    Series("EA_HICP_SA", "HICP", "M.U2.Y.000000.4F0.INX", "IX", base="2025 = 100"),
    Series("EA_HICP_CORE_SA", "HICP", "M.U2.Y.XEF000.4F0.INX", "IX", base="2025 = 100"),
    Series("ECB_DFR", "FM", "B.U2.EUR.4F.KR.DFR.LEV", "PCPA"),
    Series("EA_AAA_2Y", "YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y", "PCPA", daily=True),
    Series("EA_AAA_10Y", "YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y", "PCPA", daily=True),
    Series("EA_GOV_10Y", "YC", "B.U2.EUR.4F.G_N_C.SV_C_YM.SR_10Y", "PCPA", daily=True),
    Series("EURUSD", "EXR", "D.USD.EUR.SP00.A", "USD", daily=True),
]
BY_KEY = {s.key: s for s in SERIES}


def parse_period(p: str) -> date:
    """SDMX TIME_PERIOD: YYYY-MM-DD (daily/business), YYYY-MM (monthly), YYYY-Qn (quarterly)."""
    p = p.strip()
    if len(p) == 10:
        return datetime.strptime(p, "%Y-%m-%d").date()
    if len(p) == 7 and p[4] == "-" and p[5] != "Q":
        return date(int(p[:4]), int(p[5:7]), 1)
    if len(p) == 7 and p[5] == "Q":
        return date(int(p[:4]), 3 * int(p[6]) - 2, 1)
    raise SourceError(f"ECB: unrecognised TIME_PERIOD {p!r}")


def parse_csv(text: str, spec: Series) -> list[Obs]:
    """Parse one series' `format=csvdata` payload, validating key and unit attributes on every row."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise SourceError(f"ECB {spec.full_key}: empty payload")
    missing = {"KEY", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "UNIT", "UNIT_MULT"} - set(rows[0])
    if missing:
        raise SourceError(f"ECB {spec.full_key}: missing columns {sorted(missing)}")
    out: list[Obs] = []
    for r in rows:
        if r["KEY"] != spec.full_key:
            raise SourceError(f"ECB: expected series {spec.full_key}, got {r['KEY']}")
        if r["UNIT"] != spec.unit or r["UNIT_MULT"] not in ("0", ""):
            raise SourceError(
                f"ECB {spec.full_key}: unit changed to {r['UNIT']!r} x10^{r['UNIT_MULT']} (expected {spec.unit!r})"
            )
        if spec.base and r.get("UNIT_INDEX_BASE", "") != spec.base:
            raise SourceError(
                f"ECB {spec.full_key}: index base changed to {r.get('UNIT_INDEX_BASE')!r} (expected {spec.base!r})"
            )
        status = r["OBS_STATUS"].strip()
        if status not in STATUS_TEXT:
            raise SourceError(f"ECB {spec.full_key}: unknown OBS_STATUS {status!r}")
        raw = r["OBS_VALUE"].strip()
        if not raw:
            if not out or status == "H":
                continue  # placeholder periods before the series starts; holidays/weekends are not observations
            out.append(Obs(spec.key, parse_period(r["TIME_PERIOD"]), None, STATUS_TEXT[status] or "no value"))
            continue
        out.append(Obs(spec.key, parse_period(r["TIME_PERIOD"]), float(raw), STATUS_TEXT[status]))
    if not any(o.value is not None for o in out):
        raise SourceError(f"ECB {spec.full_key}: no observations with values")
    return out


def series_url(spec: Series, start: date | None = None) -> str:
    url = f"{API}{spec.flow}/{spec.sdmx_key}?format=csvdata"
    return f"{url}&startPeriod={start.isoformat()}" if start else url


def _start(store: Store | None, spec: Series, backfill: bool) -> date | None:
    """Full history for monthly/event series (small) and on first fetch; a lookback window for daily ones."""
    if backfill or not spec.daily or store is None or store.series(spec.key).empty:
        return None
    return date.today() - timedelta(days=DAILY_LOOKBACK_DAYS)


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    with client() as c:
        for k in keys:
            spec = BY_KEY[k]
            try:
                r = request(c, "GET", series_url(spec, _start(store, spec, backfill)))
                if r.status_code != 200:
                    raise SourceError(f"ECB {spec.full_key}: HTTP {r.status_code}")
                res.raw_paths.append(archive_raw("ecb", f"{spec.key.lower()}.csv", r.content))
                obs = parse_csv(r.text, spec)
            except SourceError as e:
                res.errors.append(str(e))
                continue
            res.observations += obs
            note = f"{k} {len(obs)} obs"
            future = [o.period for o in obs if o.period > date.today()]
            if future:  # e.g. a decided ECB rate change whose effective date is still ahead
                note += f" (incl. future-dated {', '.join(map(str, future))})"
            res.notes.append(note)
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["ecb: no ECB indicators registered"])
    return fetch_series(keys, store, backfill)
