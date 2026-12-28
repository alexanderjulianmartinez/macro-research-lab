"""BEA NIPA flat files (no API key required).

https://apps.bea.gov/national/Release/TXT/NipaDataQ.txt and NipaDataM.txt hold the latest published vintage
of every NIPA series. BEA states its website information is public domain unless marked otherwise and asks
for the citation "Source: U.S. Bureau of Economic Analysis" (https://www.bea.gov/help/faq/145).

We use conditional GET (ETag / Last-Modified) so routine refreshes cost one HEAD-sized request when nothing
changed. The file's Last-Modified header is recorded as the source publication time of that vintage.
Only the extracted series are archived (the full files are ~35 MB each); the full file's SHA-256 is kept.
"""

from __future__ import annotations

import hashlib
import io
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import Frequency, Source, for_source
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

BASE = "https://apps.bea.gov/national/Release/TXT/"
FILES = {Frequency.QUARTERLY: "NipaDataQ.txt", Frequency.MONTHLY: "NipaDataM.txt"}


def parse_period(p: str) -> date:
    if "Q" in p:
        y, q = p.split("Q")
        return date(int(y), 3 * (int(q) - 1) + 1, 1)
    if "M" in p:
        y, m = p.split("M")
        return date(int(y), int(m), 1)
    raise ValueError(f"Unsupported BEA period {p!r}")


def parse_flat_file(text: str, code_to_key: dict[str, str]) -> tuple[list[Obs], str]:
    """Return observations for the wanted series codes plus the matching raw lines (for archiving)."""
    out: list[Obs] = []
    kept = []
    for line in io.StringIO(text):
        code, sep, rest = line.partition(",")
        code = code.strip().strip('"')
        if not sep or code not in code_to_key:
            continue
        kept.append(line)
        period, _, value = rest.strip().partition(",")
        v = value.strip().strip('"').replace(",", "")
        try:
            val: float | None = float(v)
            note = None
        except ValueError:
            val, note = None, f"Source value {v!r} (unavailable)"
        out.append(Obs(code_to_key[code], parse_period(period.strip().strip('"')), val, note))
    missing = set(code_to_key) - {k for k in (line.split(",")[0].strip('"') for line in kept)}
    if missing:
        raise SourceError(f"BEA flat file is missing series {sorted(missing)}")
    return out, "".join(kept)


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    published: list[datetime] = []
    with client(timeout=300) as c:
        for freq, fname in FILES.items():
            inds = [i for i in for_source(Source.BEA) if i.frequency == freq]
            if not inds:
                continue
            url = BASE + fname
            cached = store.cache_get(url)
            have_history = all(not store.series(i.key).empty for i in inds)
            headers = {}
            if cached and have_history and not backfill:
                if cached["etag"]:
                    headers["If-None-Match"] = cached["etag"]
                if cached["last_modified"]:
                    headers["If-Modified-Since"] = cached["last_modified"]
            r = request(c, "GET", url, headers=headers)
            if r.status_code == 304:
                res.notes.append(f"{fname}: not modified since {cached['last_modified']}")
                continue
            if r.status_code != 200:
                raise SourceError(f"BEA {fname}: HTTP {r.status_code}")
            sha = hashlib.sha256(r.content).hexdigest()
            lm = r.headers.get("last-modified")
            if lm:
                published.append(parsedate_to_datetime(lm).replace(tzinfo=None))
            obs, extract = parse_flat_file(r.text, {i.source_series_id: i.key for i in inds})
            header = f"# source={url} last_modified={lm} etag={r.headers.get('etag')} sha256={sha}\n"
            res.raw_paths.append(
                archive_raw("bea", fname.replace(".txt", "-extract.csv"), (header + extract).encode())
            )
            res.observations += obs
            store.cache_put(url, r.headers.get("etag"), lm, sha)
            res.notes.append(f"{fname}: Last-Modified {lm}")
    res.not_modified = not res.observations
    res.source_published_at = max(published) if published else None
    return res
