"""Office of Financial Research (U.S. Treasury) Financial Stress Index (OFR FSI).

File: https://www.financialresearch.gov/financial-stress-index/data/fsi.csv, the "Download all data" link of
https://www.financialresearch.gov/financial-stress-index/ (read 2026-12-19). Columns: Date, OFR FSI, Credit, Equity
valuation, Safe assets, Funding, Volatility, United States, Other advanced economies, Emerging markets; daily (U.S.
trading days) from 2000-01-03. No key or registration; robots.txt (read 2026-12-19) disallows only /error/, /test/,
/this-page-has-moved/ and /about/introduction/.

Description (same page): a daily, market-based gauge of stress in global financial markets built from 33 market
variables; "zero" is average stress (positive = above average). The five category columns and three regional columns
are contributions that sum to the headline. The page notes the index publishes with data current from two business
days prior and is revised (e.g. a CEMBI Strip Spread feed error affecting 15-22 May 2026 was corrected; revision
history: /financial-stress-index/files/FSI_Revision_History_2023-06-27.xlsx). Revisions are stored as revisions.

Terms: OFR Legal Notices (https://www.financialresearch.gov/legal-notices/, read 2026-12-19; no date shown): "No
copyright may be claimed for any work on this website that was created by a federal employee in the course of his or
her duties", "credit is requested if you reproduce or copy any such work"; "If copyrighted material appears on the
site or is reached through a link on this site, the copyright holder must be consulted before the material may be
reproduced." The FSI page adds: "This OFR monitor is presented solely for informative purposes and should not be
relied upon for financial decisions" and "The OFR makes no warranty, express or implied ...". The index is an OFR
computation; the 33 underlying market series (some from commercial vendors) are not published and not ingested.
Suggested citation (from the page): Office of Financial Research, "OFR Financial Stress Index," refreshed daily,
https://www.financialresearch.gov/financial-stress-index/ (accessed <date>).

`fetch` writes only keys registered to the "ofr" source that are listed in COLUMNS (inert until then).
"""

from __future__ import annotations

import csv
import hashlib
import io
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

SOURCE_VALUE = "ofr"
URL = "https://www.financialresearch.gov/financial-stress-index/data/fsi.csv"
HEADER = [
    "Date",
    "OFR FSI",
    "Credit",
    "Equity valuation",
    "Safe assets",
    "Funding",
    "Volatility",
    "United States",
    "Other advanced economies",
    "Emerging markets",
]
COLUMNS = {
    "OFR_FSI": "OFR FSI",
    "OFR_FSI_CREDIT": "Credit",
    "OFR_FSI_EQUITY": "Equity valuation",
    "OFR_FSI_SAFE_ASSETS": "Safe assets",
    "OFR_FSI_FUNDING": "Funding",
    "OFR_FSI_VOLATILITY": "Volatility",
    "OFR_FSI_US": "United States",
    "OFR_FSI_OTHER_ADV": "Other advanced economies",
    "OFR_FSI_EM": "Emerging markets",
}
PLAUSIBLE = (-20.0, 100.0)  # index units; the 2008 peak was below 30


def parse_csv(text: str, keys: list[str]) -> list[Obs]:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    if not rows or [h.strip() for h in rows[0]] != HEADER:
        raise SourceError(f"OFR FSI CSV header changed: {rows[0] if rows else 'empty'}")
    idx = {k: HEADER.index(COLUMNS[k]) for k in keys}
    out: list[Obs] = []
    prev: date | None = None
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        if len(r) != len(HEADER):
            raise SourceError(f"OFR FSI CSV: malformed row {r}")
        p = datetime.strptime(r[0].strip(), "%Y-%m-%d").date()
        if prev is not None and p <= prev:
            raise SourceError(f"OFR FSI CSV: dates not strictly increasing at {p}")
        prev = p
        for k, i in idx.items():
            raw = r[i].strip()
            if not raw:
                continue
            v = float(raw)
            if not PLAUSIBLE[0] <= v <= PLAUSIBLE[1]:
                raise SourceError(f"OFR FSI CSV: {COLUMNS[k]}={v} on {p} outside {PLAUSIBLE}")
            out.append(Obs(k, p, v))
    if not out:
        raise SourceError("OFR FSI CSV: no observations")
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in COLUMNS]
    if not keys:
        return FetchResult(notes=["ofr: no OFR indicators registered"])
    cached = store.cache_get(URL)
    headers = {}
    if cached and not backfill and all(not store.series(k).empty for k in keys):
        if cached["etag"]:
            headers["If-None-Match"] = cached["etag"]
        if cached["last_modified"]:
            headers["If-Modified-Since"] = cached["last_modified"]
    with client() as c:
        r = request(c, "GET", URL, headers=headers)
    if r.status_code == 304:
        return FetchResult(not_modified=True, notes=["OFR FSI: not modified"])
    if r.status_code != 200:
        raise SourceError(f"OFR FSI CSV: HTTP {r.status_code}")
    obs = parse_csv(r.text, keys)
    lm = r.headers.get("last-modified")
    raw = archive_raw(SOURCE_VALUE, "fsi.csv", r.content)
    store.cache_put(URL, r.headers.get("etag"), lm, hashlib.sha256(r.content).hexdigest())
    return FetchResult(
        observations=obs,
        raw_paths=[raw],
        source_published_at=parsedate_to_datetime(lm).replace(tzinfo=None) if lm else None,
        notes=[f"OFR FSI: {len(obs)} obs through {max(o.period for o in obs)} (Last-Modified {lm})"],
    )
