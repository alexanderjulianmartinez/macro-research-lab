"""Scenario shocks (methodology `shocks-v1`).

Eight hypothetical shocks. Each states its size and assumptions, the transmission mechanisms (cross_asset.py), the
asset classes exposed, deterministic sensitivities computed with sensitivities.py under labelled assumptions, the
offsets that could counteract it, limitations, and observable conditions that would support or invalidate the view
that the shock is under way. Conditions are tested against stored data and shown as COUNTS (supports / contradicts /
unavailable), never as probabilities: they are unweighted, correlated and uncalibrated.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from macro_lab import sensitivities as S
from macro_lab.scenarios import _cmp, _fmt, _v
from macro_lab.scenarios import snapshot as base_snapshot
from macro_lab.store import Store

METHOD = "shocks-v1"


def snapshot(store: Store) -> dict:
    s = base_snapshot(store)
    s |= {
        "ffr_12m": _v(store, "FFR_UPPER", "chg_12m_bp"),
        "ust2_3m": _v(store, "UST2Y", "chg_3m_bp"),
        "ust10": _v(store, "UST10Y"),
        "mortgage": _v(store, "MORTGAGE30"),
        "tips_3m": _v(store, "TIPS10Y", "chg_3m_bp"),
        "energy_yoy": _v(store, "PCE_ENERGY_PRICE", "yoy_pct"),
        "energy_3m": _v(store, "PCE_ENERGY_PRICE", "ann3m_pct"),
        "pce_real_3m": _v(store, "PCE_REAL", "ann3m_pct"),
        "pce_real_yoy": _v(store, "PCE_REAL", "yoy_pct"),
        "prod_yoy": _v(store, "PRODUCTIVITY", "yoy_pct"),
        "ulc_yoy": _v(store, "ULC", "yoy_pct"),
        "delinq_4q": _v(store, "DELINQ_CONSUMER", "chg_4q_pp"),
        "unrate": _v(store, "UNRATE"),
        "sloos_4q": _v(store, "SLOOS_CI", "chg_4q_pp"),
        "cc_ann3m": _v(store, "CONSUMER_CREDIT", "ann3m_pct"),
    }
    return s


@dataclass(frozen=True)
class Cond:
    text: str
    test: Callable[[dict], bool | None]
    evidence: Callable[[dict], str]
    role: str  # "supports" when True means the shock is under way; "invalidates" when True argues against it


@dataclass(frozen=True)
class Shock:
    shock_id: str
    title: str
    assumptions: str
    mechanisms: tuple[str, ...]
    assets: dict[str, str]  # asset class -> exposure description
    sensitivities: Callable[[dict], list[str]]
    offsets: tuple[str, ...]
    limitations: tuple[str, ...]
    conditions: tuple[Cond, ...]


def _bond(s: dict, dy: float) -> str:
    y = s["ust10"] or 4.0
    r = S.bond_shock(y, y, 10, dy)
    return (
        f"10y par Treasury at {y:.2f}% ({'observed' if s['ust10'] else 'placeholder'}): {dy:+.0f}bp → "
        f"{r['pct_change_exact']:+.1f}% price (duration {r['modified_duration']:.1f}, convexity adds "
        f"{r['pct_change_exact'] - r['pct_change_duration_only']:+.2f}pp)"
    )


def _mortgage(s: dict, dy: float) -> str:
    m = s["mortgage"] or 6.5
    r = S.mortgage_rate_shock(400_000, m, dy)
    return (
        f"$400k 30y mortgage (hypothetical) at {m:.2f}% ({'observed' if s['mortgage'] else 'placeholder'}): "
        f"{dy:+.0f}bp → payment {r['pct_change_payment']:+.1f}%, loan for the same payment "
        f"{r['pct_change_loan_capacity']:+.1f}%"
    )


def _equity(s: dict, d_real: float, d_erp: float = 0, d_g: float = 0) -> str:
    t = s["tips"] if s["tips"] is not None else 2.0
    r = S.equity_discount_rate_shock(t, 4.0, 1.5, d_real, d_erp, d_g)
    return (
        f"constant-growth equity (hypothetical ERP 4%, real growth 1.5%; real yield {t:.2f}%): real yield "
        f"{d_real:+.0f}bp, ERP {d_erp:+.0f}bp, growth {d_g:+.0f}bp → value {r['pct_change']:+.1f}%"
    )


def _acq(d_rate: float = 0, d_margin: float = 0, d_mult: float = 0) -> str:
    base = {
        "ebitda": 2e6,
        "multiple": 6.0,
        "debt_to_ebitda": 3.0,
        "rate_pct": 8.5,
        "capex_pct_ebitda": 15,
        "tax_rate_pct": 25,
        "amort_pct": 5,
    }
    r = S.acquisition_shock(base, d_rate, d_margin, d_mult)
    return (
        f"leveraged private business (hypothetical: 6x EBITDA, 3x debt at 8.5% floating): rate {d_rate:+.0f}bp, "
        f"EBITDA {d_margin:+.0f}%, multiple {d_mult:+.1f}x → interest coverage "
        f"{r['before']['interest_coverage']:.2f}→{r['after']['interest_coverage']:.2f}, equity value "
        f"{r['pct_change_equity_value']:+.0f}%"
    )


def _cre(d_cap: float) -> str:
    r = S.cap_rate_value(1e6, 6.0, d_cap)
    return f"CRE at a 6% cap rate (hypothetical; NOI unchanged): cap rate {d_cap:+.0f}bp → value {r['pct_change']:+.1f}%"


def _oc(rate: float) -> str:
    r = S.opportunity_cost(100_000, rate, 1.0, 1)
    return (
        f"non-yielding asset (collectibles, metals, crypto): with cash yielding {rate:.2f}% and 1% holding cost, "
        f"breakeven appreciation {r['breakeven_appreciation_pct']:.2f}%/yr"
    )


C = Cond
SHOCKS: list[Shock] = [
    Shock(
        "policy-plus-100",
        "Policy rate +100bp",
        "The FOMC raises the target range by 100bp more than currently priced, with the rest of the curve moving "
        "less than one-for-one (2y ≈ +70bp, 10y ≈ +30bp is a common historical pattern, not an estimate).",
        ("policy-rate-cash-yield", "real-discount-rate", "credit-availability"),
        {
            "cash": "higher yield on bills and money funds",
            "fixed_income": "price loss proportional to duration",
            "residential_real_estate": "payment on new/variable loans rises",
            "private_businesses": "floating-rate debt service rises",
            "public_equities": "discount rate and financing costs rise",
            "crypto": "opportunity cost rises; liquidity channel tightens",
        },
        lambda s: [
            _bond(s, 30),
            _mortgage(s, 30),
            _acq(100),
            _equity(s, 30),
            _oc((s["ffr_upper"] or 4.0) + 1.0),
        ],
        (
            "Higher rates may signal stronger growth, raising expected earnings and rents.",
            "Term premium can fall if the hike lowers inflation risk.",
        ),
        ("Curve pass-through varies widely by episode; the 2y/10y moves above are illustrative.",),
        (
            C(
                "Policy rate higher than 12 months ago",
                lambda s: _cmp(s["ffr_12m"], lambda x: x > 0),
                lambda s: f"FFR upper {_fmt(s['ffr_12m'], 0, 'bp')} over 12m",
                "supports",
            ),
            C(
                "2y Treasury up over 3 months (market moving toward higher policy path)",
                lambda s: _cmp(s["ust2_3m"], lambda x: x > 0),
                lambda s: f"2y {_fmt(s['ust2_3m'], 0, 'bp')} over 3m",
                "supports",
            ),
            C(
                "Core PCE 3m annualized at or above y/y",
                lambda s: (
                    None if s["core_3m"] is None or s["core_yoy"] is None else s["core_3m"] >= s["core_yoy"]
                ),
                lambda s: f"core 3m {_fmt(s['core_3m'])}% vs y/y {_fmt(s['core_yoy'])}%",
                "supports",
            ),
            C(
                "Labor market deteriorating (Sahm ≥ 0.30pp)",
                lambda s: _cmp(s["sahm"], lambda x: x >= 0.3),
                lambda s: f"Sahm {_fmt(s['sahm'], 2, 'pp')}",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "policy-minus-100",
        "Policy rate −100bp",
        "The FOMC cuts 100bp more than priced; front-end yields fall most (2y ≈ −70bp, 10y ≈ −30bp, illustrative).",
        ("policy-rate-cash-yield", "real-discount-rate", "liquidity-reserves"),
        {
            "cash": "lower yield",
            "fixed_income": "price gain",
            "residential_real_estate": "refinancing and affordability improve",
            "private_businesses": "debt service eases",
            "public_equities": "lower discount rate",
            "precious_metals": "lower opportunity cost",
        },
        lambda s: [
            _bond(s, -30),
            _mortgage(s, -30),
            _acq(-100),
            _equity(s, -30),
            _oc(max((s["ffr_upper"] or 4.0) - 1.0, 0)),
        ],
        (
            "Cuts made because growth is weakening come with lower expected earnings, rents and incomes.",
            "Inflation expectations could rise, lifting long yields (term premium).",
        ),
        (
            "Whether cuts are 'good news' depends on why they happen; sensitivities isolate the rate input only.",
        ),
        (
            C(
                "Labor market deteriorating (Sahm ≥ 0.30pp or claims ≥ +10% y/y)",
                lambda s: None if s["sahm"] is None else s["sahm"] >= 0.3 or (s["claims_yoy"] or 0) >= 10,
                lambda s: f"Sahm {_fmt(s['sahm'], 2, 'pp')}; claims {_fmt(s['claims_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Core PCE momentum decelerating (3m < y/y)",
                lambda s: (
                    None if s["core_3m"] is None or s["core_yoy"] is None else s["core_3m"] < s["core_yoy"]
                ),
                lambda s: f"core 3m {_fmt(s['core_3m'])}% vs y/y {_fmt(s['core_yoy'])}%",
                "supports",
            ),
            C(
                "2y Treasury down over 3 months",
                lambda s: _cmp(s["ust2_3m"], lambda x: x < 0),
                lambda s: f"2y {_fmt(s['ust2_3m'], 0, 'bp')} over 3m",
                "supports",
            ),
            C(
                "Core PCE ≥ 3% y/y (inflation constraint)",
                lambda s: _cmp(s["core_yoy"], lambda x: x >= 3.0),
                lambda s: f"core PCE {_fmt(s['core_yoy'])}%",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "real-yields-plus-100",
        "10y real yield +100bp",
        "Long real yields rise 100bp with breakeven inflation unchanged (so nominal 10y also +100bp).",
        ("real-discount-rate",),
        {
            "public_equities": "long-duration valuation pressure",
            "fixed_income": "duration loss",
            "commercial_real_estate": "cap-rate pressure if spreads hold",
            "precious_metals": "higher real opportunity cost",
            "crypto": "higher real opportunity cost",
        },
        lambda s: [
            _bond(s, 100),
            _equity(s, 100),
            _equity(s, 100, -50),
            _cre(50)
            + " (assumes cap rates absorb half of the real-yield change — a hypothetical pass-through)",
            _mortgage(s, 100),
        ],
        (
            "Real-yield rises driven by stronger growth expectations can come with higher expected cash flows.",
            "Equity risk premia and cap-rate spreads can compress.",
        ),
        ("Historical equity-real yield co-movement is unstable (cross_asset.py: real-discount-rate).",),
        (
            C(
                "10y TIPS higher than 3 months ago",
                lambda s: _cmp(s["tips_3m"], lambda x: x > 0),
                lambda s: f"10y TIPS {_fmt(s['tips_3m'], 0, 'bp')} over 3m",
                "supports",
            ),
            C(
                "10y TIPS higher than 12 months ago",
                lambda s: _cmp(s["tips_12m"], lambda x: x > 0),
                lambda s: f"10y TIPS {_fmt(s['tips_12m'], 0, 'bp')} over 12m",
                "supports",
            ),
            C(
                "10y TIPS ≥ 2.5% (high by post-2008 standards)",
                lambda s: _cmp(s["tips"], lambda x: x >= 2.5),
                lambda s: f"10y TIPS {_fmt(s['tips'], 2)}%",
                "supports",
            ),
            C(
                "Growth weak (GDP ≤ 0.5% y/y), which usually lowers real yields",
                lambda s: _cmp(s["gdp_yoy"], lambda x: x <= 0.5),
                lambda s: f"GDP {_fmt(s['gdp_yoy'])}% y/y",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "inflation-persists",
        "Inflation stays above target",
        "Core PCE stays ≥ 3% for 12+ months; policy stays restrictive; nominal yields hold up.",
        ("inflation-real-value", "policy-rate-cash-yield", "real-discount-rate"),
        {
            "cash": "positive real yield only if policy rate exceeds inflation",
            "fixed_income": "nominal bonds lose real value; TIPS principal indexed",
            "public_equities": "mixed: nominal earnings grow, valuation pressure",
            "residential_real_estate": "nominal rents/prices vs higher mortgage rates",
            "precious_metals": "inflation hedge evidence is weak at short horizons (cross_asset.py)",
            "human_capital": "real wages squeezed unless pay keeps up",
        },
        lambda s: [
            f"real value of $100 after 1 year at 3.5% inflation: ${100 / 1.035:.2f} (arithmetic)",
            _bond(s, 50) + " (if inflation risk lifts the 10y by 50bp; hypothetical)",
            _oc(s["ffr_upper"] or 4.0),
        ],
        (
            "Productivity growth can absorb wage gains without price pressure.",
            "Energy or shelter disinflation can offset sticky services.",
        ),
        (
            "Inflation persistence is hard to forecast (Study C v2: few measures beat persistence out of sample).",
        ),
        (
            C(
                "Core PCE ≥ 3% y/y",
                lambda s: _cmp(s["core_yoy"], lambda x: x >= 3.0),
                lambda s: f"core PCE {_fmt(s['core_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Core 3m annualized ≥ y/y",
                lambda s: (
                    None if s["core_3m"] is None or s["core_yoy"] is None else s["core_3m"] >= s["core_yoy"]
                ),
                lambda s: f"core 3m {_fmt(s['core_3m'])}%",
                "supports",
            ),
            C(
                "Unit labor costs ≥ 3% y/y",
                lambda s: _cmp(s["ulc_yoy"], lambda x: x >= 3.0),
                lambda s: f"ULC {_fmt(s['ulc_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Labor market deteriorating (Sahm ≥ 0.30pp)",
                lambda s: _cmp(s["sahm"], lambda x: x >= 0.3),
                lambda s: f"Sahm {_fmt(s['sahm'], 2, 'pp')}",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "unemployment-rises",
        "Unemployment rises 1.5pp",
        "The unemployment rate rises 1.5pp over a year (a typical early-recession move) with falling hours.",
        ("growth-labor-income", "credit-availability", "policy-rate-cash-yield"),
        {
            "human_capital": "job and income risk",
            "public_equities": "earnings pressure",
            "residential_real_estate": "delinquency and forced-sale risk",
            "private_businesses": "revenue pressure",
            "collectibles": "discretionary demand falls",
            "fixed_income": "Treasuries often rally (policy easing)",
        },
        lambda s: [
            _acq(0, -15),
            _equity(s, -50, 100, -25) + " (hypothetical mix: lower real yield, higher ERP, lower growth)",
            S.discretionary_demand(-3, 1.5).__repr__() + " ← user-supplied elasticity 1.5 "
            "and income −3% (both hypothetical)",
            _bond(s, -75),
        ],
        ("Policy easing and lower yields support valuations and refinancing.",),
        (
            "The Sahm indicator is a description of past recessions, not a forecast (SIG-SAHM is experimental).",
        ),
        (
            C(
                "Sahm indicator ≥ 0.30pp",
                lambda s: _cmp(s["sahm"], lambda x: x >= 0.3),
                lambda s: f"Sahm {_fmt(s['sahm'], 2, 'pp')}",
                "supports",
            ),
            C(
                "Unemployment rate up ≥ 0.3pp over 12 months",
                lambda s: _cmp(s["unrate_12m"], lambda x: x >= 0.3),
                lambda s: f"UR {_fmt(s['unrate_12m'], 1, 'pp')} over 12m",
                "supports",
            ),
            C(
                "Initial claims ≥ +10% y/y",
                lambda s: _cmp(s["claims_yoy"], lambda x: x >= 10),
                lambda s: f"claims {_fmt(s['claims_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Payrolls 3-month average gain ≥ 150k",
                lambda s: _cmp(s["pay_3m"], lambda x: x >= 150),
                lambda s: f"payrolls 3m avg {_fmt(s['pay_3m'], 0)}k",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "consumption-slows",
        "Consumer spending slows to ~0% real growth",
        "Real PCE growth slows to roughly zero over a year as saving rebuilds or credit tightens.",
        ("growth-labor-income", "credit-availability"),
        {
            "public_equities": "consumer-facing earnings",
            "private_businesses": "revenue/margin pressure",
            "collectibles": "discretionary demand",
            "watches_alternatives": "discretionary demand",
            "commercial_real_estate": "retail tenants",
        },
        lambda s: [
            _acq(0, -10),
            _acq(0, -10, -1),
            "discretionary demand with user-supplied income elasticity 2.0 "
            f"and real income −1%: {S.discretionary_demand(-1, 2.0)['demand_change_pct']:+.1f}% (hypothetical)",
        ],
        ("Wealth gains and real income growth can sustain spending.", "Lower rates support durable goods."),
        (
            "Study B: spending slowdowns after strong spending were not distinctive versus matched quarters "
            "(mean reversion); aggregate data do not describe every income group.",
        ),
        (
            C(
                "Real PCE 3m annualized < 1%",
                lambda s: _cmp(s["pce_real_3m"], lambda x: x < 1.0),
                lambda s: f"real PCE {_fmt(s['pce_real_3m'])}% 3m ann.",
                "supports",
            ),
            C(
                "Saving rate ≤ 4% (little cushion)",
                lambda s: _cmp(s["saving"], lambda x: x <= 4.0),
                lambda s: f"saving rate {_fmt(s['saving'])}%",
                "supports",
            ),
            C(
                "Real income ex transfers not growing",
                lambda s: _cmp(s["real_inc_yoy"], lambda x: x <= 0),
                lambda s: f"real income ex transfers {_fmt(s['real_inc_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Real PCE ≥ 2% y/y",
                lambda s: _cmp(s["pce_real_yoy"], lambda x: x >= 2.0),
                lambda s: f"real PCE {_fmt(s['pce_real_yoy'])}% y/y",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "credit-deteriorates",
        "Credit conditions deteriorate",
        "Bank standards tighten sharply, delinquencies rise and corporate spreads widen +200bp.",
        ("credit-availability", "liquidity-reserves"),
        {
            "private_businesses": "refinancing and working-capital access",
            "commercial_real_estate": "refinancing gap",
            "public_equities": "small caps and leveraged firms",
            "fixed_income": "credit losses vs Treasury gains",
            "crypto": "liquidity-sensitive demand",
        },
        lambda s: [
            str({k: round(v, 1) for k, v in S.credit_spread_shock(6.5, 200).items()}) + " ← corporate bond, "
            "spread duration 6.5 (hypothetical)",
            _cre(75),
            "CRE refinancing $10m from 4.0% at a lender minimum DSCR of 1.35 (hypothetical): gap "
            f"${S.refinancing(1e6, 1e7, 4.0, (s['mortgage'] or 6.5) + 1.0, 1.35)['refinancing_gap']:,.0f}",
            _acq(150, -10, -1),
        ],
        ("Policy easing; Treasury rally helps high-quality duration.",),
        (
            "Corporate credit spreads are NOT ingested (licensed indices excluded); this lab cannot observe the "
            "spread leg directly.",
        ),
        (
            C(
                "SLOOS C&I standards net tightening > 0",
                lambda s: _cmp(s["sloos"], lambda x: x > 0),
                lambda s: f"SLOOS C&I {_fmt(s['sloos'])}%",
                "supports",
            ),
            C(
                "SLOOS tightening increased over 4 quarters",
                lambda s: _cmp(s["sloos_4q"], lambda x: x > 0),
                lambda s: f"SLOOS {_fmt(s['sloos_4q'], 1, 'pp')} over 4q",
                "supports",
            ),
            C(
                "Consumer delinquency rate up over 4 quarters",
                lambda s: _cmp(s["delinq_4q"], lambda x: x > 0),
                lambda s: f"delinquency {_fmt(s['delinq_4q'], 2, 'pp')} over 4q",
                "supports",
            ),
            C(
                "Consumer credit growing ≥ 3% annualized (credit still flowing)",
                lambda s: _cmp(s["cc_ann3m"], lambda x: x >= 3.0),
                lambda s: f"consumer credit {_fmt(s['cc_ann3m'])}% 3m ann.",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "energy-spike",
        "Energy price spike (+40%)",
        "Energy consumer prices rise ~40% over a few months (supply shock); energy weight in PCE ≈ 4%.",
        ("inflation-real-value", "growth-labor-income"),
        {
            "human_capital": "real income squeeze",
            "public_equities": "energy vs consumer sectors diverge",
            "fixed_income": "breakevens up; growth-risk rally possible",
            "collectibles": "discretionary demand",
            "private_businesses": "input-cost margin pressure",
        },
        lambda s: [
            "first-round headline PCE impact ≈ 0.04 × 40% = +1.6pp (arithmetic; weight ≈ 4%, hypothetical)",
            _acq(0, -8),
            f"real value of $100 income after +1.6pp prices: ${100 / 1.016:.2f}",
        ],
        (
            "Spikes often reverse; core inflation pass-through has been modest in recent decades.",
            "Domestic energy production cushions the US terms of trade.",
        ),
        ("Energy weight and pass-through are approximations.",),
        (
            C(
                "PCE energy prices 3m annualized ≥ 20%",
                lambda s: _cmp(s["energy_3m"], lambda x: x >= 20),
                lambda s: f"PCE energy {_fmt(s['energy_3m'])}% 3m ann.",
                "supports",
            ),
            C(
                "PCE energy prices ≥ +10% y/y",
                lambda s: _cmp(s["energy_yoy"], lambda x: x >= 10),
                lambda s: f"PCE energy {_fmt(s['energy_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Headline PCE above core PCE",
                lambda s: (
                    None if s["head_yoy"] is None or s["core_yoy"] is None else s["head_yoy"] > s["core_yoy"]
                ),
                lambda s: f"headline {_fmt(s['head_yoy'])}% vs core {_fmt(s['core_yoy'])}%",
                "supports",
            ),
            C(
                "PCE energy prices falling y/y",
                lambda s: _cmp(s["energy_yoy"], lambda x: x < 0),
                lambda s: f"PCE energy {_fmt(s['energy_yoy'])}% y/y",
                "invalidates",
            ),
        ),
    ),
    Shock(
        "productivity-acceleration",
        "Productivity growth accelerates (+1pp trend)",
        "Trend productivity growth rises ~1pp (e.g., technology adoption), lifting potential growth.",
        ("growth-labor-income", "real-discount-rate"),
        {
            "public_equities": "higher expected cash-flow growth",
            "human_capital": "skill-biased wage effects",
            "fixed_income": "higher neutral real rate possible",
            "private_businesses": "margin gains for adopters",
        },
        lambda s: [
            _equity(s, 0, 0, 50) + " (growth +50bp)",
            _equity(s, 50, 0, 50) + " (growth +50bp with real yield +50bp: higher neutral rate offsets)",
            _bond(s, 50) + " (if the neutral rate rises)",
        ],
        (
            "A higher neutral real rate raises discount rates.",
            "Gains may accrue unevenly across firms and workers.",
        ),
        ("Productivity data are noisy and revised; trend shifts are recognised only after years.",),
        (
            C(
                "Nonfarm productivity ≥ 2% y/y",
                lambda s: _cmp(s["prod_yoy"], lambda x: x >= 2.0),
                lambda s: f"productivity {_fmt(s['prod_yoy'])}% y/y",
                "supports",
            ),
            C(
                "Unit labor costs < 2% y/y",
                lambda s: _cmp(s["ulc_yoy"], lambda x: x < 2.0),
                lambda s: f"ULC {_fmt(s['ulc_yoy'])}% y/y",
                "supports",
            ),
            C(
                "GDP growth ≥ 2% with payroll growth weak (growth/jobs gap)",
                lambda s: None if s["gdp_yoy"] is None else s["gdp_yoy"] >= 2.0 and (s["pay_3m"] or 0) < 100,
                lambda s: f"GDP {_fmt(s['gdp_yoy'])}%, payrolls 3m avg {_fmt(s['pay_3m'], 0)}k",
                "supports",
            ),
            C(
                "Productivity < 1% y/y",
                lambda s: _cmp(s["prod_yoy"], lambda x: x < 1.0),
                lambda s: f"productivity {_fmt(s['prod_yoy'])}% y/y",
                "invalidates",
            ),
        ),
    ),
]


def assess(store: Store) -> list[dict]:
    s = snapshot(store)
    out = []
    for sh in SHOCKS:
        rows = []
        for c in sh.conditions:
            r = c.test(s)
            if r is None:
                res = "unavailable"
            elif c.role == "supports":
                res = "supports" if r else "does not support"
            else:
                res = "invalidates" if r else "not invalidated"
            rows.append({"condition": c.text, "role": c.role, "result": res, "evidence": c.evidence(s)})
        try:
            sens = sh.sensitivities(s)
        except Exception as e:  # noqa: BLE001 — a missing input must not drop the shock
            sens = [f"sensitivity unavailable: {e}"]
        out.append(
            {
                "shock_id": sh.shock_id,
                "title": sh.title,
                "assumptions": sh.assumptions,
                "mechanisms": list(sh.mechanisms),
                "assets": sh.assets,
                "sensitivities": sens,
                "offsets": list(sh.offsets),
                "limitations": list(sh.limitations),
                "conditions": rows,
                "supporting": sum(r["result"] == "supports" for r in rows),
                "not_supporting": sum(r["result"] == "does not support" for r in rows),
                "invalidating": sum(r["result"] == "invalidates" for r in rows),
                "not_invalidated": sum(r["result"] == "not invalidated" for r in rows),
                "unavailable": sum(r["result"] == "unavailable" for r in rows),
                "methodology_version": METHOD,
            }
        )
    return out


def render(results: list[dict], as_of) -> str:
    out = [
        f"# Scenario shocks — {as_of}",
        "",
        f"Methodology `{METHOD}`. Hypothetical shocks with deterministic sensitivities under labelled assumptions. "
        "Condition tallies are counts of observable conditions, **not probabilities**; sensitivities are "
        "arithmetic, **not forecasts**.",
        "",
        "| Shock | Supporting | Not supporting | Invalidating | Unavailable |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {r['title']} | {r['supporting']} | {r['not_supporting']} | {r['invalidating']} | {r['unavailable']} |"
        for r in results
    ]
    for r in results:
        out += [
            "",
            f"## {r['title']}",
            "",
            f"**Assumptions.** {r['assumptions']}",
            "",
            f"**Mechanisms:** {', '.join(r['mechanisms'])}",
            "",
            "**Exposed asset classes:**",
        ]
        out += [f"- {a}: {d}" for a, d in r["assets"].items()]
        out += ["", "**Sensitivities (one input at a time):**"] + [f"- {x}" for x in r["sensitivities"]]
        out += ["", "**Offsets:**"] + [f"- {x}" for x in r["offsets"]]
        out += ["", "**Limitations:**"] + [f"- {x}" for x in r["limitations"]]
        out += ["", "| Observable condition | Role | Result | Evidence |", "|---|---|---|---|"]
        out += [
            f"| {c['condition']} | {c['role']} | {c['result']} | {c['evidence']} |" for c in r["conditions"]
        ]
    return "\n".join(out) + "\n"
