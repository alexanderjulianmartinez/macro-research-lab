"""BEA Data Archive (apps.bea.gov/histdata): NIPA tables exactly as published at each past release.

Terms: public domain ("Source: U.S. Bureau of Economic Analysis", https://www.bea.gov/help/faq/145); the archive
is "provided for research only". Structure verified 2026-12-17/18 (docs/vintages.md, "BEA Data Archive"):

- `Fea_DisplayChildrenC/?HistMainId=7&getDirs=true&getFiles=false` lists every directory of the NIPA archive.
  Release folders are `GDP_and_PI\\<year>\\Q<n>\\<Estimate>_<Month-DD-YYYY>`.
- The same endpoint with `getFiles=true&thePath=<absolute server path of the folder>` lists the folder's files
  (`Filearray3`, recursive: sub-folders such as `UND\\` and `TP\\` are ignored here).
- Files are served at `https://apps.bea.gov/HistData/Files/Releases/GDP_and_PI/<year>/<Qn>/<folder>/<name>`.
  2018 onward: `Section{N}all_xls.xlsx`; 2010-2017: `Section{N}all_xls.xls` (data from 1969) plus
  `Section{N}ALL_Hist.xls` (history before 1969); before 2010: `Section{N}ALL_xls.xls`.

This module only knows how to list, download and parse. Persistence and vintage semantics live in
`macro_lab.vintages`. Nothing here infers a publication date or a value: the publication date is read from each
sheet's own "Data published <date>" line and is None when the line is absent or unparseable.
"""

from __future__ import annotations

import io
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import quote

import httpx

from macro_lab.http import SourceError, request

LIST_URL = "https://apps.bea.gov/histdata/core/data/Fea_DisplayChildrenC/"
FILE_BASE = "https://apps.bea.gov/HistData/Files/Releases/GDP_and_PI/"
SERVER_ROOT = "/Inetpub/wwwroot/website/website/HistData/Files/Releases/GDP_and_PI\\"
HIST_MAIN_ID = "7"  # "National Accounts (NIPA)"
MIN_INTERVAL_S = 1.2  # politeness: at least this long between request starts

_FOLDER_RE = re.compile(r"^(\d{4})\\[Qq]([1-4])\\([^\\]+)$")  # 2014\q3 is lower-case
_LABEL_RE = re.compile(
    r"^(?:\d\.\s*)?(?P<kind>[A-Za-z]+)_(?P<month>[A-Za-z]+)-(?P<day>\d{1,2})-(?P<year>\d{4})$"
)
_SECTION_FILE_RE = re.compile(r"^section(?P<section>\d)all(?P<kind>_xls|_hist)\.(?P<ext>xlsx|xls)$", re.I)
_PUBLISHED_RE = re.compile(r"^\s*Data published\s+(?P<date>.+?)\s*$", re.I)
_FILE_CREATED_RE = re.compile(r"^\s*File created\b", re.I)
_PERIOD_RE = re.compile(r"^(?P<y>\d{4})(?:(?P<q>Q[1-4])|M(?P<m>\d{2}))$")


# ------------------------------------------------------------------ folders
@dataclass(frozen=True)
class ReleaseFolder:
    path: str  # archive path with backslashes, e.g. 2026\Q3\Second_November-25-2026
    year: int  # reference year of the quarter the GDP estimate is for (the archive's "dataYear")
    quarter: int
    label: str  # e.g. "Second_November-25-2026" or "1. Advance_April-29-2004"
    # GDP estimate named by the folder: Advance/Second/Third/Preliminary/Final/Initial/Updated
    estimate_kind: str
    folder_date: date | None  # date in the folder name: NOT a publication date (see docs/vintages.md)

    @property
    def posix(self) -> str:
        return self.path.replace("\\", "/")

    @property
    def release_quarter(self) -> str:
        return f"{self.year}Q{self.quarter}"

    def file_url(self, name: str) -> str:
        return FILE_BASE + quote(f"{self.posix}/{name}")


def parse_folder(path: str) -> ReleaseFolder | None:
    """Parse `2026\\Q3\\Second_November-25-2026`; None for anything that is not a release folder."""
    m = _FOLDER_RE.match(path)
    if not m:
        return None
    label = m.group(3)
    lm = _LABEL_RE.match(label)
    kind, fdate = label, None
    if lm:
        kind = lm.group("kind")
        try:
            fdate = datetime.strptime(
                f"{lm.group('month')} {lm.group('day')} {lm.group('year')}", "%B %d %Y"
            ).date()
        except ValueError:
            fdate = None
    return ReleaseFolder(path, int(m.group(1)), int(m.group(2)), label, kind, fdate)


def folders_from_listing(payload: dict) -> list[ReleaseFolder]:
    out = []
    for p in payload.get("FileArray") or []:
        if "GDP_and_PI\\" not in p:
            continue
        f = parse_folder(p.split("GDP_and_PI\\", 1)[1])
        if f is not None:
            out.append(f)
    return sorted(out, key=lambda f: (f.folder_date or date(f.year, 12, 31), f.path))


def files_from_listing(payload: dict, folder: ReleaseFolder) -> list[str]:
    """Top-level file names of one release folder (sub-folders are excluded)."""
    prefix = SERVER_ROOT + folder.path + "\\"
    out = []
    for p in payload.get("Filearray3") or []:
        if p.startswith(prefix):
            rest = p[len(prefix) :]
            if "\\" not in rest:
                out.append(rest)
    return sorted(out)


@dataclass(frozen=True)
class SectionFile:
    name: str
    section: int
    is_hist: bool  # SectionNALL_Hist.xls: early history split off in 2010-2017
    ext: str  # xlsx | xls


def section_files(names: list[str], sections: set[int], include_hist: bool) -> list[SectionFile]:
    out = []
    for n in names:
        m = _SECTION_FILE_RE.match(n)
        if not m:
            continue
        sf = SectionFile(
            n, int(m.group("section")), m.group("kind").lower() == "_hist", m.group("ext").lower()
        )
        if sf.section in sections and (include_hist or not sf.is_hist):
            out.append(sf)
    return sorted(out, key=lambda s: (s.section, s.is_hist))


# ------------------------------------------------------------------ polite client
class ArchiveClient:
    """Wraps an httpx client with a minimum interval between requests (the archive is a public courtesy)."""

    def __init__(self, c: httpx.Client, min_interval: float = MIN_INTERVAL_S):
        self.c = c
        self.min_interval = max(1.0, min_interval)
        self._last = 0.0
        self.n_requests = 0

    def _wait(self) -> None:
        dt = time.monotonic() - self._last
        if dt < self.min_interval:
            time.sleep(self.min_interval - dt)
        self._last = time.monotonic()
        self.n_requests += 1

    def get_json(self, params: dict) -> dict:
        self._wait()
        r = request(self.c, "GET", LIST_URL, params=params)
        if r.status_code != 200:
            raise SourceError(f"BEA archive listing HTTP {r.status_code} for {params}")
        data = r.json()
        if isinstance(data, list):  # error payloads come back as a one-element list ("bad path")
            raise SourceError(f"BEA archive listing refused {params}: {str(data)[:200]}")
        return data

    def list_folders(self) -> tuple[list[ReleaseFolder], dict]:
        payload = self.get_json({"HistMainId": HIST_MAIN_ID, "getDirs": "true", "getFiles": "false"})
        return folders_from_listing(payload), payload

    def list_files(self, folder: ReleaseFolder) -> list[str]:
        payload = self.get_json(
            {
                "HistMainId": HIST_MAIN_ID,
                "getDirs": "true",
                "getFiles": "true",
                "thePath": SERVER_ROOT + folder.path,
            }
        )
        return files_from_listing(payload, folder)

    def download(self, url: str) -> bytes:
        self._wait()
        r = request(self.c, "GET", url)
        if r.status_code != 200:
            raise SourceError(f"BEA archive file HTTP {r.status_code}: {url}")
        return r.content


# ------------------------------------------------------------------ workbook reading
class Workbook:
    """Uniform read access to .xlsx (openpyxl) and .xls (xlrd) workbooks: sheet names and rows of cell values."""

    def __init__(self, content: bytes, ext: str):
        self.ext = ext.lower()
        if self.ext == "xlsx":
            import openpyxl

            self._wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            self.sheet_names = list(self._wb.sheetnames)
            self.method = f"openpyxl-{openpyxl.__version__}"
        elif self.ext == "xls":
            import xlrd

            self._wb = xlrd.open_workbook(file_contents=content, on_demand=True)
            self.sheet_names = list(self._wb.sheet_names())
            self.method = f"xlrd-{xlrd.__version__}"
        else:
            raise SourceError(f"Unsupported workbook type {ext!r}")

    def rows(self, name: str) -> list[tuple]:
        if self.ext == "xlsx":
            return [tuple(r) for r in self._wb[name].iter_rows(values_only=True)]
        sh = self._wb.sheet_by_name(name)
        return [tuple(sh.row_values(i)) for i in range(sh.nrows)]

    def close(self) -> None:
        if self.ext == "xlsx":
            self._wb.close()
        else:
            self._wb.release_resources()


# ------------------------------------------------------------------ sheet parsing
def sheet_table_and_freq(name: str) -> tuple[str, str] | None:
    """`T10106-Q` -> ('10106', 'Q'); `10106 Qtr` -> ('10106', 'Q'); `20804 Month` -> ('20804', 'M')."""
    n = name.strip()
    m = re.match(r"^T(?P<t>\d{5}[A-Z]?)-(?P<f>[AQM])$", n)
    if m:
        return m.group("t"), m.group("f")
    m = re.match(r"^(?P<t>\d{5}[A-Z]?)\s+(?P<f>Ann|Qtr|Month|Mon|Mth)$", n, re.I)
    if m:
        return m.group("t"), m.group("f")[0].upper()
    return None


def code_matches(cell_code: str, wanted: str) -> bool:
    """Exact code, or the legacy one-digit suffix BEA used before 2013 (A191RX1, DPCCRG3)."""
    return cell_code == wanted or (
        len(cell_code) == len(wanted) + 1 and cell_code.startswith(wanted) and cell_code[-1].isdigit()
    )


def parse_published(line: str) -> date | None:
    m = _PUBLISHED_RE.match(line)
    if not m:
        return None
    s = re.sub(r"\s+", " ", m.group("date").strip().rstrip("."))
    # Some 2017 sheets append a clock time ("Oct 27 2017 8:30AM"); only the date is parsed, the line is kept.
    s = re.sub(r"\s+\d{1,2}:\d{2}\s*(?:AM|PM)?$", "", s, flags=re.I)
    for fmt in ("%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y", "%b. %d, %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _cell_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def period_date(label: str) -> date:
    m = _PERIOD_RE.match(label)
    if not m:
        raise ValueError(f"Unsupported period label {label!r}")
    y = int(m.group("y"))
    if m.group("q"):
        return date(y, 3 * (int(m.group("q")[1]) - 1) + 1, 1)
    return date(y, int(m.group("m")), 1)


@dataclass
class SeriesExtract:
    code: str  # code as printed in the sheet (may carry a legacy suffix)
    line_number: str | None
    description: str
    # period label -> raw cell value, as in the sheet
    values: dict[str, object] = field(default_factory=dict)


@dataclass
class SheetMeta:
    sheet: str
    title: str
    units_line: str
    range_line: str
    published_line: str | None
    published_date: date | None
    file_created_line: str | None
    frequency: str | None  # Q | M | A as stated by the range line ("Quarterly data from ...")


def sheet_meta(sheet: str, rows: list[tuple]) -> SheetMeta:
    head = [_cell_str(r[0]) if r else "" for r in rows[:12]]
    pub_line = next((h for h in head if _PUBLISHED_RE.match(h)), None)
    created = next((h for h in head if _FILE_CREATED_RE.match(h)), None)
    range_line = next((h for h in head if re.search(r"\bdata from\b", h, re.I)), "")
    freq = None
    rl = range_line.lower()
    if rl.startswith("quarterly"):
        freq = "Q"
    elif rl.startswith("monthly"):
        freq = "M"
    elif rl.startswith("annual"):
        freq = "A"
    return SheetMeta(
        sheet=sheet,
        title=head[0] if head else "",
        units_line=head[1] if len(head) > 1 else "",
        range_line=range_line,
        published_line=re.sub(r"\s+", " ", pub_line).strip() if pub_line else None,
        published_date=parse_published(pub_line) if pub_line else None,
        file_created_line=created,
        frequency=freq,
    )


def _header_labels(rows: list[tuple], i: int, freq: str) -> dict[int, str]:
    """Column index -> period label for the header block starting at row i (the 'Line' row).

    Two layouts exist: one row of labels ('1947Q1', '1959M01'; 2013 onward) or a row of years followed by a
    row of sub-period numbers (older .xls)."""
    row = rows[i]
    out: dict[int, str] = {}
    texts = {j: _cell_str(v) for j, v in enumerate(row) if j >= 3 and _cell_str(v)}
    if texts and all(_PERIOD_RE.match(t) for t in texts.values()):
        return texts
    sub = rows[i + 1] if i + 1 < len(rows) else ()
    for j, y in texts.items():
        if not re.fullmatch(r"\d{4}", y):
            raise ValueError(f"Unrecognised header cell {y!r} at row {i}, col {j}")
        s = _cell_str(sub[j]) if j < len(sub) else ""
        if not s.isdigit():
            raise ValueError(f"Missing sub-period under {y} at row {i + 1}, col {j}")
        k = int(s)
        if freq == "Q" and 1 <= k <= 4:
            out[j] = f"{y}Q{k}"
        elif freq == "M" and 1 <= k <= 12:
            out[j] = f"{y}M{k:02d}"
        else:
            raise ValueError(f"Sub-period {k} invalid for frequency {freq} at row {i + 1}, col {j}")
    return out


def extract_series(rows: list[tuple], freq: str, wanted: str) -> SeriesExtract | None:
    """Find the row(s) whose code column matches `wanted` and map every non-empty cell to its period label.

    Older monthly sheets repeat the table in several column blocks, each with its own header; each data row
    uses the nearest header above it. A period seen twice with different values is an error."""
    header: dict[int, str] | None = None
    found: SeriesExtract | None = None
    for i, row in enumerate(rows):
        if not row:
            continue
        c0 = _cell_str(row[0])
        if c0 == "Line":
            header = _header_labels(rows, i, freq)
            continue
        code = _cell_str(row[2]) if len(row) > 2 else ""
        if not code or not code_matches(code, wanted) or header is None:
            continue
        if found is None:
            found = SeriesExtract(code=code, line_number=c0 or None, description=_cell_str(row[1]).strip())
        elif code != found.code:
            raise ValueError(f"Two different codes {found.code}/{code} match {wanted}")
        for j, label in header.items():
            if j >= len(row):
                continue
            v = row[j]
            if v is None or (isinstance(v, str) and not v.strip()):
                continue
            if label in found.values and found.values[label] != v:
                raise ValueError(f"{wanted} {label}: conflicting cells {found.values[label]!r} vs {v!r}")
            found.values[label] = v
    return found


def numeric(v) -> tuple[float | None, str | None]:
    """(value, raw_text). Non-numeric markers such as '.....' or '---' are kept as text with a NULL value."""
    if isinstance(v, bool):
        return None, str(v)
    if isinstance(v, int | float):
        return float(v), None
    s = str(v).strip()
    try:
        return float(s.replace(",", "")), None
    except ValueError:
        return None, s


def iter_sheet_names(wb: Workbook, table: str, freq: str) -> Iterator[str]:
    """Preferred sheet for (table, frequency) first, then every other sheet of that frequency."""
    preferred, rest = [], []
    for n in wb.sheet_names:
        tf = sheet_table_and_freq(n)
        if tf is None or tf[1] != freq:
            continue
        (preferred if tf[0] == table else rest).append(n)
    yield from preferred
    yield from rest
