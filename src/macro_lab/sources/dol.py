"""U.S. Department of Labor weekly unemployment insurance claims (national, report r539, XML).

DOL materials created by the federal government are public domain (https://www.dol.gov/general/aboutdol/copyright,
verified 2026-12-17). Seasonally adjusted national series; the latest week is an advance figure revised next week.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date, datetime

from macro_lab.http import SourceError, client, request
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

URL = "https://oui.doleta.gov/unemploy/wkclaims/report.asp"
FIRST_YEAR = 1967


def parse_xml(text: str) -> list[Obs]:
    root = ET.fromstring(text.strip())
    out = []
    for wk in root.iter("week"):
        d = datetime.strptime(wk.findtext("weekEnded"), "%m/%d/%Y").date()
        for tag, key in (("InitialClaims", "CLAIMS_INITIAL"), ("ContinuedClaims", "CLAIMS_CONTINUING")):
            v = (wk.findtext(f"{tag}/SA") or "").replace(",", "").strip()
            if v:
                out.append(Obs(key, d, float(v)))
    return out


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    today = date.today()
    full = backfill or store.series("CLAIMS_INITIAL").empty
    start = FIRST_YEAR if full else today.year - 1  # two years catches seasonal-factor and advance revisions
    form = {
        "level": "us",
        "final_yr": str(today.year + 1),
        "strtdate": str(start),
        "enddate": str(today.year),
        "filetype": "xml",
        "submit": "Submit",
    }
    with client(timeout=180) as c:
        r = request(c, "POST", URL, data=form)
    if r.status_code != 200 or "<week>" not in r.text:
        raise SourceError(f"DOL claims: HTTP {r.status_code}, unexpected payload {r.text[:100]!r}")
    res = FetchResult(raw_paths=[archive_raw("dol", f"r539-{start}-{today.year}.xml", r.content)])
    res.observations = parse_xml(r.text)
    res.notes.append(f"DOL r539 {start}-{today.year}: {len(res.observations)} obs")
    return res
