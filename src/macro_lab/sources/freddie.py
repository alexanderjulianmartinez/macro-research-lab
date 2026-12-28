"""Freddie Mac Primary Mortgage Market Survey (PMMS) weekly history CSV.

Terms (https://www.freddiemac.com/pmms, verified 2026-12-17): "Information from this document may be used with
proper attribution. Alteration of this document or its content is strictly prohibited." We store values as
published and attribute "Freddie Mac Primary Mortgage Market Survey®".
"""

from __future__ import annotations

import csv
import io
from datetime import datetime

from macro_lab.http import SourceError, client, request
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

URL = "https://www.freddiemac.com/pmms/docs/PMMS_history.csv"


def parse_csv(text: str) -> list[Obs]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "pmms30" not in reader.fieldnames:
        raise SourceError(f"Unexpected PMMS header {reader.fieldnames}")
    out = []
    for row in reader:
        v = (row.get("pmms30") or "").strip()
        if v:
            out.append(Obs("MORTGAGE30", datetime.strptime(row["date"].strip(), "%m/%d/%Y").date(), float(v)))
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    with client() as c:
        r = request(c, "GET", URL)
    if r.status_code != 200:
        raise SourceError(f"PMMS: HTTP {r.status_code}")
    res = FetchResult(raw_paths=[archive_raw("freddie", "PMMS_history.csv", r.content)])
    res.observations = parse_csv(r.text)
    res.notes.append(f"PMMS {len(res.observations)} weekly obs")
    return res
