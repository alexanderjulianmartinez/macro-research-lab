"""US economic assessment, methodology `us-observatory-v0.2`.

Seven independent, descriptive desk assessments (growth, inflation, labor, household finances, monetary policy,
credit and financial conditions, liquidity). Deterministic rules only; no composite score, regime model,
forecast or recommendation. Mixed and inconclusive outcomes are allowed and stated as such.

Rules (documented in docs/methodology.md):
- Momentum: 3-month annualized vs y/y; difference beyond +/-BAND_PP -> accelerating / decelerating, else steady.
- Historical context: percentile of the latest value within the series' own history (start date shown) and the
  trailing 10-year median.
- Headline PCE is the FOMC's longer-run objective measure; core PCE is an indicator of underlying inflation.
- Real rates: the backward-looking proxy (policy midpoint minus trailing inflation) is reported separately from the
  forward-looking market real yield (10y TIPS). Neither alone establishes whether policy is restrictive; the
  neutral rate is unobservable.
- Inflation compensation (10y nominal minus 10y TIPS par yield) includes inflation risk and liquidity premiums;
  it is not a pure inflation expectation.
- Confidence is qualitative (low / medium / high) and derived from data completeness and agreement of evidence.
Mechanisms and asset implications are hypotheses for research, not conclusions.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

from macro_lab.registry import ATTRIBUTION, INDICATORS, KNOWN_GAPS, SOURCE_NAMES, Source
from macro_lab.snapshot import Snapshot, build_all
from macro_lab.store import Store, utcnow

METHODOLOGY_VERSION = "us-observatory-v0.2"
QUESTION = (
    "What is the current condition and direction of the US economy based on observable economic evidence?"
)
BAND_PP = 0.5
SAHM_THRESHOLD = 0.50
FOMC_PCE_OBJECTIVE = 2.0


@dataclass
class Section:
    key: str
    desk: str
    title: str
    condition: str = ""
    latest: list[str] = field(default_factory=list)
    context: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    supporting: list[str] = field(default_factory=list)
    contradictory: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    interpretation: str = ""
    confidence: str = "low"
    confidence_reason: str = ""
    research_questions: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- helpers
def fmt(v: float | None, unit: str = "%", digits: int = 1) -> str:
    if v is None or v != v:
        return "n/a"
    if unit == "bp":
        return f"{v:+.0f}bp"
    if unit == "pp":
        return f"{v:+.{digits}f}pp"
    if unit == "k":
        return f"{v:+,.0f}k"
    if unit == "$bn":
        return f"{v / 1000:+,.0f}bn"
    if unit == "lvl$bn":
        return f"${v / 1000:,.0f}bn"
    if unit == "n":
        return f"{v:,.{digits}f}"
    return f"{v:.{digits}f}{unit}"


def direction(short: float | None, long: float | None, band: float = BAND_PP) -> str | None:
    if short is None or long is None:
        return None
    if short - long > band:
        return "accelerating"
    if long - short > band:
        return "decelerating"
    return "steady"


def trailing_median(t: pd.DataFrame, col: str, years: int = 10) -> float | None:
    if t is None or t.empty or col not in t:
        return None
    s = t[col].dropna()
    if s.empty:
        return None
    return float(s[s.index > s.index.max() - pd.DateOffset(years=years)].median())


class Ctx:
    """Snapshots + transformed frames with small accessors that tolerate missing series."""

    def __init__(self, snaps: dict[str, Snapshot], frames: dict[str, pd.DataFrame]):
        self.s, self.t = snaps, frames

    def ok(self, *keys: str) -> bool:
        return all(self.s[k].available and self.s[k].value is not None for k in keys)

    def v(self, key: str) -> float | None:
        return self.s[key].value if self.ok(key) else None

    def m(self, key: str, measure: str) -> float | None:
        return self.s[key].measures.get(measure) if self.ok(key) else None

    def p(self, key: str) -> str:
        return self.s[key].latest_period or "n/a"

    def ev(self, key: str, measure: str, label: str, unit: str, digits: int = 1) -> dict:
        s = self.s[key]
        v = self.v(key) if measure == "value" else self.m(key, measure)
        return {
            "indicator": key,
            "name": s.name,
            "measure": measure,
            "label": label,
            "value": v,
            "display": fmt(v, unit, digits),
            "period": s.latest_period,
            "source": s.source,
            "first_seen_at": s.first_seen_at,
            "change_kind": s.latest_change_kind,
        }

    def pct(self, key: str, which: str = "yoy") -> str:
        s = self.s[key]
        val = s.percentile_yoy if which == "yoy" else s.percentile_value
        return "n/a" if val is None else f"percentile {val:.0f} since {s.history_start}"


def confidence(n_supporting: int, n_contra: int, completeness: float) -> tuple[str, str]:
    if completeness < 0.6:
        return "low", f"only {completeness:.0%} of this desk's indicators are available"
    if n_contra >= 2 or n_supporting <= n_contra:
        return "low", f"{n_contra} contradictory vs {n_supporting} supporting observations"
    if n_contra == 1 or completeness < 0.9:
        return (
            "medium",
            f"{n_supporting} supporting, {n_contra} contradictory; {completeness:.0%} data completeness",
        )
    return "high", f"{n_supporting} supporting, no contradictions; {completeness:.0%} data completeness"


def _finish(sec: Section, c: Ctx, keys: list[str]) -> Section:
    completeness = sum(c.ok(k) for k in keys) / len(keys)
    miss = [k for k in keys if not c.ok(k)]
    if miss:
        sec.limitations.insert(
            0, f"Not yet available: {', '.join(miss)} (statements depending on them are omitted)."
        )
    sec.confidence, sec.confidence_reason = confidence(
        len(sec.supporting), len(sec.contradictory), completeness
    )
    for k in keys:
        if c.ok(k) and c.s[k].missing_recent:
            sec.limitations.append(
                f"{k} has no observation for {', '.join(c.s[k].missing_recent)} (left missing)."
            )
        if c.ok(k) and c.s[k].freshness not in ("current", "event-driven"):
            sec.limitations.append(f"{k}: {c.s[k].freshness}.")
    sec.evidence = [e for e in sec.evidence if e["value"] is not None]
    return sec


# ---------------------------------------------------------------- desks
GROWTH_KEYS = [
    "GDP",
    "GDP_NOMINAL",
    "GDPC_PCE",
    "GDPC_INVEST",
    "GDPC_EQUIP",
    "GDPC_IPP",
    "GDPC_INVENTORIES",
    "GDPC_NETEXP",
    "GDPC_GOV",
    "PCE_REAL",
    "INDPRO",
    "RETAIL_SALES",
    "HOUSING_STARTS",
    "PERMITS",
    "CORP_PROFITS",
    "PRODUCTIVITY",
]
CONTRIB = ["GDPC_PCE", "GDPC_INVEST", "GDPC_EQUIP", "GDPC_IPP", "GDPC_INVENTORIES", "GDPC_NETEXP", "GDPC_GOV"]


def growth(c: Ctx) -> Section:
    sec = Section("growth", "A. Growth & business cycles", "Growth")
    if not c.ok("GDP"):
        sec.unsupported.append("Real GDP unavailable: growth assessment withheld.")
        return sec
    gq, gy = c.m("GDP", "qoq_saar_pct"), c.m("GDP", "yoy_pct")
    gmed = trailing_median(c.t["GDP"], "yoy_pct")
    ny = c.m("GDP_NOMINAL", "yoy_pct")
    pace = (
        None
        if gy is None or gmed is None
        else ("above" if gy > gmed + BAND_PP else "below" if gy < gmed - BAND_PP else "close to")
    )
    sec.latest.append(
        f"Real GDP {c.p('GDP')}: {fmt(gq)} q/q annualized (prior quarter "
        f"{fmt(c.s['GDP'].previous.get('qoq_saar_pct'))}), {fmt(gy)} y/y. The annualized rate compounds one "
        "quarter's change; y/y spans four quarters and moves more slowly."
    )
    if ny is not None and gy is not None:
        sec.latest.append(
            f"Nominal GDP {fmt(ny)} y/y; nominal minus real ≈ {fmt(ny - gy, 'pp')} of GDP price inflation."
        )
    if c.ok(*CONTRIB):
        v = {k: c.v(k) for k in CONTRIB}
        sec.latest.append(
            f"Contributions to {c.p('GDPC_PCE')} growth (pp): consumption {v['GDPC_PCE']:+.2f}; investment "
            f"{v['GDPC_INVEST']:+.2f} (equipment {v['GDPC_EQUIP']:+.2f}, IP products {v['GDPC_IPP']:+.2f}, "
            f"inventories {v['GDPC_INVENTORIES']:+.2f}); net exports {v['GDPC_NETEXP']:+.2f}; government {v['GDPC_GOV']:+.2f}."
        )
        final_private = v["GDPC_PCE"] + v["GDPC_INVEST"] - v["GDPC_INVENTORIES"]
        sec.context.append(
            f"Private final demand (consumption + fixed investment) contributed {final_private:+.2f}pp; "
            f"inventories plus net exports {v['GDPC_INVENTORIES'] + v['GDPC_NETEXP']:+.2f}pp."
        )
        (sec.supporting if final_private > 1.5 else sec.contradictory).append(
            f"Private final demand contribution {final_private:+.2f}pp in {c.p('GDPC_PCE')}."
        )
    for k, label in [
        ("PCE_REAL", "Real PCE"),
        ("INDPRO", "Industrial production"),
        ("RETAIL_SALES", "Retail sales (nominal)"),
    ]:
        if c.ok(k):
            a3, y = c.m(k, "ann3m_pct"), c.m(k, "yoy_pct")
            sec.latest.append(
                f"{label} {c.p(k)}: {fmt(a3)} 3m annualized, {fmt(y)} y/y ({direction(a3, y) or 'n/a'})."
            )
    if c.ok("INDPRO"):
        iy = c.m("INDPRO", "yoy_pct")
        (sec.supporting if (iy or 0) > 0 else sec.contradictory).append(
            f"Industrial production {fmt(iy)} y/y."
        )
    if c.ok("RETAIL_SALES", "CPI"):
        real_rs = c.m("RETAIL_SALES", "yoy_pct") - c.m("CPI", "yoy_pct")
        sec.context.append(f"Retail sales y/y less CPI y/y ≈ {fmt(real_rs, 'pp')} (crude real proxy).")
    if c.ok("HOUSING_STARTS"):
        hs = c.m("HOUSING_STARTS", "yoy_pct")
        sec.latest.append(
            f"Housing starts {c.p('HOUSING_STARTS')}: {fmt(c.m('HOUSING_STARTS', 'avg3m'), 'n', 0)}k SAAR "
            f"(3m avg, {fmt(hs)} y/y); permits {fmt(c.m('PERMITS', 'avg3m'), 'n', 0)}k "
            f"({fmt(c.m('PERMITS', 'yoy_pct'))} y/y)."
        )
        (sec.supporting if (hs or 0) > 0 else sec.contradictory).append(
            f"Housing starts {fmt(hs)} y/y (3m avg)."
        )
    if c.ok("CORP_PROFITS"):
        sec.latest.append(
            f"Corporate profits {c.p('CORP_PROFITS')}: {fmt(c.m('CORP_PROFITS', 'yoy_pct'))} y/y (nominal)."
        )
    if c.ok("PRODUCTIVITY"):
        sec.latest.append(
            f"Labor productivity {c.p('PRODUCTIVITY')}: {fmt(c.m('PRODUCTIVITY', 'yoy_pct'))} y/y."
        )
    if gq is not None:
        (sec.supporting if gq > 0 else sec.contradictory).append(
            f"Real GDP {fmt(gq)} annualized in {c.p('GDP')}."
        )
    sec.context.append(
        f"Real GDP y/y {fmt(gy)} is {pace or 'n/a'} its 10-year median ({fmt(gmed)}); {c.pct('GDP')}."
    )
    sec.evidence = [
        c.ev("GDP", "qoq_saar_pct", "Real GDP q/q SAAR", "%"),
        c.ev("GDP", "yoy_pct", "Real GDP y/y", "%"),
        c.ev("INDPRO", "yoy_pct", "Industrial production y/y", "%"),
        c.ev("HOUSING_STARTS", "yoy_pct", "Housing starts y/y (3m avg)", "%"),
    ]
    sec.condition = (
        f"Expanding: real GDP {fmt(gq)} annualized in {c.p('GDP')}, {fmt(gy)} y/y ({pace or 'n/a'} its "
        "10-year median)."
        if (gq or 0) > 0
        else f"Contracting in {c.p('GDP')} ({fmt(gq)} annualized)."
    )
    mixed = len(sec.contradictory) >= max(1, len(sec.supporting) // 2)
    sec.interpretation = (
        "Headline growth is solid but sector evidence is mixed. Weak spots: "
        + "; ".join(x.rstrip(".") for x in sec.contradictory)
        if mixed
        else "Growth evidence is broadly consistent across output, demand and housing"
    ) + "."
    sec.limitations.append(
        "GDP and its components are revised in the following two months and in annual updates."
    )
    sec.research_questions = [
        "Is growth led by final demand or by inventories and trade?",
        "Does equipment and IP investment explain output growth without hiring?",
    ]
    sec.assets = [
        "Public equities: earnings backdrop for cyclical and capex-exposed sectors (hypothesis).",
        "Real estate: housing activity versus financing costs.",
        "Private businesses: demand backdrop.",
    ]
    return _finish(sec, c, GROWTH_KEYS)


INFL_KEYS = [
    "PCE_PRICE",
    "PCE_CORE",
    "CPI",
    "CPI_CORE",
    "CPI_SHELTER",
    "CPI_SERV_EX_ENERGY",
    "CPI_CORE_GOODS",
    "CPI_ENERGY",
    "PPI_FD",
    "AHE",
    "ULC",
]
CPI_COMPONENTS = [
    ("CPI_SHELTER", "shelter"),
    ("CPI_SERV_EX_ENERGY", "services ex energy"),
    ("CPI_CORE_GOODS", "core goods"),
    ("CPI_ENERGY", "energy"),
]


def inflation(c: Ctx) -> Section:
    sec = Section("inflation", "B. Inflation & purchasing power", "Inflation")
    if not c.ok("PCE_PRICE", "PCE_CORE"):
        sec.unsupported.append("PCE price indexes unavailable: inflation assessment withheld.")
        return sec

    def line(k: str, label: str) -> str:
        m = c.s[k].measures
        return (
            f"{label} {c.p(k)}: {fmt(m.get('mom_pct'), digits=2)} m/m, {fmt(m.get('ann3m_pct'))} 3m ann., "
            f"{fmt(m.get('ann6m_pct'))} 6m ann., {fmt(m.get('yoy_pct'))} y/y -> "
            f"{direction(m.get('ann3m_pct'), m.get('yoy_pct')) or 'n/a'}."
        )

    hy, cy = c.m("PCE_PRICE", "yoy_pct"), c.m("PCE_CORE", "yoy_pct")
    sec.latest += [
        line("PCE_PRICE", "Headline PCE (FOMC objective measure)"),
        line("PCE_CORE", "Core PCE (underlying)"),
    ]
    for k, lab in [("CPI", "CPI"), ("CPI_CORE", "Core CPI"), ("PPI_FD", "PPI final demand")]:
        if c.ok(k):
            sec.latest.append(line(k, lab))
    avail = [(k, n) for k, n in CPI_COMPONENTS if c.ok(k)]
    acc: list[str] = []
    if avail:
        dirs = {n: direction(c.m(k, "ann3m_pct"), c.m(k, "yoy_pct")) for k, n in avail}
        sec.latest.append(
            "CPI components (3m ann. / y/y): "
            + "; ".join(f"{n} {fmt(c.m(k, 'ann3m_pct'))}/{fmt(c.m(k, 'yoy_pct'))}" for k, n in avail)
            + "."
        )
        acc = [n for n, d in dirs.items() if d == "accelerating"]
        sec.context.append(
            f"Breadth across {len(avail)} CPI aggregates: accelerating in {len(acc)} ({', '.join(acc) or 'none'})."
        )
    else:
        sec.context.append("Breadth cannot be assessed yet: CPI component series are not available.")
    gap = None if hy is None else hy - FOMC_PCE_OBJECTIVE
    sec.condition = (
        f"Headline PCE {fmt(hy)} y/y ({fmt(gap, 'pp')} vs the 2% objective); core PCE {fmt(cy)} y/y with "
        f"{direction(c.m('PCE_CORE', 'ann3m_pct'), cy) or 'n/a'} short-run momentum."
    )
    sec.context.append(
        f"Core PCE y/y {c.pct('PCE_CORE')}; 10-year median {fmt(trailing_median(c.t['PCE_CORE'], 'yoy_pct'))}."
    )
    for k in ["PCE_PRICE", "PCE_CORE", "CPI_CORE"]:
        if c.ok(k):
            d, y = direction(c.m(k, "ann3m_pct"), c.m(k, "yoy_pct")), c.m(k, "yoy_pct")
            if d == "decelerating":
                sec.contradictory.append(
                    f"{k} momentum decelerating (3m {fmt(c.m(k, 'ann3m_pct'))} vs y/y {fmt(y)})."
                )
            elif (y or 0) > FOMC_PCE_OBJECTIVE + 0.5 or d == "accelerating":
                sec.supporting.append(f"{k} {fmt(y)} y/y with {d} momentum.")
    if c.ok("CPI") and (c.m("CPI", "mom_pct") or 0) < 0:
        sec.contradictory.append(f"Headline CPI {fmt(c.m('CPI', 'mom_pct'), digits=2)} m/m in {c.p('CPI')}.")
    if c.ok("AHE"):
        sec.latest.append(
            f"Average hourly earnings {fmt(c.m('AHE', 'yoy_pct'))} y/y, {fmt(c.m('AHE', 'ann3m_pct'))} 3m ann."
        )
    if c.ok("ULC"):
        sec.latest.append(f"Unit labor costs {fmt(c.m('ULC', 'yoy_pct'))} y/y ({c.p('ULC')}).")
    sec.evidence = [
        c.ev(k, m, f"{k} {lab}", "%")
        for k in ["PCE_PRICE", "PCE_CORE", "CPI_CORE"]
        for m, lab in [("ann3m_pct", "3m ann."), ("yoy_pct", "y/y")]
    ]
    persistent = len(sec.supporting) > len(sec.contradictory)
    breadth = (
        f"; {len(acc)}/{len(avail)} CPI aggregates accelerating ({'broad' if len(acc) >= 3 else 'concentrated'})"
        if avail
        else "; breadth unknown until CPI component data are ingested"
    )
    sec.interpretation = (
        (
            "Inflation is above the objective with persistent momentum"
            if persistent
            else "Inflation signals are mixed"
        )
        + breadth
        + "."
    )
    sec.limitations += [
        "3-month annualized rates are noisy.",
        "CPI and PCE differ in scope and weights (shelter weight is larger in CPI).",
    ]
    sec.research_questions = [
        "Is momentum concentrated in shelter/energy or broad across services and goods?",
        "Are wages and unit labor costs consistent with 2% inflation?",
    ]
    sec.assets = [
        "Fixed income: inflation path drives nominal yields and inflation compensation.",
        "Cash: real return = cash yield minus inflation.",
        "Real assets: replacement-cost and rent inflation.",
    ]
    return _finish(sec, c, INFL_KEYS)


LABOR_KEYS = [
    "PAYROLLS",
    "UNRATE",
    "AHE",
    "CLAIMS_INITIAL",
    "CLAIMS_CONTINUING",
    "LFPR",
    "EPOP_PRIME",
    "AWH",
    "JOLTS_OPENINGS",
    "JOLTS_QUITS_RATE",
]


def labor(c: Ctx) -> Section:
    sec = Section("labor", "D. Labor markets & household finances", "Labor market")
    if not c.ok("PAYROLLS", "UNRATE"):
        sec.unsupported.append("Payrolls/unemployment unavailable: labor assessment withheld.")
        return sec
    p3 = c.m("PAYROLLS", "avg3m_chg")
    last12 = c.t["PAYROLLS"]["mom_chg"].iloc[-12:]
    p12 = float(last12.mean()) if last12.notna().all() else None
    u, u12, sahm = c.v("UNRATE"), c.m("UNRATE", "chg_12m_pp"), c.m("UNRATE", "sahm_pp")
    sec.latest += [
        f"Payrolls {c.p('PAYROLLS')}: {fmt(c.m('PAYROLLS', 'mom_chg'), 'k')} (3m avg {fmt(p3, 'k')}, 12m avg {fmt(p12, 'k')}).",
        f"Unemployment {fmt(u)} ({fmt(u12, 'pp')} over 12m); Sahm indicator {fmt(sahm, 'pp', 2)} "
        f"(threshold {SAHM_THRESHOLD:.2f}).",
    ]
    if c.ok("CLAIMS_INITIAL", "CLAIMS_CONTINUING"):
        ci, cc = c.m("CLAIMS_INITIAL", "avg4w"), c.m("CLAIMS_CONTINUING", "avg4w")
        sec.latest.append(
            f"Initial claims 4-week avg {fmt(ci / 1000 if ci else None, 'n', 0)}k "
            f"({fmt(c.m('CLAIMS_INITIAL', 'yoy_pct'))} y/y); continuing {fmt(cc / 1e6 if cc else None, 'n', 2)}m "
            f"({fmt(c.m('CLAIMS_CONTINUING', 'yoy_pct'))} y/y); week ended {c.p('CLAIMS_INITIAL')}."
        )
        iy = c.m("CLAIMS_INITIAL", "yoy_pct") or 0
        (sec.contradictory if iy > 10 else sec.supporting).append(
            f"Initial claims {fmt(iy)} y/y (4-week avg)."
        )
        if (c.m("CLAIMS_CONTINUING", "yoy_pct") or 0) > 5:
            sec.contradictory.append(
                f"Continuing claims {fmt(c.m('CLAIMS_CONTINUING', 'yoy_pct'))} y/y: slower re-employment."
            )
    for k, lab in [
        ("LFPR", "Participation"),
        ("EPOP_PRIME", "Prime-age employment rate"),
        ("JOLTS_QUITS_RATE", "Quits rate"),
    ]:
        if c.ok(k):
            sec.latest.append(f"{lab} {fmt(c.v(k))} ({fmt(c.m(k, 'chg_12m_pp'), 'pp')} over 12m, {c.p(k)}).")
    if c.ok("JOLTS_OPENINGS"):
        sec.latest.append(
            f"Job openings {fmt(c.v('JOLTS_OPENINGS'), 'n', 0)}k ({fmt(c.m('JOLTS_OPENINGS', 'yoy_pct'))} y/y, 3m avg)."
        )
    if c.ok("AWH"):
        sec.latest.append(
            f"Average weekly hours {fmt(c.v('AWH'), 'n', 1)} ({fmt(c.m('AWH', 'chg_12m_pp'), 'pp')} over 12m)."
        )
    (sec.supporting if (u12 or 0) <= 0 else sec.contradictory).append(
        f"Unemployment {fmt(u12, 'pp')} over 12 months."
    )
    if p3 is not None:
        (sec.contradictory if p3 < 50 else sec.supporting).append(
            f"Payroll growth {fmt(p3, 'k')}/month (3m avg)."
        )
    if sahm is not None and sahm >= SAHM_THRESHOLD:
        sec.contradictory.append("Sahm indicator at/above threshold.")
    sec.context.append(f"Payroll y/y growth {c.pct('PAYROLLS')}.")
    sec.condition = (
        f"Hiring {fmt(p3, 'k')}/month (3m) vs {fmt(p12, 'k')} (12m); unemployment {fmt(u)} "
        f"({fmt(u12, 'pp')} y/y); Sahm {fmt(sahm, 'pp', 2)}."
    )
    sec.interpretation = (
        "Low hiring with low, stable unemployment and low layoffs describes a low-churn labor market. "
        "That is consistent with slower labor-supply growth, but supply cannot be confirmed without "
        "participation and population detail."
        if (p3 or 0) < 75 and (u12 or 0) <= 0.2
        else "Labor market evidence: " + "; ".join((sec.supporting + sec.contradictory)[:3]) + "."
    )
    sec.evidence = [
        c.ev("PAYROLLS", "avg3m_chg", "Payrolls 3m avg", "k"),
        c.ev("UNRATE", "value", "Unemployment rate", "%"),
        c.ev("UNRATE", "sahm_pp", "Sahm indicator", "pp", 2),
        c.ev("CLAIMS_INITIAL", "yoy_pct", "Initial claims y/y", "%"),
    ]
    sec.limitations += [
        "Payrolls are revised twice and benchmarked annually.",
        "Household-survey measures have sampling error of about ±0.2pp.",
    ]
    sec.research_questions = [
        "Is labor supply (participation, immigration) slowing, explaining low hiring with stable unemployment?",
        "Are aggregate hours growing faster than headcount?",
    ]
    sec.assets = [
        "Consumer-facing equities and collectibles demand depend on income growth (hypothesis).",
        "Human capital: aggregate data only; no occupation detail.",
    ]
    return _finish(sec, c, LABOR_KEYS)


HH_KEYS = [
    "DPI_REAL",
    "PCE_REAL",
    "SAVING_RATE",
    "CONSUMER_CREDIT",
    "DELINQ_CONSUMER",
    "MORTGAGE30",
    "AHE",
    "CPI",
]


def household(c: Ctx) -> Section:
    sec = Section("household", "D. Labor markets & household finances", "Household finances")
    if not c.ok("DPI_REAL", "PCE_REAL"):
        sec.unsupported.append("Real income/spending unavailable.")
        return sec
    iy, cy = c.m("DPI_REAL", "yoy_pct"), c.m("PCE_REAL", "yoy_pct")
    sec.latest.append(
        f"Real disposable income {fmt(iy)} y/y vs real spending {fmt(cy)} y/y ({c.p('DPI_REAL')})."
    )
    drivers = []
    if c.ok("SAVING_RATE"):
        sr, sr12 = c.v("SAVING_RATE"), c.m("SAVING_RATE", "chg_12m_pp")
        sec.latest.append(
            f"Saving rate {fmt(sr)} ({fmt(sr12, 'pp')} over 12m); 10-year median "
            f"{fmt(trailing_median(c.t['SAVING_RATE'], 'value'))}; level {c.pct('SAVING_RATE', 'value')}."
        )
        if (sr12 or 0) < -0.3:
            sec.supporting.append(f"Saving rate {fmt(sr12, 'pp')} over 12 months.")
            drivers.append("a lower saving rate")
        else:
            sec.contradictory.append(f"Saving rate {fmt(sr12, 'pp')} over 12 months (not falling).")
    if c.ok("CONSUMER_CREDIT", "PCE_PRICE"):
        cc = c.m("CONSUMER_CREDIT", "yoy_pct")
        real_cc = cc - c.m("PCE_PRICE", "yoy_pct")
        sec.latest.append(
            f"Consumer credit {fmt(cc)} y/y nominal ({fmt(real_cc, 'pp')} after PCE inflation), "
            f"{fmt(c.m('CONSUMER_CREDIT', 'ann3m_pct'))} 3m ann. ({c.p('CONSUMER_CREDIT')})."
        )
        if real_cc > 1:
            sec.supporting.append(f"Real consumer credit growth {fmt(real_cc, 'pp')} y/y.")
            drivers.append("consumer borrowing")
        else:
            sec.contradictory.append(
                f"Real consumer credit growth {fmt(real_cc, 'pp')} y/y (not a funding source in real terms)."
            )
    if c.ok("DELINQ_CONSUMER"):
        d4 = c.m("DELINQ_CONSUMER", "chg_4q_pp")
        sec.latest.append(
            f"Bank consumer-loan delinquency {fmt(c.v('DELINQ_CONSUMER'), digits=2)} "
            f"({fmt(d4, 'pp', 2)} y/y, {c.p('DELINQ_CONSUMER')}; {c.pct('DELINQ_CONSUMER', 'value')})."
        )
        if (d4 or 0) > 0.1:
            sec.contradictory.append(
                f"Consumer delinquency up {fmt(d4, 'pp', 2)} y/y (credit stress building)."
            )
    if c.ok("AHE", "CPI"):
        sec.latest.append(
            f"Real hourly earnings ≈ {fmt(c.m('AHE', 'yoy_pct') - c.m('CPI', 'yoy_pct'), 'pp')} y/y (AHE less CPI)."
        )
    if c.ok("MORTGAGE30"):
        sec.latest.append(
            f"30-year mortgage rate {fmt(c.v('MORTGAGE30'), digits=2)} ({fmt(c.m('MORTGAGE30', 'chg_12m_bp'), 'bp')} y/y)."
        )
    gap = None if iy is None or cy is None else cy - iy
    sec.condition = (
        f"Real spending {'outpacing' if (gap or 0) > 0 else 'trailing'} real income by "
        f"{fmt(abs(gap) if gap is not None else None, 'pp')} y/y."
    )
    sec.interpretation = (
        f"Spending above income is accompanied by {' and '.join(drivers)}; wealth effects are untested."
        if drivers and (gap or 0) > 0
        else "The spending/income gap is not explained by the saving or credit data available; wealth effects "
        "and distribution remain untested."
        if (gap or 0) > 0
        else "Spending is within income growth."
    )
    sec.evidence = [
        c.ev("DPI_REAL", "yoy_pct", "Real DPI y/y", "%"),
        c.ev("PCE_REAL", "yoy_pct", "Real PCE y/y", "%"),
        c.ev("SAVING_RATE", "value", "Saving rate", "%"),
        c.ev("CONSUMER_CREDIT", "yoy_pct", "Consumer credit y/y", "%"),
        c.ev("DELINQ_CONSUMER", "value", "Consumer delinquency", "%", 2),
    ]
    sec.limitations += [
        "Distribution across income groups is not observable (BEA distributional accounts not ingested).",
        "Household net worth (Fed Z.1) not ingested: wealth effects are untested.",
        "Saving rate is a residual and is often revised substantially.",
    ]
    sec.research_questions = [
        "Is the spending/income gap funded by lower saving, credit or wealth?",
        "Is credit stress concentrated (delinquency) even if aggregates look sound?",
    ]
    sec.assets = [
        "Consumer discretionary equities, collectibles and alternatives: demand depends on income vs saving drawdown (hypothesis).",
        "Real estate: affordability at current mortgage rates.",
    ]
    return _finish(sec, c, HH_KEYS)


MON_KEYS = ["FFR_UPPER", "FFR_LOWER", "EFFR", "SOFR", "UST3M", "UST2Y", "PCE_PRICE", "PCE_CORE", "TIPS10Y"]


def monetary(c: Ctx) -> Section:
    sec = Section("monetary", "C. Monetary policy & central banks", "Monetary policy")
    if not c.ok("FFR_UPPER", "FFR_LOWER"):
        sec.unsupported.append("Target range unavailable.")
        return sec
    hi, lo = c.v("FFR_UPPER"), c.v("FFR_LOWER")
    mid = (hi + lo) / 2
    sec.latest.append(
        f"Target range {lo:.2f}-{hi:.2f}% (last change effective {c.p('FFR_UPPER')}; "
        f"{fmt(c.m('FFR_UPPER', 'chg_12m_bp'), 'bp')} over 12m)."
    )
    if c.ok("EFFR"):
        sec.latest.append(
            f"EFFR {fmt(c.v('EFFR'), digits=2)} ({c.p('EFFR')}), {(c.v('EFFR') - lo) * 100:.0f}bp above the bottom of the range."
        )
    if c.ok("SOFR", "EFFR"):
        spread = (c.v("SOFR") - c.v("EFFR")) * 100
        sec.latest.append(f"SOFR {fmt(c.v('SOFR'), digits=2)} ({c.p('SOFR')}); SOFR−EFFR {spread:+.0f}bp.")
    if c.ok("UST3M", "UST2Y"):
        sec.latest.append(
            f"3m bill {fmt(c.v('UST3M'), digits=2)} ({(c.v('UST3M') - mid) * 100:+.0f}bp vs midpoint); "
            f"2y {fmt(c.v('UST2Y'), digits=2)} ({(c.v('UST2Y') - mid) * 100:+.0f}bp vs midpoint)."
        )
    hy, cy = c.m("PCE_PRICE", "yoy_pct"), c.m("PCE_CORE", "yoy_pct")
    if hy is not None and cy is not None:
        sec.latest.append(
            f"Backward-looking real policy rate proxies: midpoint − headline PCE y/y {fmt(mid - hy, 'pp')}; "
            f"midpoint − core PCE y/y {fmt(mid - cy, 'pp')}."
        )
    if c.ok("TIPS10Y"):
        sec.latest.append(
            f"Forward-looking market real rate: 10y TIPS par yield {fmt(c.v('TIPS10Y'), digits=2)} "
            f"({fmt(c.m('TIPS10Y', 'chg_12m_bp'), 'bp')} y/y)."
        )
    chg12 = c.m("FFR_UPPER", "chg_12m_bp") or 0
    sec.condition = (
        f"Target range {lo:.2f}-{hi:.2f}%, {'raised' if chg12 > 0 else 'lowered' if chg12 < 0 else 'unchanged'} "
        f"{fmt(chg12, 'bp')} over 12 months."
    )
    if chg12 > 0:
        sec.supporting.append("Policy rate raised over the past 12 months.")
    if c.ok("UST2Y") and (c.v("UST2Y") - mid) > 0.25:
        sec.supporting.append(
            "2y yield above the policy midpoint (consistent with no near-term easing priced, plus term premium)."
        )
    if c.ok("UST2Y") and (c.m("UST2Y", "chg_1m_bp") or 0) < -10:
        sec.contradictory.append(
            f"2y yield {fmt(c.m('UST2Y', 'chg_1m_bp'), 'bp')} over 1 month after the latest policy move."
        )
    sec.interpretation = (
        f"Policy was {'tightened' if chg12 > 0 else 'eased' if chg12 < 0 else 'unchanged'} over the past year. Whether the "
        "stance is restrictive cannot be established from a positive backward-looking real rate alone: the neutral rate "
        f"is unobservable, and the forward-looking 10y real yield ({fmt(c.v('TIPS10Y'), digits=2)}) reflects "
        "long-horizon expectations and premia rather than the policy stance."
    )
    sec.evidence = [
        c.ev("FFR_UPPER", "value", "Target upper", "%", 2),
        c.ev("EFFR", "value", "EFFR", "%", 2),
        c.ev("UST2Y", "value", "2y yield", "%", 2),
        c.ev("TIPS10Y", "value", "10y TIPS real yield", "%", 2),
    ]
    sec.limitations += [
        "No fed funds futures/OIS: a market-implied policy path cannot be derived.",
        "FOMC statements and SEP projections are not ingested.",
    ]
    sec.research_questions = [
        "What path do markets price for policy (needs futures/OIS)?",
        "Is the neutral rate higher than in the 2010s?",
    ]
    sec.assets = [
        "Cash and short-duration fixed income: yields track the policy rate.",
        "Equities/crypto: real-rate sensitivity (hypothesis).",
    ]
    return _finish(sec, c, MON_KEYS)


CREDIT_KEYS = ["UST2Y", "UST10Y", "UST3M", "UST5Y", "TIPS10Y", "MORTGAGE30", "SLOOS_CI"]


def credit(c: Ctx) -> Section:
    sec = Section("credit", "E. Credit & financial conditions", "Credit and financial conditions")
    if not c.ok("UST2Y", "UST10Y"):
        sec.unsupported.append("Treasury yields unavailable.")
        return sec
    y2, y10 = c.v("UST2Y"), c.v("UST10Y")
    curve = (y10 - y2) * 100
    c3 = f"{(y10 - c.v('UST3M')) * 100:+.0f}bp" if c.ok("UST3M") else "n/a"
    sec.latest.append(
        f"Nominal yields ({c.p('UST10Y')}): 3m {fmt(c.v('UST3M'), digits=2)}, 2y {fmt(y2, digits=2)}, "
        f"5y {fmt(c.v('UST5Y'), digits=2)}, 10y {fmt(y10, digits=2)}; 10y−2y {curve:+.0f}bp, 10y−3m {c3}."
    )
    if c.ok("TIPS10Y"):
        real = c.v("TIPS10Y")
        r12, n12 = c.m("TIPS10Y", "chg_12m_bp"), c.m("UST10Y", "chg_12m_bp")
        be12 = None if r12 is None or n12 is None else n12 - r12
        sec.latest.append(
            f"10y = real (TIPS) {fmt(real, digits=2)} + inflation compensation {fmt(y10 - real, digits=2)}. "
            f"Over 12m: nominal {fmt(n12, 'bp')} = real {fmt(r12, 'bp')} + compensation {fmt(be12, 'bp')}."
        )
        sec.context.append(
            "Inflation compensation = expected inflation + inflation risk premium − TIPS liquidity premium."
        )
        if r12 is not None and be12 is not None and abs(r12) > abs(be12):
            sec.supporting.append(
                f"The 12-month rise in 10y yields is mostly real ({fmt(r12, 'bp')} of {fmt(n12, 'bp')})."
            )
    if c.ok("MORTGAGE30"):
        ms = (c.v("MORTGAGE30") - y10) * 100
        sec.latest.append(
            f"30y mortgage {fmt(c.v('MORTGAGE30'), digits=2)} ({c.p('MORTGAGE30')}); spread to 10y {ms:.0f}bp."
        )
        if c.v("MORTGAGE30") > 7:
            sec.supporting.append(f"Mortgage rates above 7% ({fmt(c.v('MORTGAGE30'), digits=2)}).")
    if c.ok("SLOOS_CI"):
        sl = c.v("SLOOS_CI")
        sec.latest.append(f"SLOOS: net {sl:+.1f}% of banks tightening C&I standards ({c.p('SLOOS_CI')}).")
        (sec.supporting if sl > 0 else sec.contradictory).append(
            f"Bank C&I standards net {sl:+.1f}% tightening."
        )
    if curve > 0:
        sec.contradictory.append(
            f"Curve positively sloped ({curve:+.0f}bp): no inversion-type stress signal."
        )
    sec.condition = (
        f"Financing costs elevated: 10y {fmt(y10, digits=2)}, curve {curve:+.0f}bp"
        + (f", mortgages {fmt(c.v('MORTGAGE30'), digits=2)}" if c.ok("MORTGAGE30") else "")
        + "."
    )
    tightening = c.ok("SLOOS_CI") and c.v("SLOOS_CI") > 0
    sec.interpretation = (
        "Financial conditions are tight in price terms (real yields, mortgage rates) "
        + ("and banks are tightening standards" if tightening else "while bank standards are not tightening")
        + "; corporate credit-spread evidence is missing."
    )
    sec.evidence = [
        c.ev("UST10Y", "value", "10y yield", "%", 2),
        c.ev("TIPS10Y", "value", "10y real yield", "%", 2),
        c.ev("MORTGAGE30", "value", "30y mortgage", "%", 2),
        c.ev("SLOOS_CI", "value", "SLOOS C&I net tightening", "n"),
    ]
    sec.limitations += [
        "Corporate credit spreads are not ingested (no permitted free source verified yet).",
        "No term-premium estimate: yield moves cannot be split into expectations vs premium.",
    ]
    sec.research_questions = ["Is the long end driven by real growth expectations, term premium or supply?"]
    sec.assets = [
        "Fixed income: duration vs cash trade-off with a positive curve.",
        "Real estate: mortgage rates and refinancing risk.",
        "Private markets: acquisition financing costs.",
    ]
    return _finish(sec, c, CREDIT_KEYS)


LIQ_KEYS = ["FED_ASSETS", "RESERVES", "TGA", "ON_RRP", "SOFR", "EFFR"]


def liquidity(c: Ctx) -> Section:
    sec = Section("liquidity", "F. Liquidity & capital flows", "Liquidity")
    if not c.ok("FED_ASSETS", "RESERVES"):
        sec.unsupported.append("H.4.1 balance-sheet data unavailable.")
        return sec
    for k, lab in [
        ("FED_ASSETS", "Fed total assets"),
        ("RESERVES", "Reserve balances"),
        ("TGA", "Treasury General Account"),
        ("ON_RRP", "Reverse repo (others)"),
    ]:
        if c.ok(k):
            sec.latest.append(
                f"{lab} {fmt(c.v(k), 'lvl$bn')} ({c.p(k)}): {fmt(c.m(k, 'chg_13w'), '$bn')} over 13w, "
                f"{fmt(c.m(k, 'chg_52w'), '$bn')} over 52w."
            )
    a52, r52 = c.m("FED_ASSETS", "chg_52w"), c.m("RESERVES", "chg_52w")
    if a52 is not None:
        (sec.supporting if a52 < 0 else sec.contradictory).append(
            f"Fed balance sheet {fmt(a52, '$bn')} over 52w."
        )
    if r52 is not None:
        (sec.supporting if r52 < 0 else sec.contradictory).append(f"Reserves {fmt(r52, '$bn')} over 52w.")
    if c.ok("SOFR", "EFFR"):
        spread = (c.v("SOFR") - c.v("EFFR")) * 100
        (sec.supporting if spread > 3 else sec.contradictory).append(f"SOFR−EFFR {spread:+.0f}bp.")
    sec.condition = f"Fed assets {fmt(a52, '$bn')} y/y; reserves {fmt(c.v('RESERVES'), 'lvl$bn')} ({fmt(r52, '$bn')} y/y)."
    sec.interpretation = (
        "Liquidity is described component by component, with no composite formula. Reserves are the most "
        "direct gauge. TGA and RRP shifts change reserves for a given balance-sheet size."
    )
    sec.evidence = [
        c.ev("FED_ASSETS", "chg_52w", "Fed assets 52w change", "$bn"),
        c.ev("RESERVES", "value", "Reserves", "lvl$bn"),
        c.ev("TGA", "value", "TGA", "lvl$bn"),
        c.ev("ON_RRP", "value", "RRP (others)", "lvl$bn"),
    ]
    sec.limitations += [
        "H.4.1 history currently starts in Dec 2021 (DDP served a partial history); it extends on later refreshes.",
        "Wednesday levels are noisy around month-end, tax dates and quarter-end.",
        "Money market fund, ETF and international flow data are not ingested.",
    ]
    sec.research_questions = [
        "At what reserve level does repo pressure appear?",
        "How do TGA rebuilds affect funding rates?",
    ]
    sec.assets = ["Crypto and high-beta assets: liquidity sensitivity is a hypothesis requiring evidence."]
    return _finish(sec, c, LIQ_KEYS)


DESKS = [growth, inflation, labor, household, monetary, credit, liquidity]


# ---------------------------------------------------------------- assemble
def inputs_hash(store: Store, as_of: datetime | None) -> str:
    h = hashlib.sha256()
    for key in sorted(i.key for i in INDICATORS):
        df = store.series(key, as_of=as_of)
        h.update(key.encode())
        h.update(df[["period", "value"]].to_csv(index=False).encode())
    return h.hexdigest()


def context(store: Store, as_of: datetime | None = None, today: date | None = None) -> Ctx:
    built = build_all(store, as_of=as_of, today=today)
    return Ctx({k: v[0] for k, v in built.items()}, {k: v[1] for k, v in built.items()})


def assess(
    store: Store, as_of: datetime | None = None, today: date | None = None, ctx: Ctx | None = None
) -> dict:
    data_as_of = as_of or store.data_as_of()
    if data_as_of is None:
        raise RuntimeError("No observations stored. Run `macro refresh` first.")
    c = ctx or context(store, as_of, today)
    sections = [d(c) for d in DESKS]
    snaps = c.s
    created = utcnow()
    payload = {
        "assessment_id": f"us-observatory-{created:%Y%m%dT%H%M%S}",
        "schema_version": "2",
        "producer": "macro-research-lab",
        "record_type": "economic_assessment",
        "geography": "US",
        "question": QUESTION,
        "created_at": created,
        "data_as_of": data_as_of,
        "methodology_version": METHODOLOGY_VERSION,
        "inputs_sha256": inputs_hash(store, as_of),
        "summary": [
            f"{s.title}: {s.condition} [confidence: {s.confidence}]" for s in sections if s.condition
        ],
        "sections": [s.__dict__ for s in sections],
        "data_quality": {
            "not_current": [
                f"{s.key}: {s.freshness}"
                for s in snaps.values()
                if s.available and s.freshness not in ("current", "event-driven")
            ],
            "unavailable": [s.key for s in snaps.values() if not s.available],
            "missing_recent_periods": {s.key: s.missing_recent for s in snaps.values() if s.missing_recent},
            "latest_values_forward_observed": sum(
                1 for s in snaps.values() if s.latest_change_kind in ("new", "revision")
            ),
            "latest_values_total": sum(1 for s in snaps.values() if s.available),
            "point_in_time_note": (
                "History was loaded at first contact and is latest-vintage, not point-in-time. Values first seen by "
                "routine refreshes after that are forward-observed (first_seen_at is an upper bound on publication)."
            ),
        },
        "known_gaps": KNOWN_GAPS,
        "sources": {src.value: SOURCE_NAMES[src] for src in Source},
        "attribution": sorted(set(ATTRIBUTION.values())),
        "snapshots": {k: v.to_dict() for k, v in snaps.items()},
        "advisory_only": True,
    }
    return json.loads(json.dumps(payload, default=str))
