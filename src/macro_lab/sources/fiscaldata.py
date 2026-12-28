"""U.S. Treasury Fiscal Data API: Daily Treasury Statement (DTS) Table I, operating cash balance.

Terms (read 2026-12-18): API documentation, "License and Authorization"
(https://fiscaldata.treasury.gov/api-documentation/): "The data is offered free, without restriction, and
available to copy, adapt, redistribute, or otherwise use for non-commercial or commercial purposes." The API
is open: "it does not require a user account or registration for a token." Attribution we use:
"Source: U.S. Department of the Treasury, Bureau of the Fiscal Service."

TGA_DAILY is the Treasury General Account closing balance for each DTS business day, in millions of dollars.
It is a different series from the H.4.1 TGA Wednesday level (key TGA): daily vs weekly, Treasury's statement
vs the Fed's balance sheet; on Wednesdays the two normally agree (2026-12-16: 924,399 both). DTS data for a
day appear around 4:00 p.m. ET the next business day; the API exposes no publication timestamp.

Account labels changed over time, all for the same account at the Federal Reserve ("As of the October 1, 2021
statement, all references to Federal Reserve Account throughout the DTS are changed to Treasury General Account
(TGA)", dataset notes):
  2005-10-03 .. 2021-09-30  "Federal Reserve Account"                          close_today_bal
  2021-10-01 .. 2022-04-15  "Treasury General Account (TGA)"                   close_today_bal
  2022-04-18 ..             "Treasury General Account (TGA) Closing Balance"   value sits in open_today_bal
In the post-2022 layout the API puts the row's "Today" column in `open_today_bal` (close_today_bal is "null").
Before 2008-12 Treasury also held cash in Tax and Loan Note accounts at commercial banks; those are excluded.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

URL = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance"
)
FIELDS = "record_date,account_type,close_today_bal,open_today_bal"
DTS_START = date(2005, 10, 3)
KEY = "TGA_DAILY"
CLOSE_COLUMN = {
    "Federal Reserve Account": "close_today_bal",
    "Treasury General Account (TGA)": "close_today_bal",
    "Treasury General Account (TGA) Closing Balance": "open_today_bal",
}
NULLS = {"", "null", None}


def _num(v) -> float | None:
    return None if v in NULLS else float(str(v).replace(",", ""))


def parse_operating_cash(rows: list[dict], key: str = KEY) -> list[Obs]:
    out: dict[date, float] = {}
    for r in rows:
        acct = (r.get("account_type") or "").strip()
        if acct not in CLOSE_COLUMN:
            continue
        col = CLOSE_COLUMN[acct]
        v = _num(r.get(col))
        if col == "open_today_bal" and _num(r.get("close_today_bal")) is not None:
            raise SourceError(
                f"DTS {r.get('record_date')}: TGA closing row now fills close_today_bal; recheck"
            )
        if v is None:
            raise SourceError(f"DTS {r.get('record_date')}: TGA closing balance missing in {col}")
        d = datetime.strptime(r["record_date"], "%Y-%m-%d").date()
        if d in out and out[d] != v:
            raise SourceError(f"DTS {d}: conflicting TGA closing balances {out[d]} vs {v}")
        out[d] = v
    return [Obs(key, d, v) for d, v in sorted(out.items())]


def fetch_rows(c, start: date) -> tuple[list[dict], list[bytes]]:
    rows: list[dict] = []
    bodies: list[bytes] = []
    page = 1
    while True:
        url = (
            f"{URL}?fields={FIELDS}&filter=record_date:gte:{start}&sort=record_date"
            f"&page%5Bsize%5D=10000&page%5Bnumber%5D={page}"
        )
        r = request(c, "GET", url)
        if r.status_code != 200:
            raise SourceError(f"Fiscal Data DTS: HTTP {r.status_code}")
        bodies.append(r.content)
        j = json.loads(r.content)
        rows += j.get("data", [])
        if page >= int(j.get("meta", {}).get("total-pages") or 1):
            return rows, bodies
        page += 1


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    if not any(i.key == KEY for i in INDICATORS):
        res.notes.append(f"fiscaldata: {KEY} not registered")
        return res
    current = store.series(KEY)
    if backfill or current.empty:
        start = DTS_START
    else:
        last = current["period"].max()
        start = (last.date() if hasattr(last, "date") else last) - timedelta(days=14)
    with client() as c:
        rows, bodies = fetch_rows(c, start)
    for i, b in enumerate(bodies, 1):
        res.raw_paths.append(archive_raw("fiscaldata", f"dts-operating-cash-{start}-p{i}.json", b))
    res.observations = parse_operating_cash(rows)
    res.notes.append(f"{KEY} {len(res.observations)} obs from {start}")
    return res
