"""BLS Public Data API.

Terms (verified 2026-12-17, https://www.bls.gov/developers/termsOfService.htm): users must cite the retrieval
date and state that "BLS.gov cannot vouch for the data or analyses derived from these data after the data
have been retrieved from BLS.gov." Limits (https://www.bls.gov/developers/api_faqs.htm): unregistered v1 =
25 queries/day, 25 series and 10 years per query; registered v2 (BLS_API_KEY) = 500/day, 50 series, 20 years.
"""

from __future__ import annotations

import json
from datetime import date

from macro_lab import config
from macro_lab.http import SourceError, client, request
from macro_lab.registry import Source, for_source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

V1 = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
V2 = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BACKFILL_START_YEAR = 1970


def parse_response(payload: dict, id_to_key: dict[str, str]) -> tuple[list[Obs], list[str]]:
    """Parse a BLS JSON response. Annual averages (M13) are skipped; '-' values become explicit NULLs."""
    status = payload.get("status")
    messages = [m for m in payload.get("message", []) if m]
    if status != "REQUEST_SUCCEEDED":
        raise SourceError(f"BLS request not processed: {status}: {'; '.join(messages)}")
    out: list[Obs] = []
    for s in payload.get("Results", {}).get("series", []):
        sid = s["seriesID"]
        key = id_to_key.get(sid)
        if key is None:
            raise SourceError(f"BLS returned unexpected series {sid}")
        for d in s.get("data", []):
            period = d["period"]
            if len(period) != 3 or period[0] not in "MQ" or not period[1:].isdigit():
                continue
            n = int(period[1:])
            if (period[0] == "M" and n == 13) or (period[0] == "Q" and n == 5):  # annual averages
                continue
            month = n if period[0] == "M" else 3 * (n - 1) + 1
            raw = d.get("value", "").strip()
            notes = "; ".join(f["text"] for f in d.get("footnotes", []) if f and f.get("text"))
            try:
                value: float | None = float(raw.replace(",", ""))
            except ValueError:
                value = None
                notes = notes or f"Source value {raw!r} (unavailable)"
            out.append(Obs(key, date(int(d["year"]), month, 1), value, notes or None))
    return out, messages


def year_windows(start: int, end: int, span: int) -> list[tuple[int, int]]:
    out = []
    y = end
    while y >= start:
        out.append((max(start, y - span + 1), y))
        y -= span
    return out


DAILY_LIMIT = {"v1": 25, "v2": 500}
SAFETY_MARGIN = 3  # leave a few queries for manual use


MAX_SERIES = {"v1": 25, "v2": 50}


def api_version() -> str:
    return "v2" if config.bls_api_key() else "v1"


def plan_requests(
    missing: list[str], have: list[str], this_year: int, span: int, backfill: bool, max_series: int = 25
) -> list[tuple[list[str], int, int]]:
    """Requests as (series, start_year, end_year). The most recent window always includes every series (it picks
    up new periods and revisions); older windows are requested only for series that lack history. Each request
    carries at most `max_series` series (the API's per-query limit)."""
    everything = missing + have
    old = everything if backfill else missing
    windows = (
        year_windows(BACKFILL_START_YEAR, this_year, span) if old else [(this_year - span + 1, this_year)]
    )
    raw = [(everything, *windows[0])] + [(old, y0, y1) for y0, y1 in windows[1:]]
    return [(ids[i : i + max_series], y0, y1) for ids, y0, y1 in raw for i in range(0, len(ids), max_series)]


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    inds = for_source(Source.BLS)
    id_to_key = {i.source_series_id: i.key for i in inds}
    key = config.bls_api_key()
    url, span, tier = (V2, 20, "v2") if key else (V1, 10, "v1")
    this_year = date.today().year
    missing = [i.source_series_id for i in inds if store.series(i.key).empty]
    have = [i.source_series_id for i in inds if i.source_series_id not in missing]
    plan = plan_requests(missing, have, this_year, span, backfill, MAX_SERIES[tier])
    used = store.api_calls_today("bls")
    if used + len(plan) > DAILY_LIMIT[tier] - SAFETY_MARGIN:
        raise SourceError(
            f"BLS {tier} daily limit: {used} queries used today, {len(plan)} needed, limit {DAILY_LIMIT[tier]} "
            f"(margin {SAFETY_MARGIN}). Retry tomorrow or set BLS_API_KEY."
        )
    res = FetchResult()
    by_ident: dict[tuple[str, date], Obs] = {}
    with client() as c:
        for series_ids, y0, y1 in plan:
            body: dict = {"seriesid": series_ids, "startyear": str(y0), "endyear": str(y1)}
            if key:
                body["registrationkey"] = key
            store.count_api_call("bls")
            r = request(c, "POST", url, json=body)
            r.raise_for_status()
            res.raw_paths.append(archive_raw("bls", f"{y0}-{y1}.json", r.content))
            try:
                obs, messages = parse_response(json.loads(r.content), id_to_key)
            except SourceError as e:
                if "threshold" in str(e).lower():
                    # BLS's own daily counter is exhausted (its day may not match ours): stop retrying today.
                    store.count_api_call("bls", max(0, DAILY_LIMIT[tier] - store.api_calls_today("bls")))
                raise
            res.notes += [m for m in messages if "No Data Available" not in m]
            for o in obs:
                by_ident[(o.series_key, o.period)] = o
    res.observations = sorted(by_ident.values(), key=lambda o: (o.series_key, o.period))
    res.notes.append(
        f"BLS API {tier}; {len(plan)} queries ({used + len(plan)} today); backfilled {len(missing)} series"
    )
    return res
