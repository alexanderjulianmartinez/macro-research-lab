"""Eurostat dissemination API (SDMX 2.1 REST, SDMX-CSV): euro area real GDP, unemployment rate, industrial production.

Terms (Eurostat copyright notice, https://ec.europa.eu/eurostat/web/main/help/copyright-notice, verified 2026-12-18
and 2026-12-19; Commission Decision of 12 December 2011 on the reuse of Commission documents): Eurostat data may be
reused for commercial or non-commercial purposes "provided you acknowledge the source and indicate any changes you
have made". Exceptions (third-party data; data on non-EU/EFTA/candidate countries not for commercial reuse) do not
apply to the euro area aggregates used here. No key, registration or personal details; no published rate limit
was found. Attribution: "Source: Eurostat." Our derived growth rates are changes and are labelled as ours.

Endpoint: https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/{dataset}/{key}?format=SDMX-CSV. Each row
carries the full series key as separate dimension columns (between `LAST UPDATE` and `TIME_PERIOD`); they are
checked against the requested key on every row, so a unit, adjustment or geography change can't slip in. Each
row also carries the dataset's `LAST UPDATE` (dd/mm/yy HH:MM:SS, Luxembourg local time). It is a dataset update
time, not a per-observation release time; it is reported as `source_published_at` only when the run fetched a
single distinct timestamp (otherwise unknown). OBS_FLAG letters are decoded into the footnote.

Euro area composition: `EA21` (fixed composition, the 21 members since Bulgaria joined on 1 Jan 2026) for all three
series so country coverage is consistent across them and across history. Note `une_rt_m` no longer accepts `EA20`
(verified 2026-12-19), and the ECB HICP series use `U2` (changing composition).

`fetch` writes only the keys below that the registry assigns to the "eurostat" source, so it is inert until the
registry is changed.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, archive_raw

API = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/"
SOURCE_VALUE = "eurostat"  # registry Source enum value this adapter serves
_LUX = ZoneInfo("Europe/Luxembourg")

# Eurostat code list ESTAT/OBS_FLAG (single letters; combinations such as "bep" are decoded letter by letter).
# Read from .../sdmx/2.1/codelist/ESTAT/OBS_FLAG on 2026-12-19.
FLAGS = {
    "b": "break in time series",
    "c": "confidential",
    "d": "definition differs (see metadata)",
    "e": "estimated",
    "f": "forecast",
    "i": "value imputed by Eurostat or other receiving agencies",
    "m": "missing value; data cannot exist",
    "n": "not significant",
    "p": "provisional",
    "r": "revised",
    "s": "Eurostat estimate",
    "u": "low reliability",
    "z": "not applicable",
}


@dataclass(frozen=True)
class Series:
    key: str  # our registry key
    dataset: str  # Eurostat dataset code, e.g. namq_10_gdp
    sdmx_key: str  # dot-separated dimension values in DSD order (excluding TIME_PERIOD)

    @property
    def full_key(self) -> str:
        return f"{self.dataset}/{self.sdmx_key}"


SERIES = [
    # Real GDP, chain-linked volumes index 2020=100, seasonally and calendar adjusted.
    Series("EA_GDP_REAL", "namq_10_gdp", "Q.CLV_I20.SCA.B1GQ.EA21"),
    # Unemployment rate, % of active population, total, ages 15-74 (TOTAL), seasonally adjusted.
    Series("EA_UNRATE", "une_rt_m", "M.SA.TOTAL.PC_ACT.T.EA21"),
    # Industrial production (B-D: mining, manufacturing, energy; excl. construction), volume index 2021=100, SCA.
    Series("EA_IP", "sts_inpr_m", "M.PRD.B-D.SCA.I21.EA21"),
]
BY_KEY = {s.key: s for s in SERIES}


def parse_period(p: str) -> date:
    p = p.strip()
    if len(p) == 7 and p[5] == "Q":
        return date(int(p[:4]), 3 * int(p[6]) - 2, 1)
    if len(p) == 7 and p[4] == "-":
        return date(int(p[:4]), int(p[5:7]), 1)
    raise SourceError(f"Eurostat: unrecognised TIME_PERIOD {p!r}")


def decode_flag(flag: str) -> str | None:
    flag = flag.strip()
    if not flag:
        return None
    unknown = [c for c in flag if c not in FLAGS]
    if unknown:
        raise SourceError(f"Eurostat: unknown OBS_FLAG {flag!r}")
    return f"OBS_FLAG={flag} ({', '.join(FLAGS[c] for c in flag)})"


def parse_last_update(s: str) -> datetime:
    """`LAST UPDATE` "18/12/26 11:00:00" (Luxembourg local time) -> naive UTC."""
    local = datetime.strptime(s.strip(), "%d/%m/%y %H:%M:%S").replace(tzinfo=_LUX)
    return local.astimezone(UTC).replace(tzinfo=None)


def parse_csv(text: str, spec: Series) -> tuple[list[Obs], datetime | None]:
    """Parse one series' SDMX-CSV payload; returns observations (sorted by period) and the LAST UPDATE time."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header or "TIME_PERIOD" not in header or "LAST UPDATE" not in header:
        raise SourceError(f"Eurostat {spec.full_key}: not an SDMX-CSV payload ({text[:120]!r})")
    lu, tp = header.index("LAST UPDATE"), header.index("TIME_PERIOD")
    ov, fl = header.index("OBS_VALUE"), header.index("OBS_FLAG")
    expected = spec.sdmx_key.split(".")
    if len(header[lu + 1 : tp]) != len(expected):
        raise SourceError(f"Eurostat {spec.full_key}: dimensions changed to {header[lu + 1 : tp]}")
    out: list[Obs] = []
    updates: set[str] = set()
    for row in reader:
        if not row:
            continue
        if row[lu + 1 : tp] != expected:
            raise SourceError(f"Eurostat: expected series {spec.sdmx_key}, got {'.'.join(row[lu + 1 : tp])}")
        updates.add(row[lu])
        note = decode_flag(row[fl])
        raw = row[ov].strip()
        period = parse_period(row[tp])
        if not raw:
            if out:  # a gap inside the series is kept as NULL; leading blanks are not observations
                out.append(Obs(spec.key, period, None, note or "no value"))
            continue
        out.append(Obs(spec.key, period, float(raw), note))
    out.sort(key=lambda o: o.period)
    while out and out[0].value is None:
        out.pop(0)
    if not out:
        raise SourceError(f"Eurostat {spec.full_key}: no observations with values")
    published = parse_last_update(next(iter(updates))) if len(updates) == 1 else None
    return out, published


def series_url(spec: Series) -> str:
    return f"{API}{spec.full_key}?format=SDMX-CSV"


def fetch_series(keys: list[str]) -> FetchResult:
    """Full history each time: the three series are small (128 / 323 / 430 rows)."""
    res = FetchResult()
    published: set[datetime] = set()
    with client() as c:
        for k in keys:
            spec = BY_KEY[k]
            try:
                r = request(c, "GET", series_url(spec))
                if r.status_code != 200:
                    raise SourceError(f"Eurostat {spec.full_key}: HTTP {r.status_code} {r.text[:200]!r}")
                res.raw_paths.append(archive_raw("eurostat", f"{spec.key.lower()}.csv", r.content))
                obs, pub = parse_csv(r.text, spec)
            except SourceError as e:
                res.errors.append(str(e))
                continue
            res.observations += obs
            if pub:
                published.add(pub)
            res.notes.append(f"{k} {len(obs)} obs (LAST UPDATE {pub or 'mixed/unknown'} UTC)")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    # One run writes one source_published_at; only an unambiguous single dataset update time is used.
    res.source_published_at = next(iter(published)) if len(published) == 1 else None
    return res


def fetch(store=None, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["eurostat: no Eurostat indicators registered"])
    return fetch_series(keys)
