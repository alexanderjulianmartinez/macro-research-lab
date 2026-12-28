"""Scenario assessment (methodology `scenarios-v1`).

Four hypothetical scenarios, each defined by explicit conditions. Current evidence is checked against each condition
from stored data and labelled supports / contradicts / unavailable. The tally of conditions is shown as a count,
NOT a probability: conditions are unweighted and not independent, and no defensible method for numerical
probabilities exists here. No asset-return forecasts.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from macro_lab.research import tools as T
from macro_lab.store import Store

SCENARIOS_VERSION = "scenarios-v1"


def _v(store: Store, key: str, col: str = "value") -> float | None:
    f = T.frame(store, key)
    if f.empty or col not in f:
        return None
    s = f[col].dropna()
    return None if s.empty else float(s.iloc[-1])


@dataclass(frozen=True)
class Condition:
    text: str
    test: Callable[[dict], bool | None]  # True supports, False contradicts, None unavailable
    evidence: Callable[[dict], str]


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    title: str
    assumptions: str
    growth: str
    inflation: str
    labor: str
    policy: str
    nominal_rates: str
    real_rates: str
    credit_liquidity: str
    transmission: str
    conditions: tuple[Condition, ...]
    strengthen: str
    weaken: str


def snapshot(store: Store) -> dict:
    return {
        "gdp_yoy": _v(store, "GDP", "yoy_pct"),
        "gdp_saar": _v(store, "GDP", "qoq_saar_pct"),
        "pay_3m": _v(store, "PAYROLLS", "avg3m_chg"),
        "unrate_12m": _v(store, "UNRATE", "chg_12m_pp"),
        "sahm": _v(store, "UNRATE", "sahm_pp"),
        "core_yoy": _v(store, "PCE_CORE", "yoy_pct"),
        "core_3m": _v(store, "PCE_CORE", "ann3m_pct"),
        "head_yoy": _v(store, "PCE_PRICE", "yoy_pct"),
        "claims_yoy": _v(store, "CLAIMS_INITIAL", "yoy_pct"),
        "tips": _v(store, "TIPS10Y"),
        "tips_12m": _v(store, "TIPS10Y", "chg_12m_bp"),
        "ust10_12m": _v(store, "UST10Y", "chg_12m_bp"),
        "ffr_upper": _v(store, "FFR_UPPER"),
        "sloos": _v(store, "SLOOS_CI"),
        "starts_yoy": _v(store, "HOUSING_STARTS", "yoy_pct"),
        "real_inc_yoy": _v(store, "REAL_PI_EX_TRANSFERS", "yoy_pct"),
        "saving": _v(store, "SAVING_RATE"),
    }


def _cmp(x, f):
    return None if x is None else bool(f(x))


def _fmt(x, d=1, u=""):
    return "n/a" if x is None else f"{x:+.{d}f}{u}" if u in ("pp", "bp") else f"{x:.{d}f}{u}"


C = Condition
GROWTH_ABOVE_TREND = C(
    "Real GDP growth at or above ~2% y/y (roughly the CBO-estimated long-run potential range)",
    lambda s: _cmp(s["gdp_yoy"], lambda x: x >= 2.0),
    lambda s: f"GDP {_fmt(s['gdp_yoy'])}% y/y",
)
GROWTH_POSITIVE_BELOW = C(
    "Real GDP growth positive but below ~2% y/y",
    lambda s: _cmp(s["gdp_yoy"], lambda x: 0 < x < 2.0),
    lambda s: f"GDP {_fmt(s['gdp_yoy'])}% y/y",
)
GROWTH_WEAK = C(
    "Real GDP growth near or below zero y/y",
    lambda s: _cmp(s["gdp_yoy"], lambda x: x <= 0.5),
    lambda s: f"GDP {_fmt(s['gdp_yoy'])}% y/y",
)
CORE_ABOVE_TARGET = C(
    "Core PCE inflation clearly above the FOMC's 2% objective (≥ 2.5% y/y)",
    lambda s: _cmp(s["core_yoy"], lambda x: x >= 2.5),
    lambda s: f"core PCE {_fmt(s['core_yoy'])}% y/y",
)
CORE_NOT_FALLING = C(
    "Core PCE momentum not decelerating (3m annualized ≥ y/y)",
    lambda s: None if s["core_3m"] is None or s["core_yoy"] is None else s["core_3m"] >= s["core_yoy"],
    lambda s: f"core 3m {_fmt(s['core_3m'])}% vs y/y {_fmt(s['core_yoy'])}%",
)
CORE_FALLING = C(
    "Core PCE momentum decelerating (3m annualized < y/y)",
    lambda s: None if s["core_3m"] is None or s["core_yoy"] is None else s["core_3m"] < s["core_yoy"],
    lambda s: f"core 3m {_fmt(s['core_3m'])}% vs y/y {_fmt(s['core_yoy'])}%",
)
LABOR_STABLE = C(
    "Unemployment rate broadly stable (12m change < +0.3pp) and Sahm indicator < 0.30pp",
    lambda s: (
        None if s["unrate_12m"] is None or s["sahm"] is None else s["unrate_12m"] < 0.3 and s["sahm"] < 0.3
    ),
    lambda s: f"UR {_fmt(s['unrate_12m'], 1, 'pp')} over 12m; Sahm {_fmt(s['sahm'], 2, 'pp')}",
)
LABOR_WEAKENING = C(
    "Labor market deteriorating (Sahm indicator ≥ 0.30pp or claims ≥ +10% y/y)",
    lambda s: (
        None
        if s["sahm"] is None and s["claims_yoy"] is None
        else (s["sahm"] or 0) >= 0.3 or (s["claims_yoy"] or 0) >= 10
    ),
    lambda s: f"Sahm {_fmt(s['sahm'], 2, 'pp')}; claims {_fmt(s['claims_yoy'], 1)}% y/y",
)
REAL_YIELDS_RISING = C(
    "Long real yields rising (10y TIPS higher than 12 months ago)",
    lambda s: _cmp(s["tips_12m"], lambda x: x > 0),
    lambda s: f"10y TIPS {_fmt(s['tips_12m'], 0, 'bp')} over 12m",
)
REAL_YIELDS_FALLING = C(
    "Long real yields falling (10y TIPS lower than 12 months ago)",
    lambda s: _cmp(s["tips_12m"], lambda x: x < 0),
    lambda s: f"10y TIPS {_fmt(s['tips_12m'], 0, 'bp')} over 12m",
)
CREDIT_TIGHTENING = C(
    "Banks tightening business lending standards (SLOOS C&I net % > 0)",
    lambda s: _cmp(s["sloos"], lambda x: x > 0),
    lambda s: f"SLOOS C&I net {_fmt(s['sloos'], 1)}%",
)
CREDIT_EASING = C(
    "Bank business lending standards easing or unchanged (SLOOS C&I net % ≤ 0)",
    lambda s: _cmp(s["sloos"], lambda x: x <= 0),
    lambda s: f"SLOOS C&I net {_fmt(s['sloos'], 1)}%",
)
HOUSING_CONTRACTING = C(
    "Housing construction contracting (starts 3m avg lower y/y)",
    lambda s: _cmp(s["starts_yoy"], lambda x: x < 0),
    lambda s: f"starts {_fmt(s['starts_yoy'], 1)}% y/y",
)
INCOME_GROWING = C(
    "Real income excluding transfers growing y/y",
    lambda s: _cmp(s["real_inc_yoy"], lambda x: x > 0),
    lambda s: f"real income ex transfers {_fmt(s['real_inc_yoy'], 1)}% y/y",
)

SCENARIOS = [
    Scenario(
        "expansion-persistent-inflation",
        "Expansion with persistent inflation",
        "Demand stays strong (fiscal support, wealth, investment); supply does not expand fast enough to bring "
        "inflation back to 2%.",
        "At or above trend.",
        "Core inflation stays well above 2% with no sustained deceleration.",
        "Tight; unemployment stable or falling, wage growth firm.",
        "Policy held restrictive for longer or tightened further.",
        "Higher or rising, especially at the front end.",
        "Elevated; possibly rising.",
        "Credit available; financial conditions not binding.",
        "Higher discount rates and cash yields; nominal bonds lose real value; real assets and pricing-power "
        "businesses relatively favored in theory (see cross-asset report).",
        (
            GROWTH_ABOVE_TREND,
            CORE_ABOVE_TARGET,
            CORE_NOT_FALLING,
            LABOR_STABLE,
            REAL_YIELDS_RISING,
            INCOME_GROWING,
        ),
        "Core PCE 3m annualized staying above y/y for several months; firm payrolls; services inflation broadening.",
        "Core momentum decelerating, rising unemployment, or falling real yields.",
    ),
    Scenario(
        "soft-landing",
        "Soft landing",
        "Inflation returns toward 2% while growth slows modestly and unemployment rises only slightly.",
        "Near or slightly below trend.",
        "Core inflation decelerating toward 2%.",
        "Gradual cooling without layoffs; unemployment broadly stable.",
        "Gradual normalization (cuts) as inflation falls.",
        "Stable to lower.",
        "Stable to lower.",
        "Credit standards stable or easing.",
        "Lower real yields support long-duration assets in theory; cash yields decline.",
        (
            GROWTH_POSITIVE_BELOW,
            CORE_FALLING,
            LABOR_STABLE,
            REAL_YIELDS_FALLING,
            CREDIT_EASING,
            INCOME_GROWING,
        ),
        "Sustained core disinflation with stable unemployment and positive real income growth.",
        "Re-acceleration of core inflation, or a rising Sahm indicator.",
    ),
    Scenario(
        "slowdown-recession",
        "Slowdown or recession",
        "Tight financial conditions and/or a demand shock reduce activity; layoffs rise.",
        "Weak or contracting.",
        "Decelerating with lower demand (with lags).",
        "Deteriorating; unemployment rising, claims up.",
        "Easing in response.",
        "Falling, especially the front end; curve steepens.",
        "Falling as growth expectations decline.",
        "Tighter standards, rising delinquencies.",
        "Earnings and rents under pressure; high-quality duration and cash relatively defensive in theory; credit "
        "and leverage-sensitive assets most exposed.",
        (
            GROWTH_WEAK,
            LABOR_WEAKENING,
            CORE_FALLING,
            CREDIT_TIGHTENING,
            HOUSING_CONTRACTING,
            REAL_YIELDS_FALLING,
        ),
        "Sahm indicator rising toward 0.5pp, claims rising, negative real income growth, tightening credit.",
        "Firm payrolls and claims, re-accelerating activity.",
    ),
    Scenario(
        "stagflation",
        "Stagflation",
        "A supply shock or persistent inflation coincides with weakening activity.",
        "Weak.",
        "Above target and not decelerating.",
        "Deteriorating.",
        "Constrained: inflation limits easing.",
        "Elevated.",
        "Ambiguous: real yields may rise or fall.",
        "Tightening.",
        "Both nominal bonds and earnings-sensitive assets under pressure in theory; real assets mixed.",
        (
            GROWTH_WEAK,
            CORE_ABOVE_TARGET,
            CORE_NOT_FALLING,
            LABOR_WEAKENING,
            CREDIT_TIGHTENING,
            HOUSING_CONTRACTING,
        ),
        "Weak growth with core inflation momentum still rising.",
        "Either inflation decelerating clearly or growth re-accelerating.",
    ),
]


def assess(store: Store) -> list[dict]:
    s = snapshot(store)
    out = []
    for sc in SCENARIOS:
        rows = []
        for c in sc.conditions:
            res = c.test(s)
            rows.append(
                {
                    "condition": c.text,
                    "result": {True: "supports", False: "contradicts", None: "unavailable"}[res],
                    "evidence": c.evidence(s),
                }
            )
        out.append(
            {
                "scenario_id": sc.scenario_id,
                "title": sc.title,
                "supports": sum(r["result"] == "supports" for r in rows),
                "contradicts": sum(r["result"] == "contradicts" for r in rows),
                "unavailable": sum(r["result"] == "unavailable" for r in rows),
                "conditions": rows,
                "scenario": sc,
            }
        )
    return out


def render(results: list[dict], as_of) -> str:
    out = [
        "# Scenario assessment",
        "",
        f"Methodology `{SCENARIOS_VERSION}` · data as of {as_of} UTC. Four **hypothetical** scenarios with explicit "
        "conditions, checked against observed data. Counts of supporting and contradicting conditions are **not "
        "probabilities**: conditions are unweighted, overlap, and are judged on latest (revisable) data. No "
        "asset-return forecasts and no allocation recommendations.",
        "",
        "| Scenario | Conditions supported | Contradicted | Unavailable |",
        "|---|---|---|---|",
    ]
    for r in results:
        out.append(f"| {r['title']} | {r['supports']} | {r['contradicts']} | {r['unavailable']} |")
    for r in results:
        sc: Scenario = r["scenario"]
        out += [
            "",
            f"## {sc.title}",
            "",
            f"**Assumptions:** {sc.assumptions}",
            "",
            "| Dimension | Description |",
            "|---|---|",
            f"| Growth | {sc.growth} |",
            f"| Inflation | {sc.inflation} |",
            f"| Labor | {sc.labor} |",
            f"| Policy | {sc.policy} |",
            f"| Nominal rates | {sc.nominal_rates} |",
            f"| Real rates | {sc.real_rates} |",
            f"| Credit & liquidity | {sc.credit_liquidity} |",
            f"| Transmission | {sc.transmission} |",
            "",
            "**Current evidence**",
            "",
            "| Condition | Result | Evidence |",
            "|---|---|---|",
        ]
        out += [f"| {c['condition']} | {c['result']} | {c['evidence']} |" for c in r["conditions"]]
        out += ["", f"- **Would strengthen:** {sc.strengthen}", f"- **Would weaken:** {sc.weaken}"]
    out += [
        "",
        "## Limitations",
        "",
        "- Condition cut-offs (2% growth, 2.5% core PCE, 0.3pp Sahm, 10% claims) are reference points for "
        "classification, not estimated thresholds; changing them changes the counts.",
        "- Scenarios are not mutually exclusive or exhaustive; the economy can move between them.",
        "- No market-implied expectations or consensus forecasts are used (none are ingested).",
        "",
    ]
    return "\n".join(out)
