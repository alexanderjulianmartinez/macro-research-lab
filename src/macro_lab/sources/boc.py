"""Bank of Canada Valet API: policy rate, USD/CAD, and the Bank's preferred core inflation measures.

Terms (Bank of Canada Terms of Use, https://www.bankofcanada.ca/terms/, verified 2026-12-18 and 2026-12-19; no
date shown): "the Bank permits you to freely use, copy, distribute and transmit its website content" provided
"You must attribute the Bank of Canada as the source of the content, and indicate if changes were made", without
suggesting endorsement. Exchange rates "are released for statistical and analytical purposes only". Users must not
"Circumvent such limit or limits imposed by the Bank with respect to the number or frequency of requests" (the
Valet API is named). Every Valet response embeds `"terms": {"url": "https://www.bankofcanada.ca/terms/"}`.
Attribution: "Source: Bank of Canada (Valet API)." No key, registration or personal details are needed.

NOT USED: Government of Canada benchmark bond yields (`BD.CDN.2YR.DQ.YLD`, `BD.CDN.10YR.DQ.YLD`). Their Valet
metadata says the data are "proprietary to CanDeal and/or its licensors ... Commercial use, redistribution, or
other reuse is not authorized by the Bank". Do not add them here.

Endpoint: https://www.bankofcanada.ca/valet/observations/{series}/json[?start_date=YYYY-MM-DD]. The response's
`seriesDetail` (unit, frequency) is validated on every fetch, so a unit or frequency change fails loudly.
Missing dates (holidays; a series absent from an observation row) are not observations.

`fetch` writes only the keys below that the registry assigns to the "boc" source, so it is inert until the
registry is changed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

API = "https://www.bankofcanada.ca/valet/"
SOURCE_VALUE = "boc"  # registry Source enum value this adapter serves
DAILY_LOOKBACK_DAYS = 400  # incremental window for business-daily series
TERMS_URL = "https://www.bankofcanada.ca/terms/"


@dataclass(frozen=True)
class Series:
    key: str  # our registry key
    sid: str  # Valet series name
    unit: str  # expected seriesDetail.metadata.unit
    frequency: str  # expected seriesDetail.metadata.frequency
    daily: bool = False


SERIES = [
    # Business-daily step series of the target for the overnight rate (also StatCan vector v39079). Valet history
    # starts 2009-04-21. Decision days: 8 fixed dates a year, 09:45 ET; the new target shows from the next day.
    Series("CA_POLICY_RATE", "V39079", "Percent", "Business daily", daily=True),
    Series("USDCAD", "FXUSDCAD", "Canadian dollars per US dollar", "Business daily", daily=True),
    # Bank of Canada preferred core measures: 12-month % change, computed from StatCan CPI components (SA).
    Series("CA_CPI_TRIM", "CPI_TRIM", "Percent", "Monthly"),
    Series("CA_CPI_MEDIAN", "CPI_MEDIAN", "Percent", "Monthly"),
]
BY_KEY = {s.key: s for s in SERIES}


def series_url(spec: Series, start: date | None = None) -> str:
    url = f"{API}observations/{spec.sid}/json"
    return f"{url}?start_date={start.isoformat()}" if start else url


def parse_json(text: str, spec: Series) -> list[Obs]:
    """Parse one series' Valet JSON payload, validating unit and frequency metadata."""
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        raise SourceError(f"BoC {spec.sid}: not JSON ({e})") from e
    if not isinstance(doc, dict) or "observations" not in doc:
        raise SourceError(f"BoC {spec.sid}: unexpected payload (no observations): {str(doc)[:200]}")
    detail = (doc.get("seriesDetail") or {}).get(spec.sid)
    if not detail:
        raise SourceError(f"BoC {spec.sid}: seriesDetail missing")
    meta = detail.get("metadata") or {}
    if meta.get("unit") != spec.unit:
        raise SourceError(f"BoC {spec.sid}: unit changed to {meta.get('unit')!r} (expected {spec.unit!r})")
    if meta.get("frequency") != spec.frequency:
        raise SourceError(
            f"BoC {spec.sid}: frequency changed to {meta.get('frequency')!r} (expected {spec.frequency!r})"
        )
    terms = (doc.get("terms") or {}).get("url")
    if terms and terms.rstrip("/") != TERMS_URL.rstrip("/"):
        raise SourceError(f"BoC {spec.sid}: terms URL changed to {terms!r}; re-verify terms before ingesting")
    out: dict[date, Obs] = {}
    for row in doc["observations"]:
        cell = row.get(spec.sid)
        if not cell:
            continue  # this series has no value on that date (holiday, or another series' row)
        raw = str(cell.get("v", "")).strip()
        if not raw:
            continue
        try:
            d = datetime.strptime(row["d"], "%Y-%m-%d").date()
            v = float(raw)
        except (KeyError, ValueError) as e:
            raise SourceError(f"BoC {spec.sid}: bad observation {row!r}") from e
        if d in out:
            raise SourceError(f"BoC {spec.sid}: duplicate date {d}")
        out[d] = Obs(spec.key, d, v)
    if not out:
        raise SourceError(f"BoC {spec.sid}: no observations with values")
    return [out[d] for d in sorted(out)]


def _start(store: Store | None, spec: Series, backfill: bool) -> date | None:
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
                    raise SourceError(f"BoC {spec.sid}: HTTP {r.status_code}")
                res.raw_paths.append(archive_raw(SOURCE_VALUE, f"{spec.key.lower()}.json", r.content))
                obs = parse_json(r.text, spec)
            except SourceError as e:
                res.errors.append(str(e))
                continue
            res.observations += obs
            res.notes.append(f"{k} {len(obs)} obs (latest {obs[-1].period})")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["boc: no Bank of Canada indicators registered"])
    return fetch_series(keys, store, backfill)
