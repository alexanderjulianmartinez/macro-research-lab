"""Federal Reserve Bank of New York Markets Data API: EFFR and overnight reverse repo (ON RRP) operation results.

Terms (https://www.newyorkfed.org/privacy/termsofuse, last updated 2023-06-09, verified 2026-12-17): non-exclusive
license to use, copy and distribute Content for personal or business purposes, including automated access;
source identifiers must be retained. Reference rates (EFFR) carry additional disclaimers
(https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates).
Attribution: "Source: Federal Reserve Bank of New York."

EFFR: the New York Fed administers and publishes EFFR (~9:00 ET for the prior business day); the Board's H.15
republishes the same rate later the same day. API history starts 2000-07-03 (H.15 from 1954-07-01).

ON RRP: the API returns each reverse repo operation; we store the sum of accepted amounts of the day's
*overnight* reverse repo operations, dated by settlement date, in millions of dollars (ON_RRP_DAILY). This is
NOT the H.4.1 "Reverse repurchase agreements: Others" Wednesday level (ON_RRP): H.4.1 also includes any term
reverse repos with non-foreign counterparties and is a balance-sheet level, whereas this is the operation result.
On ordinary Wednesdays the two agree (e.g. 2026-12-16: 9,871 both).

This module does not handle SOFR (see nyfed.py); `fetch` writes only the keys below that the registry assigns to
the NY Fed source, so it is inert until the registry is changed.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from macro_lab.http import SourceError, client, request
from macro_lab.registry import Source, for_source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

API = "https://markets.newyorkfed.org/api/"
EFFR_START = date(2000, 7, 3)
RRP_START = date(2000, 7, 1)
KEYS = {"EFFR", "ON_RRP_DAILY"}


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def parse_effr(payload: dict, key: str = "EFFR") -> list[Obs]:
    out = []
    for r in payload.get("refRates", []):
        if r.get("type") != "EFFR":
            raise SourceError(f"Unexpected rate type {r.get('type')}")
        out.append(
            Obs(
                key,
                _d(r["effectiveDate"]),
                float(r["percentRate"]),
                ("revised" if r.get("revisionIndicator") else None),
            )
        )
    return out


def parse_rrp(payload: dict, key: str = "ON_RRP_DAILY") -> list[Obs]:
    """Daily total accepted in overnight reverse repo operations (millions of dollars, by settlement date)."""
    ops = payload.get("repo", {}).get("operations")
    if ops is None:
        raise SourceError("NY Fed RRP payload has no repo.operations")
    total: dict[date, int] = defaultdict(int)
    for o in ops:
        if o.get("operationType") != "Reverse Repo" or o.get("term") != "Overnight":
            continue  # repo (SRF) and term RRP operations are different instruments
        if o.get("auctionStatus") != "Results":
            continue  # announced or in progress: no result yet, not a zero
        amt = o.get("totalAmtAccepted")
        if amt is None:
            raise SourceError(f"NY Fed RRP {o.get('operationId')}: no totalAmtAccepted")
        total[_d(o["settlementDate"])] += int(amt)
    return [Obs(key, d, v / 1e6) for d, v in sorted(total.items())]


def _get(c, url: str) -> bytes:
    r = request(c, "GET", url)
    if r.status_code != 200:
        raise SourceError(f"NY Fed {url}: HTTP {r.status_code}")
    return r.content


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = {i.key for i in for_source(Source.NYFED)} & KEYS
    res = FetchResult()
    if not keys:
        res.notes.append("nyfed_markets: no EFFR/ON_RRP_DAILY indicators registered under NY Fed")
        return res
    today = date.today()
    with client() as c:
        if "EFFR" in keys:
            if backfill or store.series("EFFR").empty:
                url = f"{API}rates/unsecured/effr/search.json?startDate={EFFR_START}&endDate={today}"
            else:
                url = f"{API}rates/unsecured/effr/last/30.json"
            body = _get(c, url)
            res.raw_paths.append(archive_raw("nyfed", "effr.json", body))
            obs = parse_effr(json.loads(body))
            res.observations += obs
            res.notes.append(f"EFFR {len(obs)} obs")
        if "ON_RRP_DAILY" in keys:
            if backfill or store.series("ON_RRP_DAILY").empty:
                start = RRP_START
            else:
                start = store.series("ON_RRP_DAILY")["period"].max() - timedelta(days=14)
                start = start.date() if hasattr(start, "date") else start
            url = f"{API}rp/results/search.json?startDate={start}&endDate={today}&operationTypes=reverserepo"
            body = _get(c, url)
            res.raw_paths.append(archive_raw("nyfed", "rrp.json", body))
            obs = parse_rrp(json.loads(body))
            res.observations += obs
            res.notes.append(f"ON_RRP_DAILY {len(obs)} obs")
    return res
