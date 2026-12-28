"""Official release schedules: fetch + pure parsers (tested offline).

Each feed returns `ScheduledRelease` records built only from what the agency publishes. Reference periods are
taken from the agency's own text and left as None when not stated. Nothing here is a publication timestamp:
a scheduled time is a plan, not proof of publication.

Feeds (see docs/release-calendar.md for terms and gaps):
- bea_ics            BEA release calendar subscription (ICS, UTC times)
- census_calendar    Census economic indicator calendar (HTML list view, ET wall clock)
- fomc_calendar      Board FOMC meeting calendar (statement day = last meeting day; 2:00 p.m. ET by practice)
- fed_statcal        Board statistical release calendar JSON (H.4.1, G.17, G.19; ET wall clock)
- fed_g17_dates      Board G.17 release-dates page (dates only; 9:15 a.m. per the statistical calendar)
- fed_h41_rule       H.4.1 standing rule: Thursdays 4:30 p.m., next business day if a federal holiday (Board text)
- dol_rule           DOL weekly claims: Thursdays 8:30 a.m. ET (standing practice; no published forward schedule)
- treasurydirect     TreasuryDirect announced upcoming auctions (notes, bonds, TIPS, FRNs; bills excluded)
- bls_ics_import     BLS schedule ICS placed manually at data/calendars/bls.ics (bls.gov blocks automated clients)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from html import unescape
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

BEA_ICS_URL = "https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics"
CENSUS_URL = "https://www.census.gov/economic-indicators/calendar-listview.html"
FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FED_STATCAL_URL = "https://www.federalreserve.gov/data/statcalendar.json"
FED_G17_URL = "https://www.federalreserve.gov/releases/g17/release_dates.htm"
FED_H41_URL = "https://www.federalreserve.gov/releases/h41/"
DOL_URL = "https://www.dol.gov/ui/data.pdf"
TREASURYDIRECT_URL = "https://www.treasurydirect.gov/TA_WS/securities/upcoming?format=json"
BLS_SCHEDULE_URL = "https://www.bls.gov/schedule/news_release/bls.ics"

# Indicator keys linked to each release (strings must match the indicator registry).
KEYS = {
    "cpi": ["CPI", "CPI_CORE", "CPI_SHELTER", "CPI_SERV_EX_ENERGY", "CPI_CORE_GOODS", "CPI_ENERGY"],
    "ppi": ["PPI_FD"],
    "empsit": ["PAYROLLS", "UNRATE", "AHE", "AWH", "LFPR", "EPOP", "EPOP_PRIME"],
    "jolts": ["JOLTS_OPENINGS", "JOLTS_QUITS_RATE"],
    "productivity": ["PRODUCTIVITY", "ULC"],
    "gdp": [
        "GDP",
        "GDP_NOMINAL",
        "CORP_PROFITS",
        "GDPC_PCE",
        "GDPC_INVEST",
        "GDPC_NETEXP",
        "GDPC_GOV",
        "GDPC_EQUIP",
        "GDPC_IPP",
        "GDPC_INVENTORIES",
    ],
    "pio": [
        "PCE_REAL",
        "DPI_REAL",
        "PCE_CORE",
        "PCE_PRICE",
        "SAVING_RATE",
        "PCE_GOODS_REAL",
        "PCE_SERVICES_REAL",
    ],
    "retail": ["RETAIL_SALES"],
    "nrc": ["HOUSING_STARTS", "PERMITS"],
    "claims": ["CLAIMS_INITIAL", "CLAIMS_CONTINUING"],
    "fomc": ["FFR_UPPER", "FFR_LOWER"],
    "h41": ["FED_ASSETS", "RESERVES", "TGA", "ON_RRP"],
    "g17": ["INDPRO"],
    "g19": ["CONSUMER_CREDIT"],
}

# Which ingestion source (registry Source value) a release feeds. The parent may remap Fed releases if the
# indicator registry uses a distinct source name for Board data (e.g. H.4.1 / G.17 / G.19 via another adapter).
DATA_SOURCE = {
    "cpi": "bls",
    "ppi": "bls",
    "empsit": "bls",
    "jolts": "bls",
    "productivity": "bls",
    "gdp": "bea",
    "pio": "bea",
    "retail": "census",
    "nrc": "census",
    "claims": "dol",
    "fomc": "fed",
    "h41": "fed_board",
    "g17": "fed_board",
    "g19": "fed_board",
    "auction": "treasury",
}

MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        start=1,
    )
}
ORDINAL_Q = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "first": 1, "second": 2, "third": 3, "fourth": 4}


@dataclass
class ScheduledRelease:
    release_id: str
    kind: str  # key into KEYS / DATA_SOURCE
    source_agency: str
    release_name: str
    scheduled_et: datetime  # timezone-aware, America/New_York
    schedule_basis: str  # official_calendar | official_rule
    feed: str
    source_url: str
    reference_period: str | None = None  # 'YYYY-MM' | 'YYYY-Qn' | None (never guessed)
    notes: str = ""
    actual_published_at: datetime | None = None  # only if the source states it explicitly
    indicator_keys: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.release_name = " ".join(self.release_name.split())
        if not self.indicator_keys:
            self.indicator_keys = list(KEYS.get(self.kind, []))

    @property
    def data_source(self) -> str:
        return DATA_SOURCE.get(self.kind, self.source_agency.lower())

    @property
    def scheduled_utc(self) -> datetime:
        return self.scheduled_et.astimezone(UTC).replace(tzinfo=None)

    @property
    def scheduled_local_text(self) -> str:
        return self.scheduled_et.strftime("%Y-%m-%d %H:%M %Z")


def et(d: date, hh: int, mm: int) -> datetime:
    return datetime.combine(d, time(hh, mm), tzinfo=ET)


def parse_clock(s: str) -> tuple[int, int]:
    """'8:30 AM', '4:30 p.m.', '01:00 PM', '9:15 a.m.' -> (hour, minute) 24h."""
    m = re.search(r"(\d{1,2}):(\d{2})\s*([ap])\.?\s*m", s.strip(), re.I)
    if not m:
        raise ValueError(f"Unparseable time {s!r}")
    h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3).lower()
    if ap == "p" and h != 12:
        h += 12
    if ap == "a" and h == 12:
        h = 0
    return h, mi


def month_period(text: str) -> str | None:
    m = re.search(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b",
        text,
        re.I,
    )
    return f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}" if m else None


def quarter_period(text: str) -> str | None:
    m = re.search(
        r"\b(1st|2nd|3rd|4th|first|second|third|fourth)\s+quarter(?:\s+and\s+(?:annual|year))?\s+(?:of\s+)?(\d{4})",
        text,
        re.I,
    )
    return f"{m.group(2)}-Q{ORDINAL_Q[m.group(1).lower()]}" if m else None


# ---------------------------------------------------------------- federal holidays (for standing rules)
def _nth_weekday(y: int, month: int, weekday: int, n: int) -> date:
    d = date(y, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(y: int, month: int, weekday: int) -> date:
    d = date(y, month + 1, 1) - timedelta(days=1) if month < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d


def federal_holidays(y: int) -> set[date]:
    """Statutory federal holidays (5 U.S.C. 6103) with weekend observance. Ad hoc closures are not included."""
    return {
        _observed(date(y, 1, 1)),
        _nth_weekday(y, 1, 0, 3),
        _nth_weekday(y, 2, 0, 3),
        _last_weekday(y, 5, 0),
        _observed(date(y, 6, 19)),
        _observed(date(y, 7, 4)),
        _nth_weekday(y, 9, 0, 1),
        _nth_weekday(y, 10, 0, 2),
        _observed(date(y, 11, 11)),
        _nth_weekday(y, 11, 3, 4),
        _observed(date(y, 12, 25)),
        _observed(date(y + 1, 1, 1)),  # Jan 1 falling on Saturday is observed on Dec 31 of y
    }


def next_business_day(d: date) -> date:
    while d.weekday() >= 5 or d in federal_holidays(d.year):
        d += timedelta(days=1)
    return d


# ---------------------------------------------------------------- ICS
def parse_ics(text: str) -> list[dict]:
    """Minimal RFC 5545 reader: unfolds lines, unescapes text, returns {summary, uid, start (aware)} per VEVENT."""
    text = re.sub(r"\r?\n[ \t]", "", text.replace("\r\n", "\n"))
    out = []
    for block in re.findall(r"BEGIN:VEVENT\n(.*?)END:VEVENT", text, re.S):
        props: dict[str, tuple[str, str]] = {}
        for line in block.split("\n"):
            if ":" not in line:
                continue
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            props[name.upper()] = (params, value.strip())
        if "DTSTART" not in props or "SUMMARY" not in props:
            continue
        params, raw = props["DTSTART"]
        tzid = re.search(r"TZID=([^;]+)", params)
        if raw.endswith("Z"):
            start = datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        elif "T" in raw:
            zone = ZoneInfo(_tzid(tzid.group(1))) if tzid else ET
            start = datetime.strptime(raw[:15], "%Y%m%dT%H%M%S").replace(tzinfo=zone)
        else:  # all-day event: no time published
            start = datetime.strptime(raw[:8], "%Y%m%d").replace(tzinfo=ET)
        summary = (
            props["SUMMARY"][1]
            .replace("\\,", ",")
            .replace("\\;", ";")
            .replace("\\n", " ")
            .replace("\\\\", "\\")
        )
        out.append(
            {
                "summary": summary.strip(),
                "uid": props.get("UID", ("", ""))[1],
                "start": start.astimezone(ET),
                "all_day": "T" not in raw,
            }
        )
    return out


def _tzid(t: str) -> str:
    t = t.strip('"')
    return {
        "US-Eastern": "America/New_York",
        "US/Eastern": "America/New_York",
        "Eastern Standard Time": "America/New_York",
    }.get(t, t)


def bea_releases(ics_text: str) -> list[ScheduledRelease]:
    out = []
    for e in parse_ics(ics_text):
        s = e["summary"]
        if re.match(r"(GDP|Gross Domestic Product)\b", s) and "County" not in s and "by State" not in s:
            est = re.search(r"\((Advance|Second|Third)[^)]*Estimate\)", s, re.I)
            label = f"GDP ({est.group(1).title()} Estimate)" if est else "GDP"
            if "Corporate Profits" in s:
                label += " incl. Corporate Profits"
            period = quarter_period(s)
            kind, slug = "gdp", "gdp-" + (est.group(1).lower() if est else "release")
        elif s.startswith("Personal Income and Outlays"):
            label, period, kind, slug = "Personal Income and Outlays", month_period(s), "pio", "pio"
        else:
            continue
        rid = f"bea:{slug}:{period or e['start'].date().isoformat()}"
        out.append(
            ScheduledRelease(
                rid,
                kind,
                "BEA",
                s if label.split(" incl.")[0] in s else f"{label}: {s}",
                e["start"],
                "official_calendar",
                "bea_ics",
                BEA_ICS_URL,
                period,
            )
        )
    return out


# ---------------------------------------------------------------- Census
_CENSUS_ROW = re.compile(
    r"<td[^>]*>\s*<a[^>]*>(?P<name>.*?)</a>\s*</td>\s*<td[^>]*sorttable_customkey=\"(?P<key>\d{12})\"[^>]*>.*?</td>"
    r"\s*<td[^>]*>(?P<time>.*?)</td>\s*<td[^>]*>(?P<period>.*?)</td>",
    re.S,
)
CENSUS_WANTED = {
    "Advance Monthly Sales for Retail and Food Services": ("retail", "retail-sales"),
    "New Residential Construction": ("nrc", "new-residential-construction"),
}


def census_releases(html: str) -> list[ScheduledRelease]:
    out, seen = [], set()
    for m in _CENSUS_ROW.finditer(html):
        name = unescape(re.sub(r"<[^>]+>", "", m.group("name"))).strip()
        hit = next((v for k, v in CENSUS_WANTED.items() if name.startswith(k)), None)
        if not hit:
            continue
        k = m.group("key")
        when = datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=ET)
        period = month_period(unescape(m.group("period")))
        rid = f"census:{hit[1]}:{period or when.date().isoformat()}"
        if rid in seen:
            continue
        seen.add(rid)
        out.append(
            ScheduledRelease(
                rid, hit[0], "Census", name, when, "official_calendar", "census_calendar", CENSUS_URL, period
            )
        )
    return out


# ---------------------------------------------------------------- FOMC
_FOMC_PANEL = re.compile(
    r"<h4><a[^>]*>(\d{4}) FOMC Meetings</a></h4>(.*?)(?=<h4><a[^>]*>\d{4} FOMC Meetings|$)", re.S
)
_FOMC_ROW = re.compile(
    r'fomc-meeting__month[^"]*"[^>]*><strong>([^<]+)</strong>.*?fomc-meeting__date[^"]*"[^>]*>([^<]+)<', re.S
)


def fomc_releases(html: str) -> list[ScheduledRelease]:
    out = []
    for year, panel in _FOMC_PANEL.findall(html):
        for month_txt, date_txt in _FOMC_ROW.findall(panel):
            month_txt, date_txt = unescape(month_txt).strip(), unescape(date_txt).strip()
            if "unscheduled" in date_txt.lower() or "notation" in date_txt.lower():
                continue
            days = re.findall(r"\d{1,2}", date_txt)
            if not days:
                continue
            months = [MONTHS[m.lower()] for m in re.findall(r"[A-Za-z]+", month_txt) if m.lower() in MONTHS]
            if not months:
                continue
            last_day, last_month = int(days[-1]), months[-1]
            y = int(year)
            statement_day = date(y, last_month, last_day)
            sep = "*" in date_txt
            out.append(
                ScheduledRelease(
                    f"fed:fomc:{statement_day:%Y-%m}",
                    "fomc",
                    "Federal Reserve Board",
                    f"FOMC meeting {month_txt} {date_txt.replace('*', '').strip()}, {y} — policy statement"
                    + (" (with Summary of Economic Projections)" if sep else ""),
                    et(statement_day, 14, 0),
                    "official_calendar",
                    "fomc_calendar",
                    FOMC_URL,
                    None,
                    notes="Meeting dates from the Board calendar; 2:00 p.m. ET statement time is the Committee's standing practice, "
                    "not stated on the calendar page.",
                )
            )
    return out


# ---------------------------------------------------------------- Board statistical calendar / G.17 dates / H.4.1 rule
FED_TITLES = {
    "H.4.1": ("h41", "H.4.1 Factors Affecting Reserve Balances"),
    "G.17": ("g17", "G.17 Industrial Production and Capacity Utilization"),
    "G.19": ("g19", "G.19 Consumer Credit"),
}


def fed_statcal_releases(payload: str | dict) -> tuple[list[ScheduledRelease], dict[str, set[str]]]:
    """Returns releases and, per kind, the set of 'YYYY-MM' months the calendar covers (for rule reconciliation)."""
    d = json.loads(payload.lstrip("﻿")) if isinstance(payload, str) else payload
    out, covered = [], {k: set() for k, _ in FED_TITLES.values()}
    for e in d.get("events", []):
        title = (e.get("title") or "").strip()
        code = next((c for c in FED_TITLES if title.startswith(c + " ")), None)
        if not code or e.get("type") != "Stat" or not e.get("month"):
            continue
        kind, name = FED_TITLES[code]
        y, mo = (int(x) for x in e["month"].split("-"))
        hh, mm = parse_clock(e.get("time", ""))
        covered[kind].add(e["month"])
        for day in re.findall(r"\d{1,2}", str(e.get("days", ""))):
            dt = et(date(y, mo, int(day)), hh, mm)
            out.append(
                ScheduledRelease(
                    f"fed:{kind}:{dt.date().isoformat()}",
                    kind,
                    "Federal Reserve Board",
                    name,
                    dt,
                    "official_calendar",
                    "fed_statcal",
                    FED_STATCAL_URL,
                    None,
                )
            )
    return out, covered


def g17_releases(text: str) -> list[ScheduledRelease]:
    """G.17 release-dates page: 'January 2027   15-January-2027' (first column is the release month, not the
    data month, so no reference period is recorded). 'NA' entries are skipped."""
    out = []
    plain = unescape(re.sub(r"<[^>]+>", " ", text))
    for m in re.finditer(
        r"(\d{2})-(January|February|March|April|May|June|July|August|September|October|November|December)-(\d{4})",
        plain,
    ):
        d = date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        out.append(
            ScheduledRelease(
                f"fed:g17:{d.isoformat()}",
                "g17",
                "Federal Reserve Board",
                FED_TITLES["G.17"][1],
                et(d, 9, 15),
                "official_calendar",
                "fed_g17_dates",
                FED_G17_URL,
                None,
                notes="Date from the G.17 release-dates page; 9:15 a.m. time from the Board statistical calendar.",
            )
        )
    return out


def weekly_rule(
    prefix: str,
    kind: str,
    agency: str,
    name: str,
    feed: str,
    url: str,
    start: date,
    weeks: int,
    hh: int,
    mm: int,
    shift_holidays: bool,
    note: str,
    skip_months: set[str] = frozenset(),
) -> list[ScheduledRelease]:
    out = []
    d = start + timedelta(days=(3 - start.weekday()) % 7)  # next Thursday on/after start
    for _ in range(weeks):
        day = d
        extra = note
        if day in federal_holidays(day.year):
            if shift_holidays:
                day = next_business_day(day)
            else:
                extra = note + " Thursday is a federal holiday; the actual date is unverified."
        if f"{day:%Y-%m}" not in skip_months:
            out.append(
                ScheduledRelease(
                    f"{prefix}:{kind}:{day.isoformat()}",
                    kind,
                    agency,
                    name,
                    et(day, hh, mm),
                    "official_rule",
                    feed,
                    url,
                    None,
                    notes=extra,
                )
            )
        d += timedelta(weeks=1)
    return out


def h41_rule(start: date, covered_months: set[str], weeks: int = 8) -> list[ScheduledRelease]:
    return weekly_rule(
        "fed",
        "h41",
        "Federal Reserve Board",
        FED_TITLES["H.4.1"][1],
        "fed_h41_rule",
        FED_H41_URL,
        start,
        weeks,
        16,
        30,
        True,
        "Board standing rule: released each Thursday, generally at 4:30 p.m.; shifted to the next business "
        "day when Thursday is a federal holiday. Ad hoc closures are not anticipated.",
        skip_months=covered_months,
    )


def dol_rule(start: date, weeks: int = 8) -> list[ScheduledRelease]:
    return weekly_rule(
        "dol",
        "claims",
        "DOL",
        "Unemployment Insurance Weekly Claims",
        "dol_rule",
        DOL_URL,
        start,
        weeks,
        8,
        30,
        False,
        "DOL standing practice: Thursdays 8:30 a.m. ET. DOL publishes no forward schedule we could verify.",
    )


# ---------------------------------------------------------------- TreasuryDirect
def treasury_auctions(payload: str | list) -> list[ScheduledRelease]:
    rows = json.loads(payload) if isinstance(payload, str) else payload
    out = []
    for r in rows:
        stype = (r.get("type") or r.get("securityType") or "").strip()
        if stype in ("Bill", "CMB") or r.get("securityType") == "Bill":
            continue
        d = (r.get("competitiveAuctionCloseDate") or r.get("auctionDate") or "")[:10]
        if not d:
            continue
        try:
            hh, mm = parse_clock(r.get("competitiveAuctionCloseTime") or "")
        except ValueError:
            hh, mm = 13, 0
        term = r.get("securityTerm", "").strip()
        reopen = " (reopening)" if r.get("reopening") == "Yes" else ""
        out.append(
            ScheduledRelease(
                f"treasury:auction:{r.get('cusip') or d + '-' + term}",
                "auction",
                "U.S. Treasury",
                f"Treasury auction: {term} {stype}{reopen} — competitive bids close",
                et(date.fromisoformat(d), hh, mm),
                "official_calendar",
                "treasurydirect",
                TREASURYDIRECT_URL,
                None,
                notes=f"Announced {(r.get('announcementDate') or '')[:10]}; offering amount {r.get('offeringAmount') or 'n/a'}.",
                indicator_keys=[],
            )
        )
    return out


# ---------------------------------------------------------------- BLS (manual ICS import only)
BLS_PATTERNS = [
    (r"^Consumer Price Index", "cpi", "consumer-price-index"),
    (r"^Producer Price Index", "ppi", "producer-price-index"),
    (r"^(The )?Employment Situation", "empsit", "employment-situation"),
    (r"^Job Openings and Labor Turnover", "jolts", "jolts"),
    (r"^Productivity and Costs", "productivity", "productivity-and-costs"),
]


def bls_releases(ics_text: str) -> list[ScheduledRelease]:
    out = []
    for e in parse_ics(ics_text):
        s = e["summary"]
        hit = next(((k, slug) for p, k, slug in BLS_PATTERNS if re.search(p, s, re.I)), None)
        if not hit or e["all_day"]:
            continue
        period = quarter_period(s) or month_period(s)
        rid = f"bls:{hit[1]}:{period or e['start'].date().isoformat()}"
        out.append(
            ScheduledRelease(
                rid,
                hit[0],
                "BLS",
                s,
                e["start"],
                "official_calendar",
                "bls_ics_import",
                BLS_SCHEDULE_URL,
                period,
                notes="Imported from a manually downloaded BLS schedule file.",
            )
        )
    return out
