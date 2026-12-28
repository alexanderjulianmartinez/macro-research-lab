"""Cross-asset sensitivity calculations (methodology `sensitivities-v1`).

Deterministic arithmetic: how a valuation, payment or coverage ratio changes when ONE input changes and every other
input is held fixed. These are mathematical sensitivities under explicit hypothetical assumptions, not forecasts of
prices or returns: in practice several inputs move together (a higher Treasury yield can coincide with higher
expected earnings, a lower risk premium or a different cap-rate spread), and nothing here says Treasury yields
mechanically determine any price. Observed inputs (Treasury, TIPS and mortgage rates) come from the store and are
labelled as observed; every other number is a labelled hypothetical example that a user replaces with their own.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from macro_lab.research import tools as T
from macro_lab.store import Store

METHOD = "sensitivities-v1"


# ----------------------------------------------------------------------------------------------- fixed income
def bond_price(ytm: float, coupon: float, years: float, freq: int = 2, face: float = 100.0) -> float:
    """Price of a fixed-coupon bullet bond (rates in percent, annual)."""
    n = round(years * freq)
    y, c = ytm / 100 / freq, coupon / 100 / freq * face
    if n <= 0:
        return face
    if abs(y) < 1e-12:
        return c * n + face
    return c * (1 - (1 + y) ** -n) / y + face * (1 + y) ** -n


def bond_risk(ytm: float, coupon: float, years: float, freq: int = 2) -> dict:
    """Macaulay and modified duration (years) and convexity (years²) from cash flows."""
    n = round(years * freq)
    y = ytm / 100 / freq
    p = bond_price(ytm, coupon, years, freq)
    cfs = [(k, coupon / freq + (100 if k == n else 0)) for k in range(1, n + 1)]
    mac = sum(k / freq * cf / (1 + y) ** k for k, cf in cfs) / p
    conv = sum(cf * k * (k + 1) / (1 + y) ** (k + 2) for k, cf in cfs) / (p * freq**2)
    return {"price": p, "macaulay_duration": mac, "modified_duration": mac / (1 + y), "convexity": conv}


def bond_shock(ytm: float, coupon: float, years: float, dy_bp: float, freq: int = 2) -> dict:
    """Price change for an instantaneous parallel yield change: exact repricing vs duration/convexity approximation."""
    r = bond_risk(ytm, coupon, years, freq)
    dy = dy_bp / 10000
    exact = bond_price(ytm + dy_bp / 100, coupon, years, freq) / r["price"] - 1
    approx = -r["modified_duration"] * dy + 0.5 * r["convexity"] * dy**2
    return {
        **r,
        "dy_bp": dy_bp,
        "pct_change_exact": exact * 100,
        "pct_change_duration_only": -r["modified_duration"] * dy * 100,
        "pct_change_duration_convexity": approx * 100,
    }


def horizon_return(
    ytm: float, coupon: float, years: float, dy_bp: float, horizon: float, freq: int = 2
) -> dict:
    """Total return over `horizon` years if yields move by dy immediately and coupons are reinvested at the new
    yield: shows the reinvestment offset that eventually outweighs the initial price loss for a rate rise."""
    p0 = bond_price(ytm, coupon, years, freq)
    y1 = ytm + dy_bp / 100
    m = round(horizon * freq)
    c = coupon / freq
    reinvested = sum(c * (1 + y1 / 100 / freq) ** (m - k) for k in range(1, m + 1))
    p_h = bond_price(y1, coupon, max(years - horizon, 0), freq)
    return {
        "horizon_years": horizon,
        "dy_bp": dy_bp,
        "total_return_pct": (p_h + reinvested) / p0 * 100 - 100,
        "breakeven_note": "a rate rise lowers the price now but raises reinvestment income; over roughly the "
        "Macaulay duration the two offset (for a parallel, one-time shift)",
    }


def nominal_vs_real(
    nominal_10y: float, real_10y: float, d_nominal_bp: float, d_real_bp: float, modified_duration: float
) -> dict:
    """Split a nominal yield change into real-yield and breakeven-inflation parts (breakeven = nominal − real;
    includes inflation risk and liquidity premia, not pure expected inflation)."""
    d_be = d_nominal_bp - d_real_bp
    return {
        "breakeven_now_pct": nominal_10y - real_10y,
        "d_breakeven_bp": d_be,
        "d_real_bp": d_real_bp,
        "nominal_bond_pct_change_approx": -modified_duration * d_nominal_bp / 100,
        "share_from_real_yield": d_real_bp / d_nominal_bp if d_nominal_bp else None,
    }


def credit_spread_shock(spread_duration: float, d_spread_bp: float) -> dict:
    """Price change from a spread change with the Treasury curve unchanged (spread duration ≈ modified duration for
    a fixed-rate non-callable bond; ~0 for a floating-rate note)."""
    return {"pct_change_approx": -spread_duration * d_spread_bp / 100, "d_spread_bp": d_spread_bp}


# ----------------------------------------------------------------------------------------------- equities
def gordon_value(cash_flow_next: float, discount_rate: float, growth: float) -> float:
    if discount_rate <= growth:
        raise ValueError("discount rate must exceed growth")
    return cash_flow_next / ((discount_rate - growth) / 100)


def equity_discount_rate_shock(
    real_yield: float,
    equity_risk_premium: float,
    real_growth: float,
    d_real_yield_bp: float,
    d_erp_bp: float = 0.0,
    d_growth_bp: float = 0.0,
) -> dict:
    """Constant-growth (Gordon) sensitivity of value to the discount rate r = real yield + ERP, with real growth g.
    Equity 'duration' = 1/(r − g). All three inputs are hypothetical except the observed real yield."""
    r0, g0 = real_yield + equity_risk_premium, real_growth
    r1 = r0 + (d_real_yield_bp + d_erp_bp) / 100
    g1 = g0 + d_growth_bp / 100
    v0, v1 = gordon_value(1.0, r0, g0), gordon_value(1.0, r1, g1)
    return {
        "discount_rate_pct": r0,
        "growth_pct": g0,
        "equity_duration_years": 100 / (r0 - g0),
        "implied_price_to_cash_flow": v0,
        "pct_change": (v1 / v0 - 1) * 100,
        "offset_note": "a simultaneous fall in the risk premium or rise in expected growth offsets the rate effect",
    }


def equity_earnings_valuation(pe: float, d_earnings_pct: float, d_pe_pct: float) -> dict:
    """Price = earnings × multiple: decompose a price change into earnings and valuation parts."""
    return {
        "pct_change": ((1 + d_earnings_pct / 100) * (1 + d_pe_pct / 100) - 1) * 100,
        "earnings_yield_pct": 100 / pe,
    }


# ----------------------------------------------------------------------------------------------- real estate
def mortgage_payment(principal: float, rate_pct: float, years: int = 30) -> float:
    r, n = rate_pct / 100 / 12, years * 12
    return principal / n if r == 0 else principal * r / (1 - (1 + r) ** -n)


def mortgage_rate_shock(principal: float, rate_pct: float, d_bp: float, years: int = 30) -> dict:
    p0, p1 = (
        mortgage_payment(principal, rate_pct, years),
        mortgage_payment(principal, rate_pct + d_bp / 100, years),
    )
    # loan size that keeps the original payment at the new rate (affordability)
    r1 = (rate_pct + d_bp / 100) / 1200
    affordable = p0 * (1 - (1 + r1) ** -(years * 12)) / r1
    return {
        "payment": p0,
        "payment_after": p1,
        "pct_change_payment": (p1 / p0 - 1) * 100,
        "loan_for_same_payment": affordable,
        "pct_change_loan_capacity": (affordable / principal - 1) * 100,
    }


def cap_rate_value(noi: float, cap_rate_pct: float, d_cap_bp: float) -> dict:
    v0, v1 = noi / (cap_rate_pct / 100), noi / ((cap_rate_pct + d_cap_bp / 100) / 100)
    return {"value": v0, "value_after": v1, "pct_change": (v1 / v0 - 1) * 100}


def dscr(noi: float, loan: float, rate_pct: float, amort_years: int | None = 30) -> float:
    """Debt service coverage ratio = NOI / annual debt service (interest-only if amort_years is None)."""
    ds = loan * rate_pct / 100 if amort_years is None else 12 * mortgage_payment(loan, rate_pct, amort_years)
    return noi / ds


def refinancing(
    noi: float, loan: float, old_rate: float, new_rate: float, min_dscr: float = 1.25, amort_years: int = 30
) -> dict:
    """Coverage at refinancing and the maximum loan that meets a lender's minimum DSCR at the new rate."""
    max_ds = noi / min_dscr
    max_loan = max_ds / 12 * (1 - (1 + new_rate / 1200) ** -(amort_years * 12)) / (new_rate / 1200)
    return {
        "dscr_old": dscr(noi, loan, old_rate, amort_years),
        "dscr_new": dscr(noi, loan, new_rate, amort_years),
        "max_loan_at_min_dscr": max_loan,
        "refinancing_gap": max(loan - max_loan, 0.0),
    }


# ----------------------------------------------------------------------------------------------- private business
def acquisition(
    ebitda: float,
    multiple: float,
    debt_to_ebitda: float,
    rate_pct: float,
    capex_pct_ebitda: float,
    tax_rate_pct: float,
    amort_pct: float = 0.0,
) -> dict:
    """Leveraged acquisition arithmetic: price, equity cheque, interest coverage, cash after debt service."""
    price = ebitda * multiple
    debt = ebitda * debt_to_ebitda
    interest = debt * rate_pct / 100
    principal = debt * amort_pct / 100
    capex = ebitda * capex_pct_ebitda / 100
    taxes = max(ebitda - interest, 0) * tax_rate_pct / 100  # simplification: depreciation ignored
    fcf = ebitda - capex - interest - taxes - principal
    return {
        "price": price,
        "debt": debt,
        "equity": price - debt,
        "interest": interest,
        "interest_coverage": ebitda / interest if interest else None,
        "dscr": (ebitda - capex - taxes) / (interest + principal) if interest + principal else None,
        "cash_after_debt_service": fcf,
        "cash_yield_on_equity_pct": fcf / (price - debt) * 100,
    }


def acquisition_shock(
    base: dict, d_rate_bp: float = 0, d_margin_pct: float = 0, d_multiple: float = 0
) -> dict:
    """Recompute `acquisition` after a rate, EBITDA (margin) or exit-multiple change; base = acquisition kwargs."""
    b = acquisition(**base)
    s = dict(base)
    s["rate_pct"] = base["rate_pct"] + d_rate_bp / 100
    s["ebitda"] = base["ebitda"] * (1 + d_margin_pct / 100)
    a = acquisition(**{**s, "debt_to_ebitda": base["debt_to_ebitda"] * base["ebitda"] / s["ebitda"]})
    exit_value = s["ebitda"] * (base["multiple"] + d_multiple)
    return {
        "before": b,
        "after": a,
        "equity_value_at_exit_multiple": exit_value - b["debt"],
        "pct_change_equity_value": ((exit_value - b["debt"]) / b["equity"] - 1) * 100,
    }


# ----------------------------------------------------------------------------------------------- alternatives
def opportunity_cost(value: float, cash_yield_pct: float, holding_cost_pct: float, years: float) -> dict:
    """Carry forgone by holding a non-yielding asset instead of cash/T-bills, plus storage/insurance costs: the price
    appreciation needed just to match cash. Not a forecast of the asset's price."""
    hurdle = ((1 + cash_yield_pct / 100) * (1 + holding_cost_pct / 100)) ** years - 1
    return {
        "breakeven_appreciation_pct": hurdle * 100,
        "annual_carry_forgone": value * cash_yield_pct / 100,
        "annual_holding_cost": value * holding_cost_pct / 100,
    }


def liquidity_cost(
    value: float, round_trip_cost_pct: float, months_to_sell: float, cash_yield_pct: float
) -> dict:
    """Transaction cost plus interest forgone while waiting to sell."""
    waiting = value * cash_yield_pct / 100 * months_to_sell / 12
    return {
        "round_trip_cost": value * round_trip_cost_pct / 100,
        "waiting_cost": waiting,
        "total_pct": round_trip_cost_pct + waiting / value * 100,
    }


def discretionary_demand(income_change_pct: float, income_elasticity: float) -> dict:
    """Demand change implied by a user-supplied income elasticity (no elasticity is estimated by this lab)."""
    return {"demand_change_pct": income_change_pct * income_elasticity}


# ----------------------------------------------------------------------------------------------- worked examples
@dataclass(frozen=True)
class Input:
    name: str
    value: float
    kind: str  # observed | hypothetical
    source: str


def _obs(store: Store, key: str, default: float) -> Input:
    f = T.frame(store, key)
    if not f.empty and f["value"].dropna().size:
        s = f["value"].dropna()
        return Input(key, float(s.iloc[-1]), "observed", f"{key} {s.index[-1].date()}")
    return Input(key, default, "hypothetical", "not stored; placeholder")


def worked_examples(store: Store) -> list[dict]:
    """Worked examples on current observed rates and labelled hypothetical asset parameters."""
    u10, tips, mtg = _obs(store, "UST10Y", 4.0), _obs(store, "TIPS10Y", 2.0), _obs(store, "MORTGAGE30", 6.5)
    h = "hypothetical"
    ex = []
    for dy in (-100, 100):
        r = bond_shock(u10.value, u10.value, 10, dy)
        ex.append(
            {
                "asset": "fixed_income",
                "calc": f"10y par bond, yield {dy:+d}bp",
                "inputs": [
                    asdict(u10),
                    asdict(Input("coupon = yield (par bond)", u10.value, h, "assumption")),
                ],
                "result": {k: round(v, 3) for k, v in r.items()},
            }
        )
    hr = horizon_return(u10.value, u10.value, 10, 100, 5)
    ex.append(
        {
            "asset": "fixed_income",
            "calc": "10y par bond, +100bp, 5-year horizon with reinvestment",
            "inputs": [asdict(u10)],
            "result": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in hr.items()},
        }
    )
    ex.append(
        {
            "asset": "fixed_income",
            "calc": "Credit spread +100bp, spread duration 6.5",
            "inputs": [asdict(Input("spread duration", 6.5, h, "assumption"))],
            "result": credit_spread_shock(6.5, 100),
        }
    )
    erp, g = (
        Input("equity risk premium", 4.0, h, "assumption"),
        Input("long-run real growth", 1.5, h, "assumption"),
    )
    for d_ry, d_erp in ((100, 0), (100, -50)):
        r = equity_discount_rate_shock(tips.value, erp.value, g.value, d_ry, d_erp)
        ex.append(
            {
                "asset": "public_equities",
                "calc": f"Constant-growth equity value: real yield {d_ry:+d}bp, ERP {d_erp:+d}bp",
                "inputs": [asdict(tips), asdict(erp), asdict(g)],
                "result": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()},
            }
        )
    ex.append(
        {
            "asset": "public_equities",
            "calc": "Earnings −10% with multiple unchanged vs multiple −10%",
            "inputs": [asdict(Input("P/E", 20, h, "assumption"))],
            "result": {
                "earnings_only": equity_earnings_valuation(20, -10, 0)["pct_change"],
                "multiple_only": equity_earnings_valuation(20, 0, -10)["pct_change"],
            },
        }
    )
    loan = Input("mortgage principal", 400_000, h, "assumption")
    r = mortgage_rate_shock(loan.value, mtg.value, 100)
    ex.append(
        {
            "asset": "residential_real_estate",
            "calc": "30y fixed mortgage payment, rate +100bp",
            "inputs": [asdict(mtg), asdict(loan)],
            "result": {k: round(v, 1) for k, v in r.items()},
        }
    )
    noi, cap = Input("NOI", 1_000_000, h, "assumption"), Input("cap rate", 6.0, h, "assumption")
    ex.append(
        {
            "asset": "commercial_real_estate",
            "calc": "Value at cap rate +50bp (NOI unchanged)",
            "inputs": [asdict(noi), asdict(cap)],
            "result": {k: round(v, 1) for k, v in cap_rate_value(noi.value, cap.value, 50).items()},
        }
    )
    cre_loan, old, new = 10_000_000, 4.0, mtg.value + 0.5
    rf = refinancing(noi.value, cre_loan, old, new)
    ex.append(
        {
            "asset": "commercial_real_estate",
            "calc": f"Refinancing a $10m loan from 4.0% to {new:.2f}%",
            "inputs": [
                asdict(noi),
                asdict(Input("loan", cre_loan, h, "assumption")),
                asdict(Input("new rate = 30y mortgage rate + 50bp", new, h, "assumption")),
                asdict(Input("lender minimum DSCR", 1.25, h, "assumption")),
            ],
            "result": {k: round(v, 2) for k, v in rf.items()},
        }
    )
    base = {
        "ebitda": 2_000_000,
        "multiple": 6.0,
        "debt_to_ebitda": 3.0,
        "rate_pct": 8.5,
        "capex_pct_ebitda": 15,
        "tax_rate_pct": 25,
        "amort_pct": 5,
    }
    sh = acquisition_shock(base, d_rate_bp=100)
    ex.append(
        {
            "asset": "private_businesses",
            "calc": "Leveraged acquisition: floating rate +100bp",
            "inputs": [{"name": k, "value": v, "kind": h, "source": "assumption"} for k, v in base.items()],
            "result": {
                "interest_coverage_before": round(sh["before"]["interest_coverage"], 2),
                "interest_coverage_after": round(sh["after"]["interest_coverage"], 2),
                "cash_after_debt_service_before": round(sh["before"]["cash_after_debt_service"]),
                "cash_after_debt_service_after": round(sh["after"]["cash_after_debt_service"]),
            },
        }
    )
    sm = acquisition_shock(base, d_margin_pct=-10, d_multiple=-1)
    ex.append(
        {
            "asset": "private_businesses",
            "calc": "EBITDA −10% and exit multiple −1x",
            "inputs": [{"name": k, "value": v, "kind": h, "source": "assumption"} for k, v in base.items()],
            "result": {"pct_change_equity_value": round(sm["pct_change_equity_value"], 1)},
        }
    )
    bill = _obs(store, "UST3M", 4.0)
    oc = opportunity_cost(100_000, bill.value, 1.0, 1)
    ex.append(
        {
            "asset": "collectibles / precious_metals / crypto",
            "calc": "Opportunity cost of holding a non-yielding asset for 1 year",
            "inputs": [asdict(bill), asdict(Input("storage/insurance cost %", 1.0, h, "assumption"))],
            "result": {k: round(v, 2) for k, v in oc.items()},
        }
    )
    lc = liquidity_cost(100_000, 15, 3, bill.value)
    ex.append(
        {
            "asset": "collectibles / watches",
            "calc": "Liquidity cost: 15% round trip, 3 months to sell",
            "inputs": [asdict(bill), asdict(Input("round-trip cost %", 15, h, "assumption"))],
            "result": {k: round(v, 2) for k, v in lc.items()},
        }
    )
    return ex


REQUIRED_INPUTS = {
    "fixed_income": [
        "coupon, maturity, payment frequency",
        "yield or price",
        "spread duration (credit)",
        "inflation-indexation flag (real vs nominal)",
        "call features (not modelled)",
    ],
    "public_equities": [
        "forward cash flow or earnings",
        "assumed equity risk premium",
        "assumed long-run growth",
        "current multiple",
    ],
    "residential_real_estate": ["loan principal, rate, term, fixed/ARM reset dates"],
    "commercial_real_estate": [
        "NOI",
        "cap rate",
        "loan balance, rate, amortization, maturity",
        "lender DSCR covenant",
    ],
    "private_businesses": [
        "EBITDA",
        "purchase multiple",
        "debt/EBITDA",
        "floating vs fixed rate",
        "capex",
        "tax rate",
        "amortization",
    ],
    "alternatives_crypto": [
        "position value",
        "storage/insurance cost",
        "round-trip transaction cost",
        "expected time to sell",
        "user-supplied income elasticity (if any)",
    ],
}


def render(store: Store, as_of) -> str:
    out = [
        f"# Cross-asset sensitivities — {as_of}",
        "",
        f"Methodology `{METHOD}`. Deterministic arithmetic under explicit assumptions: each line changes ONE input "
        "and holds the rest fixed. **Not forecasts.** Inputs marked *hypothetical* are illustrative placeholders; "
        "*observed* inputs come from the store. Treasury yields do not mechanically determine equity, real estate, "
        "crypto or collectible prices: risk premia, growth expectations and asset-specific demand move too.",
        "",
    ]
    for e in worked_examples(store):
        out.append(f"## {e['asset']}: {e['calc']}")
        out.append(
            "Inputs: "
            + "; ".join(
                f"{i['name']} = {i['value']:,.2f} ({i['kind']}, {i['source']})"
                if isinstance(i["value"], int | float)
                else f"{i['name']}"
                for i in e["inputs"]
            )
        )
        out.append("")
        out += [
            f"- {k}: {v:,.2f}" if isinstance(v, int | float) else f"- {k}: {v}"
            for k, v in e["result"].items()
        ]
        out.append("")
    out.append("## Inputs a future integration must supply")
    out += [f"- {a}: {', '.join(v)}" for a, v in REQUIRED_INPUTS.items()]
    return "\n".join(out) + "\n"
