"""BIS Data Portal (SDMX REST API v2, CSV): central bank policy rates, US dollar exchange rates, long CPI series.

Terms (BIS Data Portal "Terms of permitted use of BIS statistics", https://data.bis.org/help/legal, verified
2026-12-19; no date shown): "The use of the statistics is unrestricted, provided that: if the statistics are
reproduced, the BIS must be cited in your publication or product as the source of the statistics; [...] your use
of the statistics must not be potentially misleading, for example by implying endorsement or affiliation with the
BIS [...]; if the statistics will be used in a commercial publication or product, their inclusion [...] will not
result in any additional charge to subscribers or other users". The API terms on the same page add: APIs are
provided "as-is"; users "agree, for each API, to use the most up-to-date version available" (hence v2, not v1);
"The BIS reserves the right to limit or suspend any User's IP address access to the APIs at any time". The general
website terms (https://www.bis.org/about/terms-conditions) defer to these for Data Portal statistics. No key,
registration or personal details; no numeric rate limit is published (API spec v2.1.0 at
https://stats.bis.org/api-doc/v2/ checked 2026-12-19). Attribution: "Source: BIS Data Portal (Bank for
International Settlements)."

Endpoint: https://stats.bis.org/api/v2/data/dataflow/BIS/{flow}/1.0/{key}?format=csv, with an optional
`c[TIME_PERIOD]=ge:YYYY-MM-DD` filter. One request per dataflow covers all requested economies. Responses are
gzip-compressed in transit (httpx default); full daily policy-rate history is ~95 MB uncompressed with
attributes (~1-2 MB on the wire), so daily flows are fetched incrementally (400-day window) once stored.

Units and definitions are validated on every row: policy rates must be UNIT_MEASURE 368 ("Per cent per year"),
UNIT_MULT 0, and the BIS COMPILATION note must still describe the expected instrument (e.g. China = 1-year Loan
Prime Rate); FX must be "Exchange rates against USD" in units of national currency per US dollar (as published;
never inverted); long CPI must be UNIT_MEASURE 771 ("Year-on-year changes, in per cent").

Policy rates are published by the BIS as calendar-daily step series ("end of period"). We store only the dates on
which the rate changes (the first observation and each change), like the ECB DFR and FOMC series: values are
exactly as published, nothing is interpolated, and POLICY_RATE transforms rebuild the step function. In an
incremental run the first value in the window is kept only if it differs from the stored value before the window.
Rows with a NaN value (status M "data cannot exist", weekends/holidays) are not observations.

`fetch` writes only the keys below that the registry assigns to the "bis" source, so it is inert until the
registry is changed.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pandas as pd

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

API = "https://stats.bis.org/api/v2/data/dataflow/BIS/"
SOURCE_VALUE = "bis"  # registry Source enum value this adapter serves
DAILY_LOOKBACK_DAYS = 400
TIMEOUT = 300.0  # full daily policy history takes ~60-70 s server-side

# BIS code list CL_OBS_STATUS (stats.bis.org/api/v2/structure/codelist/BIS/CL_OBS_STATUS, read 2026-12-19).
_CODES = {
    "B": "Break",
    "D": "Definition differs",
    "E": "Estimated value",
    "F": "Forecast value",
    "H": "Missing value; holiday or weekend",
    "I": "Imputed value (CCSA definition)",
    "J": "Derogation",
    "K": "Data included in another category",
    "L": "Missing value; data exist but were not collected",
    "M": "Missing value; data cannot exist",
    "N": "Non significant",
    "P": "Provisional value",
    "Q": "Missing value; suppressed",
    "S": "Strike",
    "U": "Low reliability",
}
STATUS_TEXT: dict[str, str | None] = {"A": None} | {k: f"OBS_STATUS={k} ({v})" for k, v in _CODES.items()}


@dataclass(frozen=True)
class Series:
    key: str  # our registry key
    flow: str  # WS_CBPOL | WS_XRU | WS_LONG_CPI
    area: str  # BIS REF_AREA (ISO 3166 alpha-2; XM = euro area)
    check: str  # policy: phrase the COMPILATION note must contain; fx: CURRENCY; cpi: UNIT_MEASURE

    @property
    def daily(self) -> bool:
        return self.flow in ("WS_CBPOL", "WS_XRU")

    @property
    def sid(self) -> str:
        return f"{self.flow}/{_series_key(self)}"


def _series_key(s: Series) -> str:
    if s.flow == "WS_CBPOL":
        return f"D.{s.area}"
    if s.flow == "WS_XRU":
        return f"D.{s.area}.{s.check}.A"
    return f"M.{s.area}.{s.check}"


SERIES = [
    Series("BIS_POLICY_GB", "WS_CBPOL", "GB", "official bank rate"),
    Series("BIS_POLICY_CN", "WS_CBPOL", "CN", "Loan Prime Rate"),
    # Cross-checks / gap fills: BoJ publishes no guideline series (BIS carries it); BoC Valet and ECB FM are primary.
    Series("BIS_POLICY_JP", "WS_CBPOL", "JP", "uncollateralized overnight call rate"),
    Series("BIS_POLICY_CA", "WS_CBPOL", "CA", "overnight rate"),
    Series("BIS_POLICY_XM", "WS_CBPOL", "XM", "deposit facility rate"),
    # Units of national currency per US dollar (USD base), as published.
    Series("BIS_USDGBP", "WS_XRU", "GB", "GBP"),
    Series("BIS_USDCNY", "WS_XRU", "CN", "CNY"),
    Series("BIS_USDJPY", "WS_XRU", "JP", "JPY"),
    Series("BIS_USDCAD", "WS_XRU", "CA", "CAD"),
    # Consumer prices, year-on-year % (national CPI as communicated to the BIS).
    Series("BIS_CPI_GB_YOY", "WS_LONG_CPI", "GB", "771"),
    Series("BIS_CPI_CN_YOY", "WS_LONG_CPI", "CN", "771"),
]
BY_KEY = {s.key: s for s in SERIES}
FLOWS = ("WS_CBPOL", "WS_XRU", "WS_LONG_CPI")


def parse_period(p: str) -> date:
    p = p.strip()
    if len(p) == 10:
        return datetime.strptime(p, "%Y-%m-%d").date()
    if len(p) == 7 and p[4] == "-":
        return date(int(p[:4]), int(p[5:7]), 1)
    raise SourceError(f"BIS: unrecognised TIME_PERIOD {p!r}")


def flow_url(flow: str, specs: list[Series], start: date | None = None) -> str:
    areas = "+".join(dict.fromkeys(s.area for s in specs))
    if flow == "WS_CBPOL":
        key = f"D.{areas}"
    elif flow == "WS_XRU":
        key = f"D.{areas}.{'+'.join(dict.fromkeys(s.check for s in specs))}.A"
    else:
        key = f"M.{areas}.{'+'.join(dict.fromkeys(s.check for s in specs))}"
    url = f"{API}{flow}/1.0/{key}?format=csv"
    return f"{url}&c%5BTIME_PERIOD%5D=ge:{start.isoformat()}" if start else url


def _validate(r: dict[str, str], spec: Series) -> None:
    if r.get("UNIT_MULT", "0") not in ("0", ""):
        raise SourceError(f"BIS {spec.sid}: UNIT_MULT changed to {r['UNIT_MULT']!r}")
    if spec.flow == "WS_CBPOL":
        if r["UNIT_MEASURE"] != "368":
            raise SourceError(
                f"BIS {spec.sid}: unit changed to {r['UNIT_MEASURE']!r} (expected 368, % per year)"
            )
        if spec.check.lower() not in r.get("COMPILATION", "").split(";")[0].lower():
            raise SourceError(
                f"BIS {spec.sid}: definition changed; COMPILATION no longer starts with {spec.check!r}: "
                f"{r.get('COMPILATION', '')[:160]!r}"
            )
    elif spec.flow == "WS_XRU":
        if r["COLLECTION"] != "A" or "against USD" not in r.get("TITLE", ""):
            raise SourceError(f"BIS {spec.sid}: series is no longer a USD rate ({r.get('TITLE', '')!r})")
    elif r["UNIT_MEASURE"] != spec.check:
        raise SourceError(f"BIS {spec.sid}: unit changed to {r['UNIT_MEASURE']!r} (expected {spec.check})")


def parse_csv(text: str, flow: str, specs: list[Series]) -> dict[str, list[Obs]]:
    """Parse one dataflow payload into observations per requested series (rows for other series are rejected)."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise SourceError(f"BIS {flow}: empty payload")
    need = {"FREQ", "REF_AREA", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "UNIT_MULT"}
    need |= {"UNIT_MEASURE", "COMPILATION"} if flow == "WS_CBPOL" else set()
    need |= {"CURRENCY", "COLLECTION", "TITLE"} if flow == "WS_XRU" else set()
    need |= {"UNIT_MEASURE"} if flow == "WS_LONG_CPI" else set()
    missing = need - set(rows[0])
    if missing:
        raise SourceError(f"BIS {flow}: missing columns {sorted(missing)}")
    # (REF_AREA, CURRENCY | UNIT_MEASURE | "") -> spec
    by_id = {(s.area, s.check if flow != "WS_CBPOL" else ""): s for s in specs}
    out: dict[str, list[Obs]] = {s.key: [] for s in specs}
    for r in rows:
        ident = r["CURRENCY"] if flow == "WS_XRU" else r["UNIT_MEASURE"] if flow == "WS_LONG_CPI" else ""
        spec = by_id.get((r["REF_AREA"], ident))
        if spec is None:
            raise SourceError(f"BIS {flow}: unexpected series {r['REF_AREA']}/{ident}")
        _validate(r, spec)
        status = r["OBS_STATUS"].strip()
        if status not in STATUS_TEXT:
            raise SourceError(f"BIS {spec.sid}: unknown OBS_STATUS {status!r}")
        raw = r["OBS_VALUE"].strip()
        series = out[spec.key]
        if raw in ("", "NaN"):
            if spec.daily or not series:
                continue  # weekends/holidays/no-data days and leading placeholders are not observations
            series.append(
                Obs(spec.key, parse_period(r["TIME_PERIOD"]), None, STATUS_TEXT[status] or "no value")
            )
            continue
        series.append(Obs(spec.key, parse_period(r["TIME_PERIOD"]), float(raw), STATUS_TEXT[status]))
    for obs in out.values():
        obs.sort(key=lambda o: o.period)
        while obs and obs[0].value is None:
            obs.pop(0)
    return out


def change_points(obs: list[Obs], prior: float | None = None) -> list[Obs]:
    """Keep the first observation and each change of a step series (`prior` = stored value before the window)."""
    out: list[Obs] = []
    last = prior
    for o in obs:
        if o.value is None:
            continue
        if last is None or o.value != last:
            out.append(o)
            last = o.value
    return out


def _window_start(store: Store | None, specs: list[Series], backfill: bool) -> date | None:
    if backfill or store is None or not specs[0].daily:
        return None
    if any(store.series(s.key).empty for s in specs):
        return None
    return date.today() - timedelta(days=DAILY_LOOKBACK_DAYS)


def _prior(store: Store | None, key: str, start: date | None) -> float | None:
    if store is None or start is None:
        return None
    df = store.series(key)
    df = df[(pd.to_datetime(df["period"]).dt.date < start) & df["value"].notna()]
    return None if df.empty else float(df.sort_values("period")["value"].iloc[-1])


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    with client(timeout=TIMEOUT) as c:
        for flow in FLOWS:
            specs = [BY_KEY[k] for k in keys if BY_KEY[k].flow == flow]
            if not specs:
                continue
            start = _window_start(store, specs, backfill)
            try:
                r = request(c, "GET", flow_url(flow, specs, start))
                if r.status_code != 200:
                    raise SourceError(f"BIS {flow}: HTTP {r.status_code} {r.text[:200]!r}")
                res.raw_paths.append(archive_raw("bis", f"{flow.lower()}.csv", r.content))
                parsed = parse_csv(r.text, flow, specs)
            except SourceError as e:
                res.errors.append(str(e))
                continue
            for spec in specs:
                obs = parsed[spec.key]
                if not obs:
                    res.errors.append(f"BIS {spec.sid}: no observations returned")
                    continue
                if flow == "WS_CBPOL":
                    obs = change_points(obs, _prior(store, spec.key, start))
                res.observations += obs
                window = f" since {start}" if start else " (full history)"
                res.notes.append(f"{spec.key} {len(obs)} obs{window}")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["bis: no BIS indicators registered"])
    return fetch_series(keys, store, backfill)
