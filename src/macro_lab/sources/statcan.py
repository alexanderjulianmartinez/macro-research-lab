"""Statistics Canada Web Data Service (WDS): real GDP, CPI, unemployment rate, industrial production.

Terms (Statistics Canada Open Licence, https://www.statcan.gc.ca/en/reference/licence, "Date modified 2025-07-10",
verified 2026-12-18): a "worldwide, royalty-free, non-exclusive licence" to use, copy, publish, distribute and
sell the information. Required notice: "Source: Statistics Canada, name of product, reference date. Reproduced and
distributed on an "as is" basis with the permission of Statistics Canada." Derived values (our growth rates) are
"Adapted from Statistics Canada, name of product, reference date. This does not constitute an endorsement by
Statistics Canada of this product." No key, registration or personal details are needed.

Limits (WDS user guide, https://www.statcan.gc.ca/en/developers/wds/user-guide): 50 requests/s overall and 25
requests/s per IP. Data are released at 08:30 ET; tables can answer HTTP 409 while locked between midnight and
08:30. This adapter makes two POSTs per run (series metadata + data for all vectors).

Every data point carries `releaseTime` (ET), a real publication timestamp. One run can only record one
`source_published_at`, so it is set only when every fetched series' latest release time is the same (e.g. a run
that only picked up one release); otherwise it stays unknown and the release times are listed in the run notes.

Validation on every fetch: product id, coordinate, frequency, scalar factor, unit of measure and the terminated
flag of each vector, so a rebasing, unit change or discontinued vector fails loudly instead of becoming revisions.

`fetch` writes only the keys below that the registry assigns to the "statcan" source (inert until registered).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

WDS = "https://www150.statcan.gc.ca/t1/wds/rest/"
SOURCE_VALUE = "statcan"  # registry Source enum value this adapter serves
ET = ZoneInfo("America/Toronto")
FULL_N = (
    2000  # latestN for a full-history request (longest series here: unemployment rate, 1976 -> ~610 months)
)
INCREMENTAL_N = 60  # 5 years of monthly / 15 years of quarterly points: covers routine and annual revisions

# WDS code sets (getCodeSets, read 2026-12-19).
FREQ = {6: "Monthly", 9: "Quarterly"}
SCALAR = {0: "units", 6: "millions"}
UOM = {17: "2002=100", 81: "Dollars", 239: "Percent"}
SYMBOL = {0: None, 1: "preliminary (p)", 3: "revised (r)"}
STATUS = {
    0: None,
    1: "not available for a specific reference period (..)",
    2: "value rounded to 0 (0s)",
    3: "data quality: excellent (A)",
    4: "data quality: very good (B)",
    5: "data quality: good (C)",
    6: "data quality: acceptable (D)",
    7: "use with caution (E)",
    8: "too unreliable to be published (F)",
    9: "not applicable (...)",
    10: "less than the limit of detection (<LOD)",
}


@dataclass(frozen=True)
class Series:
    key: str  # our registry key
    vector: int  # WDS vector id (without the leading "v")
    product: int  # table (product) id
    coordinate: str
    freq: int  # WDS frequencyCode
    scalar: int  # WDS scalarFactorCode
    uom: int  # WDS memberUomCode

    @property
    def sid(self) -> str:
        return f"v{self.vector}"


SERIES = [
    # 36-10-0104: GDP, expenditure-based, chained (2017) dollars, SAAR, quarterly, from 1961-Q1.
    Series("CA_GDP_REAL", 62305752, 36100104, "1.1.1.30.0.0.0.0.0.0", 9, 6, 81),
    # 36-10-0434: GDP at basic prices by industry, chained (2017) dollars, SAAR, monthly, from 1997-01.
    Series("CA_GDP_REAL_M", 65201210, 36100434, "1.1.1.1.0.0.0.0.0.0", 6, 6, 81),
    # 36-10-0434 "Industrial production" aggregate (mining, oil & gas, utilities, manufacturing), value added.
    Series("CA_IP", 65201219, 36100434, "1.1.1.10.0.0.0.0.0.0", 6, 6, 81),
    # 18-10-0006: CPI all-items, seasonally adjusted, 2002=100, from 1992-01.
    Series("CA_CPI", 41690914, 18100006, "1.1.0.0.0.0.0.0.0.0", 6, 0, 17),
    # 14-10-0287: LFS unemployment rate, 15 years and over, both genders, SA, from 1976-01.
    Series("CA_UNRATE", 2062815, 14100287, "1.7.1.1.1.1.0.0.0.0", 6, 0, 239),
]
BY_KEY = {s.key: s for s in SERIES}


def _objects(text: str, what: str) -> dict[int, dict]:
    """WDS answers a list of {status, object}; index the objects by vectorId (response order is not stable)."""
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        raise SourceError(f"StatCan {what}: not JSON ({e})") from e
    if not isinstance(doc, list):
        raise SourceError(f"StatCan {what}: unexpected payload {str(doc)[:200]}")
    out: dict[int, dict] = {}
    for item in doc:
        obj = item.get("object")
        if item.get("status") != "SUCCESS" or not isinstance(obj, dict):
            out[-len(out) - 1] = {"_error": f"{item.get('status')}: {str(obj)[:200]}"}
            continue
        out[int(obj["vectorId"])] = obj
    return out


def validate_info(text: str, specs: list[Series]) -> dict[str, str]:
    """getSeriesInfoFromVector: return {key: error} for vectors whose metadata no longer match the spec."""
    objs = _objects(text, "series info")
    errors: dict[str, str] = {}
    for s in specs:
        o = objs.get(s.vector)
        if o is None:
            errors[s.key] = f"StatCan {s.sid}: no series info returned"
            continue
        expected = {
            "productId": s.product,
            "coordinate": s.coordinate,
            "frequencyCode": s.freq,
            "scalarFactorCode": s.scalar,
            "memberUomCode": s.uom,
            "terminated": 0,
        }
        bad = {k: o.get(k) for k, v in expected.items() if o.get(k) != v}
        if bad:
            errors[s.key] = f"StatCan {s.sid}: metadata changed {bad} (expected {expected})"
    return errors


def parse_data(
    text: str, specs: list[Series]
) -> tuple[dict[str, list[Obs]], dict[str, datetime], dict[str, str]]:
    """getDataFromVectorsAndLatestNPeriods -> (observations, latest release time (UTC, naive), errors) per key."""
    objs = _objects(text, "data")
    obs: dict[str, list[Obs]] = {}
    released: dict[str, datetime] = {}
    errors: dict[str, str] = {}
    for s in specs:
        o = objs.get(s.vector)
        if o is None:
            errors[s.key] = f"StatCan {s.sid}: no data returned"
            continue
        try:
            if o.get("productId") != s.product or o.get("coordinate") != s.coordinate:
                raise SourceError(
                    f"StatCan {s.sid}: product/coordinate changed to {o.get('productId')}/{o.get('coordinate')}"
                )
            out: list[Obs] = []
            times: list[datetime] = []
            for p in o.get("vectorDataPoint") or []:
                if p.get("frequencyCode") != s.freq or p.get("scalarFactorCode") != s.scalar:
                    raise SourceError(
                        f"StatCan {s.sid}: frequency/scalar changed to {p.get('frequencyCode')}/"
                        f"{p.get('scalarFactorCode')} (expected {s.freq}/{s.scalar})"
                    )
                sym, status = int(p.get("symbolCode") or 0), int(p.get("statusCode") or 0)
                if sym not in SYMBOL or status not in STATUS:
                    raise SourceError(f"StatCan {s.sid}: unknown symbol/status code {sym}/{status}")
                notes = [n for n in (SYMBOL[sym], STATUS[status]) if n]
                period = datetime.strptime(p["refPer"], "%Y-%m-%d").date()
                value = p.get("value")
                if value is None and not out:
                    continue  # placeholder before the series starts
                out.append(
                    Obs(s.key, period, None if value is None else float(value), "; ".join(notes) or None)
                )
                if p.get("releaseTime"):
                    local = datetime.strptime(p["releaseTime"], "%Y-%m-%dT%H:%M").replace(tzinfo=ET)
                    times.append(local.astimezone(UTC).replace(tzinfo=None))
            if not any(x.value is not None for x in out):
                raise SourceError(f"StatCan {s.sid}: no observations with values")
            if len({x.period for x in out}) != len(out):
                raise SourceError(f"StatCan {s.sid}: duplicate reference periods")
            obs[s.key] = sorted(out, key=lambda x: x.period)
            if times:
                released[s.key] = max(times)
        except (SourceError, KeyError, ValueError, TypeError) as e:
            errors[s.key] = (
                str(e) if isinstance(e, SourceError) else f"StatCan {s.sid}: bad data point ({e!r})"
            )
    return obs, released, errors


def _latest_n(store: Store | None, key: str, backfill: bool) -> int:
    if backfill or store is None or store.series(key).empty:
        return FULL_N
    return INCREMENTAL_N


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    specs = [BY_KEY[k] for k in keys]
    with client() as c:
        r = request(c, "POST", WDS + "getSeriesInfoFromVector", json=[{"vectorId": s.vector} for s in specs])
        if r.status_code != 200:
            raise SourceError(f"StatCan getSeriesInfoFromVector: HTTP {r.status_code}")
        res.raw_paths.append(archive_raw(SOURCE_VALUE, "series-info.json", r.content))
        bad = validate_info(r.text, specs)
        res.errors += list(bad.values())
        specs = [s for s in specs if s.key not in bad]
        if specs:
            body = [{"vectorId": s.vector, "latestN": _latest_n(store, s.key, backfill)} for s in specs]
            r = request(c, "POST", WDS + "getDataFromVectorsAndLatestNPeriods", json=body)
            if r.status_code == 409:
                raise SourceError("StatCan: tables locked for a release (HTTP 409, typically 00:00-08:30 ET)")
            if r.status_code != 200:
                raise SourceError(f"StatCan getDataFromVectorsAndLatestNPeriods: HTTP {r.status_code}")
            res.raw_paths.append(archive_raw(SOURCE_VALUE, "data.json", r.content))
            obs, released, errors = parse_data(r.text, specs)
            res.errors += list(errors.values())
            for k, o in obs.items():
                res.observations += o
                rel = released.get(k)
                res.notes.append(f"{k} {len(o)} obs (latest {o[-1].period}, released {rel or 'unknown'} UTC)")
            if released and len(set(released.values())) == 1 and set(released) == set(obs):
                res.source_published_at = next(iter(released.values()))
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["statcan: no Statistics Canada indicators registered"])
    return fetch_series(keys, store, backfill)
