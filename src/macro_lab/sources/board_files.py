"""Shared download helpers for Federal Reserve Board files that are not part of `board_release.RELEASES`.

Used by the household-finance adapters (`board_housedebt`, `board_z1`, `board_dfa`). Same conventions as
`board_release.fetch_release`: conditional GET (ETag / Last-Modified) once history is stored, the cache entry is
written only after the payload parsed, and an extract of what we kept (with the payload's SHA-256 and the server's
Last-Modified) is archived under `data/raw/<source>/`, because the Board overwrites these files in place.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import datetime
from email.utils import parsedate_to_datetime

import httpx

from macro_lab.http import SourceError, request
from macro_lab.store import Obs, Store, archive_raw


def conditional_get(
    c: httpx.Client, store: Store, url: str, keys: Iterable[str], backfill: bool
) -> httpx.Response | None:
    """GET `url`; None if the server answers 304 Not Modified. Unconditional until every key has history."""
    cached = store.cache_get(url)
    have_history = all(not store.series(k).empty for k in keys)
    headers = {}
    if cached and have_history and not backfill:
        if cached["etag"]:
            headers["If-None-Match"] = cached["etag"]
        if cached["last_modified"]:
            headers["If-Modified-Since"] = cached["last_modified"]
    r = request(c, "GET", url, headers=headers)
    if r.status_code == 304:
        return None
    if r.status_code != 200:
        raise SourceError(f"{url}: HTTP {r.status_code}")
    return r


def record_download(
    store: Store, source: str, name: str, url: str, r: httpx.Response, obs: list[Obs]
) -> tuple[str, datetime | None]:
    """Archive our extract, remember ETag/Last-Modified, and return (raw path, Last-Modified as naive UTC)."""
    sha = hashlib.sha256(r.content).hexdigest()
    lm = r.headers.get("last-modified")
    header = f"# source={url} last_modified={lm} etag={r.headers.get('etag')} sha256={sha}\n"
    extract = "\n".join(f"{o.series_key},{o.period},{o.value}" for o in obs)
    raw = archive_raw(source, f"{name}-extract.csv", (header + extract).encode())
    store.cache_put(url, r.headers.get("etag"), lm, sha)
    published = parsedate_to_datetime(lm).replace(tzinfo=None) if lm else None
    return raw, published


def split_series_id(sid: str, prefixes: Iterable[str], key: str) -> tuple[str, str]:
    """`PREFIX:rest` -> (PREFIX, rest); an unknown prefix is a registry error, not a silent skip."""
    prefix, sep, rest = sid.partition(":")
    if not sep or prefix not in set(prefixes):
        raise SourceError(f"{key}: source_series_id {sid!r} must start with one of {sorted(prefixes)}")
    return prefix, rest
