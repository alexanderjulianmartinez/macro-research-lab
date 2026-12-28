"""Bank of Japan Time-Series Data Search API: uncollateralized overnight call rate and USD/JPY.

Terms. BoJ copyright page (https://www.boj.or.jp/en/about/copyright.htm, verified 2026-12-18; no date shown): "The
information included in the site may be copied or reproduced with the exceptions below"; the exceptions include
"The copying or reproduction of the content for commercial purposes" (permission needed). "When copying or
reproducing, the source, the Bank of Japan, should be explicitly credited." Contents "may not be altered or erased
without the prior permission of the Bank" (we store values unaltered; derived measures are labelled as ours).
API notice (https://www.stat-search.boj.or.jp/info/api_notice_en.pdf, verified 2026-12-18): a user who
*releases a service* using the API should notify the BoJ Research and Statistics Department and show the credit
"This service uses the API provided by the "Bank of Japan Time-Series Data Search." The Bank of Japan does not
guarantee the content of the service." "Excessive access frequency" is prohibited. This personal research tool is
not a released service; publishing anything built on it would need that notification (a user decision), and
commercial use needs BoJ permission. No key, registration or personal details are needed.

Limits (API manual, https://www.stat-search.boj.or.jp/info/api_manual_en.pdf): 250 series and 60,000 data points
per request, `NEXTPOSITION` pager. The adapter makes one GET per series (series live in different databases).

POLICY RATE: the BoJ API has no series for the policy-rate guideline (target for the call rate); FM01/IR01-IR03
metadata were checked. `JP_CALL_RATE` is the *effective* overnight call rate (the market rate the BoJ steers),
a documented proxy comparable to EFFR, not the target. IR01 "basic loan rate" is not the policy rate either.

Daily series come with null values on weekends and Tokyo holidays; those are not observations. `LAST_UPDATE` is
a date only, so `source_published_at` stays unknown.

`fetch` writes only the keys below that the registry assigns to the "boj" source (inert until registered).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

API = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
SOURCE_VALUE = "boj"  # registry Source enum value this adapter serves
DAILY_LOOKBACK_DAYS = 400


@dataclass(frozen=True)
class Series:
    key: str
    db: str  # BoJ database name
    code: str  # series code within the database
    unit: str  # expected UNIT
    frequency: str  # expected FREQUENCY

    @property
    def sid(self) -> str:
        return f"{self.db}'{self.code}"  # the BoJ's own notation, e.g. FM01'STRDCLUCON


SERIES = [
    Series("JP_CALL_RATE", "FM01", "STRDCLUCON", "percent per annum", "DAILY"),  # from 1998-01-05
    Series(
        "USDJPY", "FM08", "FXERD04", "Yen per U.S. Dollar", "DAILY"
    ),  # 17:00 JST Tokyo market, from 1998-01-05
]
BY_KEY = {s.key: s for s in SERIES}


def series_url(spec: Series, start: date | None = None) -> str:
    url = f"{API}?format=json&lang=en&db={spec.db}&code={spec.code}"
    return f"{url}&startDate={start:%Y%m}" if start else url


def parse_json(text: str, spec: Series) -> tuple[list[Obs], str | None]:
    """Parse one getDataCode JSON payload -> (observations, LAST_UPDATE)."""
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        raise SourceError(f"BoJ {spec.sid}: not JSON ({e})") from e
    if doc.get("STATUS") != 200:
        raise SourceError(
            f"BoJ {spec.sid}: API status {doc.get('STATUS')} {doc.get('MESSAGEID')} {doc.get('MESSAGE')}"
        )
    if doc.get("NEXTPOSITION"):
        raise SourceError(
            f"BoJ {spec.sid}: paged response (NEXTPOSITION={doc['NEXTPOSITION']}); narrow the request"
        )
    rows = [r for r in doc.get("RESULTSET") or [] if r.get("SERIES_CODE") == spec.code]
    if len(rows) != 1:
        raise SourceError(f"BoJ {spec.sid}: expected one result set, got {len(rows)}")
    rs = rows[0]
    if rs.get("UNIT") != spec.unit or rs.get("FREQUENCY") != spec.frequency:
        raise SourceError(
            f"BoJ {spec.sid}: unit/frequency changed to {rs.get('UNIT')!r}/{rs.get('FREQUENCY')!r} "
            f"(expected {spec.unit!r}/{spec.frequency!r})"
        )
    vals = rs.get("VALUES") or {}
    dates, values = vals.get("SURVEY_DATES") or [], vals.get("VALUES") or []
    if len(dates) != len(values):
        raise SourceError(f"BoJ {spec.sid}: {len(dates)} dates but {len(values)} values")
    out: list[Obs] = []
    for d, v in zip(dates, values, strict=True):
        if v is None or v == "":
            continue  # weekend / Tokyo holiday
        try:
            out.append(Obs(spec.key, datetime.strptime(str(d), "%Y%m%d").date(), float(v)))
        except ValueError as e:
            raise SourceError(f"BoJ {spec.sid}: bad observation {d}={v!r}") from e
    if not out:
        raise SourceError(f"BoJ {spec.sid}: no observations with values")
    if len({o.period for o in out}) != len(out):
        raise SourceError(f"BoJ {spec.sid}: duplicate dates")
    lu = rs.get("LAST_UPDATE")
    return sorted(out, key=lambda o: o.period), (str(lu) if lu else None)


def _start(store: Store | None, spec: Series, backfill: bool) -> date | None:
    if backfill or store is None or store.series(spec.key).empty:
        return None
    return date.today() - timedelta(days=DAILY_LOOKBACK_DAYS)


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    res = FetchResult()
    with client() as c:
        for k in keys:
            spec = BY_KEY[k]
            try:
                r = request(c, "GET", series_url(spec, _start(store, spec, backfill)))
                if r.status_code != 200:
                    raise SourceError(f"BoJ {spec.sid}: HTTP {r.status_code}")
                res.raw_paths.append(archive_raw(SOURCE_VALUE, f"{spec.key.lower()}.json", r.content))
                obs, last_update = parse_json(r.text, spec)
            except SourceError as e:
                res.errors.append(str(e))
                continue
            res.observations += obs
            res.notes.append(f"{k} {len(obs)} obs (latest {obs[-1].period}; BoJ LAST_UPDATE {last_update})")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["boj: no Bank of Japan indicators registered"])
    return fetch_series(keys, store, backfill)
