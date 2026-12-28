"""Federal Reserve Bank of New York Markets Data API: SOFR.

Terms (https://www.newyorkfed.org/privacy/termsofuse, last updated 2023-06-09, verified 2026-12-17): non-exclusive
license to use, copy and distribute Content for personal or business purposes, including automated access;
source identifiers must be retained. Reference rates carry additional disclaimers. Attribution: "Source: Federal
Reserve Bank of New York."
"""

from __future__ import annotations

import json
from datetime import date, datetime

from macro_lab.http import SourceError, client, request
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

BASE = "https://markets.newyorkfed.org/api/rates/secured/sofr/"
SOFR_START = date(2018, 4, 2)


def parse(payload: dict) -> list[Obs]:
    out = []
    for r in payload.get("refRates", []):
        if r.get("type") != "SOFR":
            raise SourceError(f"Unexpected rate type {r.get('type')}")
        out.append(
            Obs(
                "SOFR",
                datetime.strptime(r["effectiveDate"], "%Y-%m-%d").date(),
                float(r["percentRate"]),
                ("revised" if r.get("revisionIndicator") else None),
            )
        )
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    full = backfill or store.series("SOFR").empty
    url = (
        f"{BASE}search.json?startDate={SOFR_START}&endDate={date.today()}" if full else f"{BASE}last/30.json"
    )
    with client() as c:
        r = request(c, "GET", url)
    if r.status_code != 200:
        raise SourceError(f"NY Fed SOFR: HTTP {r.status_code}")
    res = FetchResult(raw_paths=[archive_raw("nyfed", "sofr.json", r.content)])
    res.observations = parse(json.loads(r.content))
    res.notes.append(f"SOFR {len(res.observations)} obs")
    return res
