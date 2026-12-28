"""Ministry of Finance Japan: JGB constant-maturity yields (2-year and 10-year).

Terms (MOF "Notice on Copyright and Other Related Matters Regarding this Website",
https://www.mof.go.jp/english/about_mof/notice/index.html, verified 2026-12-18 and 2026-12-19): "The copyright for
information posted or published on this website ... belongs to the Ministry of Finance unless otherwise
provided, and Public Data License (Version 1.0; PDL 1.0) ... applies unless any rights are indicated." PDL 1.0
allows use including commercial use with source citation, and a statement when content is edited. The JGB page
footer only says "Copyright (c) Ministry of Finance Japan. All Rights Reserved." (minor ambiguity; the site notice's
licence governs). Attribution: "Source: Ministry of Finance Japan, Interest Rate (JGB constant-maturity yields)
(https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm)." No key or registration.

Files (verified 2026-12-19):
- current month: https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv (Shift_JIS; the
  last lines are a blank row and a note) - refreshed each Tokyo business morning (~08:30 JST) with the previous day.
- history: .../interest_rate/historical/jgbcme_all.csv (UTF-8, from 1974-09-24, ~1.2 MB) - up to the end of the
  previous month.
The history file is fetched on first run/backfill and during the first 7 days of each month (so the last days of
the previous month are picked up after the current-month file rolls over); otherwise only the small current file.
"-" means no yield was published for that tenor/date: skipped before a series starts, stored as NULL inside it.

`fetch` writes only the keys below that the registry assigns to the "mof_japan" source (inert until registered).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

BASE = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/"
CURRENT_URL = BASE + "jgbcme.csv"
HISTORY_URL = BASE + "historical/jgbcme_all.csv"
SOURCE_VALUE = "mof_japan"  # registry Source enum value this adapter serves
HISTORY_DAYS_OF_MONTH = 7
NO_VALUE = "'-' in source: no yield published for this date"


@dataclass(frozen=True)
class Series:
    key: str
    column: str  # header label in the CSV


SERIES = [Series("JP_GOV_2Y", "2Y"), Series("JP_GOV_10Y", "10Y")]
BY_KEY = {s.key: s for s in SERIES}


def decode(content: bytes) -> str:
    """The history file is UTF-8; the current-month file is Shift_JIS (cp932) because of its trailing note."""
    for enc in ("utf-8-sig", "cp932"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    raise SourceError("MOF JGB: undecodable CSV")


def parse_csv(text: str, specs: list[Series]) -> dict[str, list[Obs]]:
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 3:
        raise SourceError("MOF JGB: payload too short")
    title, header = rows[0], [h.strip() for h in rows[1]]
    if (
        not title
        or not title[0].startswith("Interest Rate")
        or "(Unit : %)" not in [t.strip() for t in title]
    ):
        raise SourceError(
            f"MOF JGB: unexpected title row {title[:3]}... (expected 'Interest Rate' and '(Unit : %)')"
        )
    if not header or header[0] != "Date":
        raise SourceError(f"MOF JGB: unexpected header {header[:5]}")
    out: dict[str, list[Obs]] = {}
    for spec in specs:
        if spec.column not in header:
            raise SourceError(f"MOF JGB: column {spec.column!r} missing from header {header}")
        col = header.index(spec.column)
        obs: list[Obs] = []
        for r in rows[2:]:
            if not r or not r[0].strip():
                continue  # blank separator row
            try:
                d = datetime.strptime(r[0].strip(), "%Y/%m/%d").date()
            except ValueError:
                continue  # trailing note row
            raw = r[col].strip() if col < len(r) else ""
            if raw in ("-", ""):
                if obs:
                    obs.append(Obs(spec.key, d, None, NO_VALUE))
                continue
            try:
                obs.append(Obs(spec.key, d, float(raw)))
            except ValueError as e:
                raise SourceError(f"MOF JGB {spec.column}: bad value {raw!r} on {d}") from e
        while obs and obs[-1].value is None:
            obs.pop()  # never end a series on a placeholder
        out[spec.key] = obs
    return out


def merge(history: dict[str, list[Obs]], current: dict[str, list[Obs]]) -> dict[str, list[Obs]]:
    """Combine both files; the current-month file wins on (unexpected) overlapping dates."""
    out: dict[str, list[Obs]] = {}
    for key in set(history) | set(current):
        by_date = {o.period: o for o in history.get(key, [])}
        by_date.update({o.period: o for o in current.get(key, [])})
        out[key] = [by_date[d] for d in sorted(by_date)]
    return out


def need_history(store: Store | None, keys: list[str], backfill: bool, today: date | None = None) -> bool:
    today = today or date.today()
    if backfill or store is None or any(store.series(k).empty for k in keys):
        return True
    return today.day <= HISTORY_DAYS_OF_MONTH


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    specs = [BY_KEY[k] for k in keys]
    parts: list[dict[str, list[Obs]]] = []
    published = []
    urls = ([HISTORY_URL] if need_history(store, keys, backfill) else []) + [CURRENT_URL]
    with client() as c:
        for url in urls:
            name = url.rsplit("/", 1)[-1]
            try:
                r = request(c, "GET", url)
                if r.status_code != 200:
                    raise SourceError(f"MOF JGB {name}: HTTP {r.status_code}")
                res.raw_paths.append(archive_raw(SOURCE_VALUE, name, r.content))
                parts.append(parse_csv(decode(r.content), specs))
                lm = r.headers.get("last-modified")
                if lm:
                    published.append(parsedate_to_datetime(lm).replace(tzinfo=None))
                res.notes.append(f"{name}: Last-Modified {lm}")
            except SourceError as e:
                res.errors.append(str(e))
    merged = merge(parts[0], parts[1]) if len(parts) == 2 else (parts[0] if parts else {})
    for k in keys:
        obs = merged.get(k, [])
        if not any(o.value is not None for o in obs):
            res.errors.append(f"MOF JGB {k}: no observations with values")
            continue
        res.observations += obs
        res.notes.append(f"{k} {len(obs)} obs (latest {obs[-1].period})")
    res.source_published_at = max(published) if published and res.observations else None
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["mof_japan: no MOF Japan indicators registered"])
    return fetch_series(keys, store, backfill)
