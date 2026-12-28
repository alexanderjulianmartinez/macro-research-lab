"""Gilchrist–Zakrajšek (GZ) corporate credit spread and excess bond premium (EBP), Federal Reserve Board staff.

File: https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv, the permanent URL announced in the FEDS
Note "Updating the Recession Risk and the Excess Bond Premium" (Favara, Gilchrist, Lewis & Zakrajšek, 2016-10-06;
https://www.federalreserve.gov/econres/notes/feds-notes/updating-the-recession-risk-and-the-excess-bond-premium-20161006.html,
"Last Update: December 11, 2026", read 2026-12-19). Columns: date, gz_spread, ebp, est_prob (monthly, from 1973-01).

The note says: "we will endeavor to have the updated series posted sometime after 10:00 a.m. on the fourth business
day of each month"; "the entire history of the EBP may revise each month"; and "Because the EBP is a staff research
product and not an official statistical release, it is subject to delay, revision, or methodological changes without
advance notice." The spread is "estimated using secondary market prices of senior unsecured bonds issued by a large
representative sample of U.S. non-financial firms"; since the September 2026 release "data for a small subset of bond
characteristics are sourced from a different commercial data provider" (unnamed).

Terms: the CSV is Board-hosted and carries no non-Board attribution or restriction, so the Board disclaimer applies:
"Unless otherwise indicated, information on Board's website is in the public domain and may be copied and distributed
without permission. Please cite to the Board as the source of the information." (https://www.federalreserve.gov/
disclaimer.htm, "Last Update: August 02, 2024", read 2026-12-19). What we store is the Board's published aggregate
index, not vendor bond prices; the underlying bond-level data are not published and are not ingested.

Units: the note does not state units; the values (e.g. gz_spread 1.08, ebp -0.07 for 2026-11) are percentage points
as in Gilchrist & Zakrajšek (2012, AER), which reports both in percentage points. Values outside plausible
percentage-point ranges are refused (guards against a silent switch to basis points). est_prob (model-implied
12-month recession probability) is a model forecast and is deliberately NOT ingested.

`fetch` writes only keys registered to the "fed_board_ebp" source that are listed in COLUMNS (inert until then).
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

SOURCE_VALUE = "fed_board_ebp"
URL = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"
HEADER = ["date", "gz_spread", "ebp", "est_prob"]
# registry key -> (CSV column, plausible percentage-point range)
COLUMNS = {"GZ_SPREAD": ("gz_spread", (-1.0, 15.0)), "EBP": ("ebp", (-5.0, 10.0))}


def parse_csv(text: str, keys: list[str]) -> list[Obs]:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    if not rows or [h.strip() for h in rows[0]] != HEADER:
        raise SourceError(f"GZ/EBP CSV header changed: {rows[0] if rows else 'empty'} (expected {HEADER})")
    out: list[Obs] = []
    prev: date | None = None
    for r in rows[1:]:
        if not r or not any(c.strip() for c in r):
            continue
        if len(r) != len(HEADER):
            raise SourceError(f"GZ/EBP CSV: malformed row {r}")
        p = datetime.strptime(r[0].strip(), "%Y-%m-%d").date()
        if p.day != 1:
            raise SourceError(f"GZ/EBP CSV: expected first-of-month dates, got {r[0]}")
        if prev is not None and p <= prev:
            raise SourceError(f"GZ/EBP CSV: dates not strictly increasing at {r[0]}")
        prev = p
        for k in keys:
            col, (lo, hi) = COLUMNS[k]
            raw = r[HEADER.index(col)].strip()
            if not raw:
                continue  # not published for that month
            v = float(raw)
            if not lo <= v <= hi:
                raise SourceError(f"GZ/EBP CSV: {col}={v} on {p} outside {lo}..{hi} pp (unit change?)")
            out.append(Obs(k, p, v))
    if not out:
        raise SourceError("GZ/EBP CSV: no observations")
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in COLUMNS]
    if not keys:
        return FetchResult(notes=["fed_board_ebp: no GZ/EBP indicators registered"])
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
        return FetchResult(not_modified=True, notes=["GZ/EBP: not modified"])
    if r.status_code != 200:
        raise SourceError(f"GZ/EBP CSV: HTTP {r.status_code}")
    obs = parse_csv(r.text, keys)
    lm = r.headers.get("last-modified")
    raw = archive_raw(SOURCE_VALUE, "ebp_csv.csv", r.content)
    store.cache_put(URL, r.headers.get("etag"), lm, hashlib.sha256(r.content).hexdigest())
    return FetchResult(
        observations=obs,
        raw_paths=[raw],
        source_published_at=parsedate_to_datetime(lm).replace(tzinfo=None) if lm else None,
        notes=[f"GZ/EBP: {len(obs)} obs through {max(o.period for o in obs)} (Last-Modified {lm})"],
    )
