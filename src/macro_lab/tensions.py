"""Research tensions A-D: deterministic evidence tables with explicit limitations.

Each tension lists what the stored data show, which explanations the data are consistent with, what they cannot
test, and a status: `partially addressed` when at least one candidate explanation is measurable, `unresolved`
when the decisive data are missing. Nothing here estimates causal effects. AI/automation is not assumed as an
explanation for anything; it is listed only as an untested candidate where relevant.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pandas as pd

from macro_lab.assessment import Ctx, direction, fmt


@dataclass
class Row:
    metric: str
    value: str
    period: str
    source: str


@dataclass
class Tension:
    key: str
    title: str
    question: str
    evidence: list[Row] = field(default_factory=list)
    consistent_with: list[str] = field(default_factory=list)
    not_supported: list[str] = field(default_factory=list)
    cannot_test: list[str] = field(default_factory=list)
    status: str = "unresolved"
    next_steps: list[str] = field(default_factory=list)


def _row(c: Ctx, key: str, measure: str, label: str, unit: str = "%", digits: int = 1) -> Row | None:
    if not c.ok(key):
        return None
    v = c.v(key) if measure == "value" else c.m(key, measure)
    return Row(label, fmt(v, unit, digits), c.p(key), c.s[key].source.upper())


def _add(t: Tension, *rows: Row | None) -> None:
    t.evidence += [r for r in rows if r is not None]


def _yoy(series: pd.Series) -> float | None:
    s = series.dropna()
    if len(s) < 13:
        return None
    last, past = s.index[-1], s.index[-1] - pd.DateOffset(months=12)
    if past not in s.index:
        return None
    return float((s[last] / s[past] - 1) * 100)


def gdp_vs_payrolls(c: Ctx) -> Tension:
    t = Tension(
        "A",
        "Strong GDP vs weak payroll growth",
        "Why is real GDP growing solidly while payroll growth is weak?",
    )
    _add(
        t,
        _row(c, "GDP", "qoq_saar_pct", "Real GDP, q/q annualized"),
        _row(c, "GDP", "yoy_pct", "Real GDP, y/y"),
        _row(c, "PAYROLLS", "yoy_pct", "Payroll employment, y/y"),
        _row(c, "PAYROLLS", "avg3m_chg", "Payrolls, 3m avg change", "k"),
    )
    gy, py = c.m("GDP", "yoy_pct"), c.m("PAYROLLS", "yoy_pct")
    if gy is not None and py is not None:
        t.evidence.append(
            Row(
                "Output growth minus payroll growth (crude output-per-job proxy)",
                fmt(gy - py, "pp"),
                f"{c.p('GDP')} vs {c.p('PAYROLLS')}",
                "derived",
            )
        )
    if c.ok("AWH", "PAYROLLS"):
        hours = (c.t["PAYROLLS"]["value"] * c.t["AWH"]["value"]).dropna()
        hy = _yoy(hours)
        t.evidence.append(
            Row("Aggregate weekly hours proxy (payrolls x AWH), y/y", fmt(hy), c.p("AWH"), "BLS, derived")
        )
        if hy is not None and py is not None and hy > py + 0.2:
            t.consistent_with.append("Hours per worker rising: labor input growing faster than headcount.")
    else:
        t.cannot_test.append(
            "Hours worked (average weekly hours not yet ingested): output per hour cannot be derived."
        )
    if c.ok("PRODUCTIVITY"):
        _add(t, _row(c, "PRODUCTIVITY", "yoy_pct", "Nonfarm business labor productivity, y/y"))
        if (c.m("PRODUCTIVITY", "yoy_pct") or 0) > 2:
            t.consistent_with.append("Measured productivity growth above its long-run ~1.5-2% pace.")
    else:
        t.cannot_test.append(
            "Official productivity (BLS PRS85006093) not yet ingested; next BLS refresh adds it."
        )
    contrib = ["GDPC_PCE", "GDPC_EQUIP", "GDPC_IPP", "GDPC_INVENTORIES", "GDPC_NETEXP", "GDPC_GOV"]
    if c.ok(*contrib):
        for k, lab in zip(
            contrib,
            ["consumption", "equipment", "IP products", "inventories", "net exports", "government"],
            strict=True,
        ):
            _add(t, _row(c, k, "value", f"Contribution to real GDP growth: {lab}", "pp", 2))
            _add(t, _row(c, k, "avg4q", f"  4-quarter average contribution: {lab}", "pp", 2))
        capex = c.v("GDPC_EQUIP") + c.v("GDPC_IPP")
        if capex > 1.0:
            t.consistent_with.append(
                f"Capital-intensive composition: equipment + IP products contributed {capex:+.2f}pp; "
                "investment-led growth needs fewer workers per unit of output (mechanism untested)."
            )
        if abs(c.v("GDPC_INVENTORIES")) > 1.0 or abs(c.v("GDPC_NETEXP")) > 1.0:
            t.consistent_with.append(
                "Large inventory and trade swings: quarterly GDP is distorted by volatile components "
                "that do not require hiring."
            )
    if c.ok("CORP_PROFITS"):
        _add(t, _row(c, "CORP_PROFITS", "yoy_pct", "Corporate profits, y/y (nominal)"))
    if c.ok("CLAIMS_INITIAL"):
        _add(t, _row(c, "CLAIMS_INITIAL", "yoy_pct", "Initial claims, 4-week avg y/y"))
        if (c.m("CLAIMS_INITIAL", "yoy_pct") or 0) < 0:
            t.not_supported.append("Rising layoffs: initial claims are lower than a year ago.")
    t.cannot_test += [
        "Sector composition of payrolls and output (industry detail not ingested).",
        "Labor supply (immigration, population controls): payroll weakness from supply vs demand cannot be separated.",
        "Measurement: GDP and payrolls are revised; benchmark revisions to payrolls can be large. Historical vintages are "
        "not stored, so the size of past revisions cannot be measured yet.",
        "Lags: whether hiring follows output with a delay needs a longer forward-observed history.",
        "AI/automation: not assumed; no data here measure it.",
    ]
    t.status = "partially addressed" if t.consistent_with else "unresolved"
    t.next_steps = [
        "Compute output per hour once AWH and productivity are ingested (next BLS refresh).",
        "Add CES industry payrolls to compare sectors driving GDP vs hiring.",
        "Ingest BLS CES vintages (cesvin) to measure payroll revision size.",
    ]
    return t


def consumption_vs_income(c: Ctx) -> Tension:
    t = Tension(
        "B", "Consumption vs income", "How is real consumption growing faster than real disposable income?"
    )
    _add(
        t,
        _row(c, "PCE_REAL", "yoy_pct", "Real PCE, y/y"),
        _row(c, "DPI_REAL", "yoy_pct", "Real disposable income, y/y"),
        _row(c, "SAVING_RATE", "value", "Personal saving rate"),
        _row(c, "SAVING_RATE", "chg_12m_pp", "Saving rate, 12m change", "pp"),
        _row(c, "PCE_GOODS_REAL", "yoy_pct", "Real goods spending, y/y"),
        _row(c, "PCE_SERVICES_REAL", "yoy_pct", "Real services spending, y/y"),
        _row(c, "CONSUMER_CREDIT", "yoy_pct", "Consumer credit outstanding, y/y (nominal)"),
        _row(c, "DELINQ_CONSUMER", "value", "Consumer-loan delinquency rate, banks", "%", 2),
        _row(c, "DELINQ_CONSUMER", "chg_4q_pp", "Delinquency, change over 4 quarters", "pp", 2),
    )
    if c.ok("SAVING_RATE") and (c.m("SAVING_RATE", "chg_12m_pp") or 0) < -0.3:
        t.consistent_with.append(
            f"Lower saving: the saving rate changed {fmt(c.m('SAVING_RATE', 'chg_12m_pp'), 'pp')} over 12 months to "
            f"{fmt(c.v('SAVING_RATE'))} ({c.pct('SAVING_RATE', 'value')}). This is the arithmetic "
            "counterpart of spending above income, not an explanation of why."
        )
    if c.ok("CONSUMER_CREDIT", "PCE_PRICE"):
        real_cc = c.m("CONSUMER_CREDIT", "yoy_pct") - c.m("PCE_PRICE", "yoy_pct")
        t.evidence.append(
            Row(
                "Consumer credit, y/y less PCE inflation",
                fmt(real_cc, "pp"),
                c.p("CONSUMER_CREDIT"),
                "derived",
            )
        )
        (t.consistent_with if real_cc > 1 else t.not_supported).append(
            f"Borrowing as the funding source: real consumer credit growth is {fmt(real_cc, 'pp')} y/y."
        )
    if c.ok("PCE_GOODS_REAL", "PCE_SERVICES_REAL"):
        g, s = c.m("PCE_GOODS_REAL", "yoy_pct"), c.m("PCE_SERVICES_REAL", "yoy_pct")
        t.consistent_with.append(
            f"Composition: goods {fmt(g)} vs services {fmt(s)} real growth y/y "
            f"({'goods-led' if g > s else 'services-led'})."
        )
    t.cannot_test += [
        "Wealth effects: household net worth (Fed Z.1) is not ingested.",
        "Income groups: whether higher-income households drive spending needs BEA distributional accounts.",
        "Saving-rate revisions: the saving rate is a residual and is often revised substantially "
        "(annual updates can change it by more than 1pp).",
    ]
    t.status = "partially addressed" if t.consistent_with else "unresolved"
    t.next_steps = [
        "Ingest Fed Z.1 household net worth (quarterly, public domain) to test wealth effects.",
        "Track saving-rate revisions forward (BEA archive vintages would measure past revisions).",
    ]
    return t


def inflation_persistence(c: Ctx) -> Tension:
    t = Tension(
        "C", "Inflation persistence", "Is inflation persistent, and is the pressure broad or concentrated?"
    )
    for k, lab in [
        ("PCE_PRICE", "Headline PCE"),
        ("PCE_CORE", "Core PCE"),
        ("CPI_CORE", "Core CPI"),
        ("CPI_SHELTER", "CPI shelter"),
        ("CPI_SERV_EX_ENERGY", "CPI services less energy"),
        ("CPI_CORE_GOODS", "CPI core goods"),
        ("CPI_ENERGY", "CPI energy"),
        ("PPI_FD", "PPI final demand"),
        ("AHE", "Average hourly earnings"),
        ("ULC", "Unit labor costs"),
    ]:
        _add(t, _row(c, k, "ann3m_pct", f"{lab}, 3m annualized"), _row(c, k, "yoy_pct", f"{lab}, y/y"))
    if c.ok("PCE_PRICE", "PCE_CORE"):
        gap = c.m("PCE_PRICE", "yoy_pct") - c.m("PCE_CORE", "yoy_pct")
        t.evidence.append(
            Row(
                "Headline minus core PCE, y/y (food + energy contribution proxy)",
                fmt(gap, "pp"),
                c.p("PCE_PRICE"),
                "derived",
            )
        )
        if gap > 0.3:
            t.consistent_with.append(
                f"Energy/food adding to headline: headline exceeds core by {fmt(gap, 'pp')}."
            )
        d = direction(c.m("PCE_CORE", "ann3m_pct"), c.m("PCE_CORE", "yoy_pct"))
        if (c.m("PCE_CORE", "yoy_pct") or 0) >= 3 and d != "decelerating":
            t.consistent_with.append(
                f"Persistence in core: core PCE {fmt(c.m('PCE_CORE', 'yoy_pct'))} y/y, momentum {d}."
            )
    if c.ok("AHE", "CPI"):
        real_w = c.m("AHE", "yoy_pct") - c.m("CPI", "yoy_pct")
        t.evidence.append(
            Row("Real hourly earnings (AHE less CPI), y/y", fmt(real_w, "pp"), c.p("AHE"), "derived")
        )
        if real_w < 0:
            t.not_supported.append(
                f"Wage-led inflation: wages ({fmt(c.m('AHE', 'yoy_pct'))}) trail prices; real wages {fmt(real_w, 'pp')}."
            )
    comps = ["CPI_SHELTER", "CPI_SERV_EX_ENERGY", "CPI_CORE_GOODS", "CPI_ENERGY"]
    avail = [k for k in comps if c.ok(k)]
    if len(avail) >= 3:
        acc = [k for k in avail if direction(c.m(k, "ann3m_pct"), c.m(k, "yoy_pct")) == "accelerating"]
        t.consistent_with.append(
            f"Breadth: {len(acc)} of {len(avail)} CPI aggregates accelerating ({', '.join(acc) or 'none'})."
        )
    else:
        t.cannot_test.append(
            "Breadth across shelter, services, core goods and energy: CPI components not yet ingested "
            "(added to the registry; loaded on the next BLS refresh)."
        )
    t.cannot_test += [
        "Supply vs demand decomposition (e.g. SF Fed method) needs PCE component detail not ingested.",
        "Trimmed-mean / median measures (Dallas, Cleveland Fed) not ingested.",
        "Tariff pass-through cannot be identified from aggregates.",
    ]
    t.status = "partially addressed" if len(avail) >= 3 else "unresolved"
    t.next_steps = [
        "After the BLS refresh, rerun with CPI components, PPI and ULC.",
        "Consider Dallas Fed trimmed-mean PCE (verify terms) as a breadth measure.",
    ]
    return t


def policy_vs_curve(c: Ctx) -> Tension:
    t = Tension(
        "D",
        "Policy tightening vs the yield curve",
        "Why have longer yields and the curve not responded to 2026 policy hikes as a pure expectations view implies?",
    )
    _add(
        t,
        _row(c, "FFR_UPPER", "chg_12m_bp", "Target range upper, 12m change", "bp"),
        _row(c, "UST3M", "value", "3m bill", "%", 2),
        _row(c, "UST2Y", "value", "2y", "%", 2),
        _row(c, "UST10Y", "value", "10y", "%", 2),
        _row(c, "UST2Y", "chg_1m_bp", "2y, 1m change", "bp"),
        _row(c, "UST10Y", "chg_1m_bp", "10y, 1m change", "bp"),
        _row(c, "TIPS10Y", "value", "10y real (TIPS)", "%", 2),
        _row(c, "TIPS10Y", "chg_12m_bp", "10y real, 12m change", "bp"),
        _row(c, "UST10Y", "chg_12m_bp", "10y nominal, 12m change", "bp"),
    )
    if c.ok("UST10Y", "UST2Y"):
        t.evidence.append(
            Row("10y-2y", fmt((c.v("UST10Y") - c.v("UST2Y")) * 100, "bp"), c.p("UST10Y"), "derived")
        )
    if c.ok("UST10Y", "TIPS10Y"):
        be = c.v("UST10Y") - c.v("TIPS10Y")
        n12, r12 = c.m("UST10Y", "chg_12m_bp"), c.m("TIPS10Y", "chg_12m_bp")
        t.evidence.append(
            Row("10y inflation compensation (nominal - TIPS)", fmt(be, "%", 2), c.p("TIPS10Y"), "derived")
        )
        if n12 is not None and r12 is not None:
            t.evidence.append(
                Row("10y inflation compensation, 12m change", fmt(n12 - r12, "bp"), c.p("TIPS10Y"), "derived")
            )
            if r12 > 0 and abs(r12) >= abs(n12 - r12):
                t.consistent_with.append(
                    f"Real-rate repricing: the 10y real yield rose {fmt(r12, 'bp')} over 12 months, "
                    f"more than inflation compensation ({fmt(n12 - r12, 'bp')}). Long rates did tighten in "
                    "real terms; that could reflect real growth expectations, term premium or supply."
                )
            if n12 - r12 < 0:
                t.consistent_with.append(
                    "Inflation compensation fell: consistent with markets viewing hikes as credible "
                    "against inflation (or a lower inflation risk premium; the two cannot be separated)."
                )
    if c.ok("UST2Y", "FFR_UPPER", "FFR_LOWER"):
        mid = (c.v("FFR_UPPER") + c.v("FFR_LOWER")) / 2
        t.evidence.append(
            Row("2y minus policy midpoint", fmt((c.v("UST2Y") - mid) * 100, "bp"), c.p("UST2Y"), "derived")
        )
    t.cannot_test += [
        "Expected policy path: no fed funds futures/OIS; a precise market-implied path cannot be "
        "derived from Treasury yields alone (term premia contaminate every maturity).",
        "Term premium: no ACM/KW estimate ingested.",
        "Treasury supply and investor positioning: auction sizes and CFTC/positioning data not ingested.",
    ]
    t.status = "partially addressed" if t.consistent_with else "unresolved"
    t.next_steps = [
        "Evaluate NY Fed ACM term premium (terms) and Treasury auction results (fiscaldata, public domain).",
        "Identify a permitted source for market-implied policy expectations.",
    ]
    return t


TENSIONS = [gdp_vs_payrolls, consumption_vs_income, inflation_persistence, policy_vs_curve]


def investigate(c: Ctx) -> list[dict]:
    return [asdict(f(c)) for f in TENSIONS]


def render(tensions: list[dict], heading: str = "##") -> list[str]:
    out = []
    for t in tensions:
        out += [
            f"{heading} {t['key']}. {t['title']} — _{t['status']}_",
            "",
            f"**Question:** {t['question']}",
            "",
            "| Evidence | Value | Period | Source |",
            "|---|---|---|---|",
        ]
        out += [f"| {r['metric']} | {r['value']} | {r['period']} | {r['source']} |" for r in t["evidence"]]
        out += ["", "**Consistent with (not proof of):**"] + [
            f"- {x}" for x in t["consistent_with"] or ["_nothing measurable yet_"]
        ]
        if t["not_supported"]:
            out += ["", "**Not supported by current data:**"] + [f"- {x}" for x in t["not_supported"]]
        out += ["", "**Cannot be tested with current data:**"] + [f"- {x}" for x in t["cannot_test"]]
        out += ["", "**Next steps:**"] + [f"- {x}" for x in t["next_steps"]] + [""]
    return out
