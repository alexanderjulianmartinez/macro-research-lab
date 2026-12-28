"""Shared HTTP client: generic user agent, timeouts, bounded retries on transient failures."""

from __future__ import annotations

import time

import httpx

from macro_lab import config


class SourceError(RuntimeError):
    """A source could not be read or returned something we refuse to ingest."""


def client(timeout: float = 60.0) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": config.USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    )


def request(c: httpx.Client, method: str, url: str, attempts: int = 3, **kw) -> httpx.Response:
    last: Exception | None = None
    for i in range(attempts):
        try:
            r = c.request(method, url, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
            return r
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            last = e
            time.sleep(2 * (i + 1))
    raise SourceError(f"{method} {url} failed after {attempts} attempts: {last}")
