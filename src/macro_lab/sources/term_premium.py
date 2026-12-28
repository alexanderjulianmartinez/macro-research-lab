"""Model estimates of the 10-year Treasury term premium: Kim–Wright (Federal Reserve Board) and ACM (New York Fed).

Both are MODEL ESTIMATES from affine term-structure models, not observed prices; they differ by construction and
are revised when the models are re-estimated. Reports must label them as such.

Kim–Wright (KW)
  File: https://www.federalreserve.gov/data/yield-curve-tables/feds200533.csv, linked from "Three-Factor Nominal
  Term Structure Model" (https://www.federalreserve.gov/data/three-factor-nominal-term-structure-model.htm, read
  2026-12-19). The page: "This model is a staff research product and not an official statistical release", "subject
  to delay, revision, or methodological changes without advance notice"; "We generally try to post the updated series
  once per week; typically, updated series data will be posted on Tuesday for the period up to the Friday of the
  previous week." The CSV preamble states "All rates are in percentage points." (validated on every fetch). Column
  THREEFYTP1000.B = "Term premium on an xx year zero coupon bond" for xx = 10; daily (business days) from 1990-01-02;
  holidays carry "NA" (not observations). Method: Kim & Wright (2005), FEDS 2005-33.
  Terms: Board disclaimer (https://www.federalreserve.gov/disclaimer.htm, "Last Update: August 02, 2024", read
  2026-12-19): "Unless otherwise indicated, information on Board's website is in the public domain and may be copied
  and distributed without permission. Please cite to the Board as the source of the information."

ACM (Adrian, Crump & Moench, 2013)
  File: https://www.newyorkfed.org/medialibrary/media/research/data_indicators/ACMTermPremium.xls, the Downloads link
  of "Treasury Term Premia" (https://www.newyorkfed.org/research/data_indicators/term-premia-tabs, read 2026-12-19).
  Sheet "ACM Daily", column ACMTP10 (10-year term premium, percent), daily from 1961-06-14. The page states: "The ACM
  model is re-estimated once a month. This may result in minor changes to the historical decompositions of Treasury
  yields" and "The data do not represent official estimates of the Federal Reserve Bank of New York, its President,
  the Federal Reserve System, or the Federal Open Market Committee." Inputs are Gürkaynak–Sack–Wright yields
  (Federal Reserve Board). No third-party restriction is indicated for this file.
  Terms: NY Fed Terms of Use (https://www.newyorkfed.org/privacy/termsofuse, "Last Updated: 6/9/2023", read
  2026-12-19) grant "a non-exclusive license, subject to the Terms, to use, copy, and distribute Content ... for your
  personal or business purposes", including to "Access the Content, manually or through an automated process or
  device" and "Download, store, and use Content in any format or media"; attribution required: "© [year] Federal
  Reserve Bank of New York. Content from the New York Fed subject to the Terms of Use at newyorkfed.org."

`fetch_kw` / `fetch_acm` write only keys registered to the "fed_board_kw" / "nyfed_acm" sources (inert until then).
Both files are re-downloaded in full (conditional GET); revised history is recorded as revisions (append-only).
"""

from __future__ import annotations

import csv
import hashlib
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

KW_SOURCE = "fed_board_kw"
KW_URL = "https://www.federalreserve.gov/data/yield-curve-tables/feds200533.csv"
KW_COLUMNS = {"TERM_PREMIUM_10Y_KW": "THREEFYTP1000.B"}
KW_UNIT_LINE = "All rates are in percentage points."

ACM_SOURCE = "nyfed_acm"
ACM_URL = "https://www.newyorkfed.org/medialibrary/media/research/data_indicators/ACMTermPremium.xls"
ACM_SHEET = "ACM Daily"
ACM_COLUMNS = {"TERM_PREMIUM_10Y_ACM": "ACMTP10"}

PLAUSIBLE = (-5.0, 10.0)  # percentage points; refuses e.g. a silent switch to basis points


def _check(v: float, what: str, p: date) -> float:
    if not PLAUSIBLE[0] <= v <= PLAUSIBLE[1]:
        raise SourceError(f"{what}: {v} on {p} outside {PLAUSIBLE} percentage points (unit change?)")
    return v


def parse_kw_csv(text: str, keys: list[str]) -> list[Obs]:
    lines = text.lstrip("﻿").splitlines()
    try:
        h = next(n for n, line in enumerate(lines) if line.startswith("Date,"))
    except StopIteration:
        raise SourceError("Kim–Wright CSV: no 'Date,' header row") from None
    if not any(KW_UNIT_LINE in line for line in lines[:h]):
        raise SourceError(f"Kim–Wright CSV: unit statement {KW_UNIT_LINE!r} missing from the preamble")
    rows = list(csv.reader(lines[h:]))
    header = rows[0]
    idx = {}
    for k in keys:
        if KW_COLUMNS[k] not in header:
            raise SourceError(f"Kim–Wright CSV no longer contains {KW_COLUMNS[k]}")
        idx[k] = header.index(KW_COLUMNS[k])
    out: list[Obs] = []
    seen: set[date] = set()
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        p = datetime.strptime(r[0].strip(), "%Y-%m-%d").date()
        if p in seen:
            raise SourceError(f"Kim–Wright CSV: duplicate date {p}")
        seen.add(p)
        for k, i in idx.items():
            raw = r[i].strip() if i < len(r) else ""
            if raw in ("", "NA"):
                continue  # holiday / not computed: not an observation
            out.append(Obs(k, p, _check(float(raw), KW_COLUMNS[k], p)))
    if not out:
        raise SourceError("Kim–Wright CSV: no observations")
    return out


def _xls_date(cell, datemode: int) -> date:
    import xlrd

    if cell.ctype == xlrd.XL_CELL_DATE or cell.ctype == xlrd.XL_CELL_NUMBER:
        return xlrd.xldate.xldate_as_datetime(cell.value, datemode).date()
    return datetime.strptime(str(cell.value).strip(), "%d-%b-%Y").date()


def parse_acm_xls(content: bytes, keys: list[str]) -> list[Obs]:
    import xlrd

    try:
        wb = xlrd.open_workbook(file_contents=content, on_demand=True)
    except Exception as e:  # xlrd raises several types for corrupt / non-xls payloads
        raise SourceError(f"ACM workbook could not be read: {e}") from e
    if ACM_SHEET not in wb.sheet_names():
        raise SourceError(f"ACM workbook has no sheet {ACM_SHEET!r} (sheets: {wb.sheet_names()})")
    sh = wb.sheet_by_name(ACM_SHEET)
    header = [str(sh.cell_value(0, c)).strip() for c in range(sh.ncols)]
    if not header or header[0] != "DATE":
        raise SourceError(f"ACM sheet header changed: {header[:3]}")
    idx = {}
    for k in keys:
        if ACM_COLUMNS[k] not in header:
            raise SourceError(f"ACM sheet no longer contains {ACM_COLUMNS[k]}")
        idx[k] = header.index(ACM_COLUMNS[k])
    out: list[Obs] = []
    seen: set[date] = set()
    for r in range(1, sh.nrows):
        first = sh.cell(r, 0)
        if str(first.value).strip() == "":
            continue
        p = _xls_date(first, wb.datemode)
        if p in seen:
            raise SourceError(f"ACM sheet: duplicate date {p}")
        seen.add(p)
        for k, c in idx.items():
            v = sh.cell_value(r, c)
            if v == "" or v is None:
                continue
            out.append(Obs(k, p, _check(float(v), ACM_COLUMNS[k], p)))
    if not out:
        raise SourceError("ACM sheet: no observations")
    return out


def _conditional_get(store: Store, url: str, keys: list[str], backfill: bool, timeout: float = 120):
    cached = store.cache_get(url)
    headers = {}
    if cached and not backfill and all(not store.series(k).empty for k in keys):
        if cached["etag"]:
            headers["If-None-Match"] = cached["etag"]
        if cached["last_modified"]:
            headers["If-Modified-Since"] = cached["last_modified"]
    with client(timeout=timeout) as c:
        return request(c, "GET", url, headers=headers)


def _fetch(store, backfill, source, url, columns, parse, raw_name, label) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == source and i.key in columns]
    if not keys:
        return FetchResult(notes=[f"{source}: no {label} indicators registered"])
    r = _conditional_get(store, url, keys, backfill)
    if r.status_code == 304:
        return FetchResult(not_modified=True, notes=[f"{label}: not modified"])
    if r.status_code != 200:
        raise SourceError(f"{label}: HTTP {r.status_code}")
    obs = parse(r.content, keys)
    lm = r.headers.get("last-modified")
    sha = hashlib.sha256(r.content).hexdigest()
    # Keep an extract of what we ingested plus the full file's hash (the files are 6.5 MB / 10 MB, mostly columns
    # we do not use).
    extract = "\n".join(f"{o.series_key},{o.period},{o.value!r}" for o in obs)
    raw = archive_raw(source, raw_name, f"# source={url} last_modified={lm} sha256={sha}\n{extract}".encode())
    store.cache_put(url, r.headers.get("etag"), lm, sha)
    return FetchResult(
        observations=obs,
        raw_paths=[raw],
        source_published_at=parsedate_to_datetime(lm).replace(tzinfo=None) if lm else None,
        notes=[f"{label}: {len(obs)} obs through {max(o.period for o in obs)} (Last-Modified {lm})"],
    )


def fetch_kw(store: Store, backfill: bool = False) -> FetchResult:
    return _fetch(
        store,
        backfill,
        KW_SOURCE,
        KW_URL,
        KW_COLUMNS,
        lambda content, keys: parse_kw_csv(content.decode("utf-8"), keys),
        "kw-extract.txt",
        "Kim–Wright",
    )


def fetch_acm(store: Store, backfill: bool = False) -> FetchResult:
    return _fetch(store, backfill, ACM_SOURCE, ACM_URL, ACM_COLUMNS, parse_acm_xls, "acm-extract.txt", "ACM")
