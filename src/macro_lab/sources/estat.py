"""Japan official statistics via e-Stat keyless file downloads: CPI and Labour Force Survey (Statistics Bureau,
MIC) and Indices of Industrial Production (METI).

Access: e-Stat's *file download* links (https://www.e-stat.go.jp/stat-search/file-download?statInfId=...), the
same files the public "Statistical tables" pages offer. No key, account or personal details. The e-Stat **API is
NOT used**: it requires registering an e-Stat account ("Registration on e-Stat must be required for utilizing API
functions", https://www.e-stat.go.jp/api/en), which this project does not do. The time-series files below keep
their statInfId when updated (verified 2026-12-19: e.g. the 2020-base CPI files created in 2021, ids 0000321038xx,
and LFS ids 0000318313xx, were updated in place through 2026-12). A base revision (e.g. CPI 2030 base, IIP 2025
base) publishes new ids; the file name / title checks then fail loudly and the ids must be updated here.

Terms (verified 2026-12-19):
- e-Stat Terms of Use (https://www.e-stat.go.jp/en/terms-of-use, established 2016-01-29, Government of Japan
  Standard Terms of Use 2.0, CC BY 4.0-compatible): Content "may be freely used, copied, publicly transmitted,
  translated or otherwise modified" ... "Commercial use of Content is also permitted." "numerical data and data in
  Simple tables, graphs, and so forth are not subject to copyright". Users "must cite the source", e.g. "Source:
  Portal Site of Official Statistics of Japan website (https://www.e-stat.go.jp/)" / "Source: XX Survey (Ministry
  A)"; edited content needs a statement that it was edited.
- Statistics Bureau Terms of Use (https://www.stat.go.jp/english/info/riyou.htm, established 2025-03-07; PDL 1.0):
  "Commercial use of Content is also permitted"; citation "Source: Statistics Bureau, Ministry of Internal Affairs
  and Communications website (URL of the relevant page)".
- METI's own website (www.meti.go.jp) answers HTTP 403 to our generic client (and to the web tool), so its terms
  page could not be read; the IIP files are taken from e-Stat under the e-Stat terms above. Not circumvented.
Attribution: "Source: Consumer Price Index and Labour Force Survey (Statistics Bureau, Ministry of Internal
Affairs and Communications); Indices of Industrial Production (Ministry of Economy, Trade and Industry); obtained
from the Portal Site of Official Statistics of Japan website (https://www.e-stat.go.jp/). Derived growth rates are
our calculations."

Files carry no publication timestamp (e-Stat shows an update *date* only), so `source_published_at` stays unknown.
Each run downloads 4 files (~0.6 MB in total).

`fetch` writes only the keys below that the registry assigns to the "estat" source (inert until registered).
"""

from __future__ import annotations

import csv
import io
import re
import warnings
from dataclasses import dataclass
from datetime import date
from urllib.parse import unquote

from macro_lab.http import SourceError, client, request
from macro_lab.registry import INDICATORS
from macro_lab.sources import FetchResult
from macro_lab.store import Obs, Store, archive_raw

DOWNLOAD = "https://www.e-stat.go.jp/stat-search/file-download?statInfId={id}&fileKind={kind}"
SOURCE_VALUE = "estat"  # registry Source enum value this adapter serves


@dataclass(frozen=True)
class File:
    stat_inf_id: str
    kind: int  # e-Stat fileKind: 1 = CSV, 0 = Excel
    filename: str  # expected Content-Disposition file name (encodes the index base)
    parser: str  # "cpi" | "lfs" | "iip"
    label: str


FILES = {
    "cpi_sa": File(
        "000040482947", 1, "zmi2025c.csv", "cpi", "CPI 2025-base, Japan, seasonally adjusted (Jan 2010-)"
    ),
    "cpi_yoy": File(
        "000040482953", 1, "zmy2025s.csv", "cpi", "CPI 2025-base, Japan, subgroup y/y % (Jan 1971-)"
    ),
    "lfs": File(
        "000031831358", 0, "lt01-a10.xlsx", "lfs", "LFS historical data 1 a-1, major items (Jan 1953-)"
    ),
    "iip": File(
        "000040172363", 0, "b2020_gsm1j.xlsx", "iip", "IIP 2020-base, by industry, monthly, SA (Jan 2018-)"
    ),
}


@dataclass(frozen=True)
class Series:
    key: str
    file: str  # key into FILES
    code: str  # CPI group code / LFS column label / IIP item number
    name: str  # expected English (CPI) or Japanese (IIP) label in the file

    @property
    def sid(self) -> str:
        return f"{FILES[self.file].stat_inf_id}:{self.code}"


SERIES = [
    Series("JP_CPI", "cpi_sa", "0901", "All items, seasonally adjusted"),
    Series("JP_CPI_CORE", "cpi_sa", "0902", "All items, less fresh food, seasonally adjusted"),
    Series("JP_CPI_XFE", "cpi_sa", "0906", "All items, less fresh food and energy, seasonally adjusted"),
    Series("JP_CPI_YOY", "cpi_yoy", "0001", "All items"),
    Series("JP_CPI_CORE_YOY", "cpi_yoy", "0161", "All items, less fresh food"),
    Series("JP_UNRATE", "lfs", "unemployment_rate_both_sexes_sa", "Unemployment rate"),
    Series("JP_IP", "iip", "1000000000", "鉱工業"),
]
BY_KEY = {s.key: s for s in SERIES}


def content_filename(disposition: str | None) -> str:
    """`attachment; filename*=UTF-8''zmi2025c.csv` -> `zmi2025c.csv` ("" if absent)."""
    if not disposition:
        return ""
    m = re.search(r"filename\*=UTF-8''([^;]+)", disposition, re.I) or re.search(
        r'filename="?([^";]+)', disposition
    )
    return unquote(m.group(1).strip()) if m else ""


def _num(x) -> float | None:
    if isinstance(x, bool):
        return None
    if isinstance(x, int | float):
        return float(x)
    try:
        return float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _finish(key: str, obs: list[Obs], what: str) -> list[Obs]:
    while obs and obs[-1].value is None:
        obs.pop()  # placeholders for months not yet published
    if not any(o.value is not None for o in obs):
        raise SourceError(f"e-Stat {what}: no observations with values for {key}")
    periods = [o.period for o in obs]
    if len(set(periods)) != len(periods) or periods != sorted(periods):
        raise SourceError(f"e-Stat {what}: periods for {key} are duplicated or out of order")
    return obs


# ---------------------------------------------------------------- CPI (Statistics Bureau CSV, Shift_JIS)
def parse_cpi(text: str, specs: list[Series]) -> dict[str, list[Obs]]:
    rows = list(csv.reader(io.StringIO(text)))
    if (
        len(rows) < 7
        or not rows[1]
        or rows[1][0] != "Group/Item"
        or not rows[2][0].endswith("(Group/Item code)")
    ):
        raise SourceError(
            "e-Stat CPI: unexpected header layout (expected Group/Item and Group/Item code rows)"
        )
    names, codes = rows[1], [c.strip() for c in rows[2]]
    out: dict[str, list[Obs]] = {}
    for s in specs:
        if s.code not in codes:
            raise SourceError(f"e-Stat CPI: group code {s.code} missing")
        col = codes.index(s.code)
        if names[col].strip() != s.name:
            raise SourceError(f"e-Stat CPI: code {s.code} is now {names[col]!r} (expected {s.name!r})")
        obs: list[Obs] = []
        for r in rows[3:]:
            if not r or not re.fullmatch(r"\d{6}", r[0].strip()):
                continue  # serial-number / weight rows and any trailing notes
            p = r[0].strip()
            period = date(int(p[:4]), int(p[4:]), 1)
            raw = r[col].strip() if col < len(r) else ""
            v = _num(raw)
            if v is None:
                if obs:
                    obs.append(
                        Obs(
                            s.key,
                            period,
                            None,
                            f"no value in source ({raw!r})" if raw else "no value in source",
                        )
                    )
                continue
            obs.append(Obs(s.key, period, v))
        out[s.key] = _finish(s.key, obs, "CPI")
    return out


# ---------------------------------------------------------------- LFS (Statistics Bureau Excel)
_ERA = {"昭和": 1925, "平成": 1988, "令和": 2018}
LFS_SHEET = "季節調整値"  # "Seasonally adjusted series"


def _era_year(x) -> int | None:
    if isinstance(x, int) and 1900 < x < 2200:
        return x
    m = re.fullmatch(r"\s*(昭和|平成|令和)\s*(\d+|元)\s*年\s*", str(x or ""))
    if not m:
        return None
    return _ERA[m.group(1)] + (1 if m.group(2) == "元" else int(m.group(2)))


def _lfs_note(period: date, flag) -> str | None:
    notes = []
    if str(flag or "").strip() == "*":
        notes.append("Excludes Okinawa-ken (covered by the survey from July 1972)")
    if date(1953, 1, 1) <= period <= date(1953, 3, 1):
        notes.append("Affected by the 1952-53 sampling frame revision (shown in parentheses by the source)")
    if date(2011, 3, 1) <= period <= date(2011, 8, 1):
        notes.append("Supplementary estimate (Great East Japan Earthquake; whole-Japan figures missing)")
    return "; ".join(notes) or None


def parse_lfs_rows(rows: list[tuple], spec: Series) -> list[Obs]:
    """Rows of the 'Seasonally adjusted series' sheet of LFS historical data table 1 a-1."""
    head = rows[:12]
    if not any("Seasonally adjusted series" in str(c) for r in head for c in r if c):
        raise SourceError("e-Stat LFS: sheet is not the 'Seasonally adjusted series'")
    col = hdr = None
    for i, r in enumerate(head):
        for j, c in enumerate(r):
            if str(c or "").startswith("Unemployment rate"):
                col, hdr = j, i
    if col is None:
        raise SourceError("e-Stat LFS: 'Unemployment rate' column not found")
    if not any(
        str(rows[k][col] or "").strip() == "Both sexes" for k in range(hdr + 1, min(hdr + 3, len(rows)))
    ):
        raise SourceError("e-Stat LFS: unemployment-rate column is not 'Both sexes'")
    obs: list[Obs] = []
    year: int | None = None
    prev: date | None = None
    for r in rows[hdr + 1 :]:
        if len(r) <= col:
            continue
        m = re.fullmatch(r"\s*(\d{1,2})月\s*", str(r[1] or ""))
        if not m:
            continue
        month = int(m.group(1))
        y = _era_year(r[0])
        if y is not None:
            year = y
        elif month == 1 and year is not None:
            year += 1
        if year is None:
            raise SourceError(f"e-Stat LFS: cannot determine the year of row {r[:3]}")
        period = date(year, month, 1)
        if prev is not None and (period.year * 12 + period.month) - (prev.year * 12 + prev.month) != 1:
            raise SourceError(f"e-Stat LFS: months not consecutive ({prev} -> {period})")
        prev = period
        v = _num(r[col])
        note = _lfs_note(period, r[3] if len(r) > 3 else None)
        if v is None:
            if obs:
                obs.append(Obs(spec.key, period, None, note or "no value in source"))
            continue
        obs.append(Obs(spec.key, period, v, note))
    return _finish(spec.key, obs, "LFS")


# ---------------------------------------------------------------- IIP (METI Excel)
IIP_SHEET = "生産"  # production


def parse_iip_rows(rows: list[tuple], spec: Series) -> list[Obs]:
    """Rows of the 'production' sheet of METI's 2020-base monthly seasonally adjusted IIP by industry."""
    title = str(rows[0][0] if rows and rows[0] else "")
    if "季節調整済指数" not in title or "月次" not in title or "2020＝100" not in title:
        raise SourceError(
            f"e-Stat IIP: unexpected sheet title {title!r} (expected monthly SA index, 2020=100)"
        )
    hdr = next((i for i, r in enumerate(rows[:10]) if r and str(r[0] or "").strip() == "品目番号"), None)
    if hdr is None:
        raise SourceError("e-Stat IIP: header row (品目番号) not found")
    periods: list[tuple[int, date, bool]] = []
    for j, c in enumerate(rows[hdr]):
        m = re.fullmatch(r"\s*(P?)\s*(\d{4})(\d{2})\s*", str(c or ""))
        if m:
            periods.append((j, date(int(m.group(2)), int(m.group(3)), 1), bool(m.group(1))))
    if not periods:
        raise SourceError("e-Stat IIP: no YYYYMM period columns found")
    row = next((r for r in rows[hdr + 1 :] if r and str(r[0] or "").strip() == spec.code), None)
    if row is None:
        raise SourceError(f"e-Stat IIP: item {spec.code} not found")
    if str(row[1] or "").strip() != spec.name:
        raise SourceError(f"e-Stat IIP: item {spec.code} is now {row[1]!r} (expected {spec.name!r})")
    obs: list[Obs] = []
    for j, period, prelim in periods:
        raw = row[j] if j < len(row) else None
        v = _num(raw)
        note = "Preliminary (P)" if prelim else None
        if v is None:
            if obs and raw not in (None, ""):
                obs.append(Obs(spec.key, period, None, f"no value in source ({str(raw).strip()!r})"))
            elif obs:
                obs.append(Obs(spec.key, period, None, "no value in source"))
            continue
        obs.append(Obs(spec.key, period, v, note))
    return _finish(spec.key, obs, "IIP")


def _sheet_rows(content: bytes, sheet: str) -> list[tuple]:
    import openpyxl  # project dependency; imported lazily (only the Excel files need it)

    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Cannot parse header or footer", category=UserWarning)
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - any parse failure means we refuse the file
        raise SourceError(f"e-Stat: not a readable xlsx workbook ({e})") from e
    try:
        if sheet not in wb.sheetnames:
            raise SourceError(f"e-Stat: sheet {sheet!r} missing (sheets: {wb.sheetnames})")
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Cannot parse header or footer", category=UserWarning)
            return list(wb[sheet].iter_rows(values_only=True))
    finally:
        wb.close()


def parse_file(file_key: str, content: bytes, filename: str, specs: list[Series]) -> dict[str, list[Obs]]:
    f = FILES[file_key]
    if filename != f.filename:
        raise SourceError(
            f"e-Stat {f.stat_inf_id}: file is {filename!r}, expected {f.filename!r} (base revision or id change?)"
        )
    if f.parser == "cpi":
        try:
            text = content.decode("cp932")
        except UnicodeDecodeError:
            text = content.decode("utf-8-sig")
        return parse_cpi(text, specs)
    if f.parser == "lfs":
        rows = _sheet_rows(content, LFS_SHEET)
        return {s.key: parse_lfs_rows(rows, s) for s in specs}
    if f.parser == "iip":
        rows = _sheet_rows(content, IIP_SHEET)
        return {s.key: parse_iip_rows(rows, s) for s in specs}
    raise SourceError(f"e-Stat: unknown parser {f.parser}")


def fetch_series(keys: list[str], store: Store | None = None, backfill: bool = False) -> FetchResult:
    """Every file is a full history (small), so store/backfill do not change what is requested."""
    res = FetchResult()
    by_file: dict[str, list[Series]] = {}
    for k in keys:
        by_file.setdefault(BY_KEY[k].file, []).append(BY_KEY[k])
    with client() as c:
        for fk, specs in by_file.items():
            f = FILES[fk]
            try:
                r = request(c, "GET", DOWNLOAD.format(id=f.stat_inf_id, kind=f.kind))
                if r.status_code != 200:
                    raise SourceError(f"e-Stat {f.stat_inf_id}: HTTP {r.status_code}")
                name = content_filename(r.headers.get("content-disposition"))
                res.raw_paths.append(
                    archive_raw(SOURCE_VALUE, f"{f.stat_inf_id}-{name or 'file'}", r.content)
                )
                parsed = parse_file(fk, r.content, name, specs)
            except SourceError as e:
                res.errors.append(f"{str(e)} [{', '.join(s.key for s in specs)}]")
                continue
            for k, obs in parsed.items():
                res.observations += obs
                res.notes.append(f"{k} {len(obs)} obs (latest {obs[-1].period}) from {name}")
    if res.errors and not res.observations:
        raise SourceError("; ".join(res.errors))
    return res


def fetch(store: Store, backfill: bool = False) -> FetchResult:
    keys = [i.key for i in INDICATORS if i.source.value == SOURCE_VALUE and i.key in BY_KEY]
    if not keys:
        return FetchResult(notes=["estat: no e-Stat indicators registered"])
    return fetch_series(keys, store, backfill)
