"""Cross-asset transmission framework (methodology `cross-asset-v1`).

Maps macro mechanisms to asset classes as documented research hypotheses: theory, empirical evidence (published
literature cited by author/year; no numbers are invented), asset-specific considerations, offsetting effects,
limitations and a qualitative confidence. The current state of each transmission channel is read from this lab's
stored, permitted data (rates, credit standards, liquidity). Asset prices and returns are NOT ingested: no permitted
free source has been verified for equities, crypto, metals, real estate or collectibles, and none is fabricated.

This module does not duplicate asset-specific labs: it describes the macro side of each channel only.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from macro_lab.research import tools as T
from macro_lab.store import Store

CROSS_ASSET_VERSION = "cross-asset-v1"

ASSET_CLASSES = {
    "public_equities": "Public equities",
    "fixed_income": "Fixed income",
    "cash": "Cash and T-bills",
    "crypto": "Crypto assets",
    "residential_real_estate": "Residential real estate",
    "commercial_real_estate": "Commercial real estate",
    "private_businesses": "Private businesses",
    "collectibles": "Collectibles",
    "precious_metals": "Precious metals",
    "watches_alternatives": "Watches and other alternatives",
    "human_capital": "Human capital and technology",
}


@dataclass(frozen=True)
class Mechanism:
    mechanism_id: str
    title: str
    channel: str  # which macro variable moves
    theory: str
    evidence: str
    limitations: str
    indicators: tuple[str, ...]
    assets: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    # asset -> (asset-specific consideration, offsetting effects, confidence low|medium|high)


MECHANISMS: list[Mechanism] = [
    Mechanism(
        "real-discount-rate",
        "Higher real yields raise discount rates",
        "10y TIPS real yield",
        "Asset values are the present value of expected cash flows (or services). A higher real discount rate lowers "
        "the present value, most for long-duration claims whose cash flows lie far in the future.",
        "Monetary tightening surprises are followed by lower equity prices on announcement days (Bernanke & Kuttner, "
        "2005); much of the response reflects higher expected excess returns (risk premia) rather than lower expected "
        "dividends. Real yields and long-duration asset valuations co-move over many periods, but the relationship is "
        "not stable across regimes.",
        "Real yields reflect expected real policy rates and a term premium; the two can have different effects. "
        "Valuation effects can be offset by stronger expected cash flows when real yields rise because growth is "
        "strong.",
        ("TIPS10Y", "UST10Y"),
        {
            "public_equities": (
                "Long-duration (growth, unprofitable) equities are most rate-sensitive; value and "
                "financials less so.",
                "Earnings growth if real yields rise on stronger growth.",
                "medium",
            ),
            "fixed_income": (
                "Price falls in proportion to duration; higher yields raise forward income.",
                "Higher carry; flight-to-quality rallies in downturns.",
                "high",
            ),
            "commercial_real_estate": (
                "Cap rates tend to move with long-term rates with a lag; refinancing at higher "
                "rates stresses leveraged owners.",
                "Rent growth in supply-constrained sectors.",
                "medium",
            ),
            "residential_real_estate": (
                "Higher mortgage rates reduce affordability; existing owners with low fixed "
                "rates are reluctant to sell (lock-in), constraining supply.",
                "Lower supply can support prices even as volumes fall.",
                "medium",
            ),
            "precious_metals": (
                "Gold has no cash flow; a higher real yield raises its opportunity cost.",
                "Central-bank purchases and safe-haven demand; the gold–real-yield relationship has "
                "broken down for long periods (Erb & Harvey, 2013).",
                "low",
            ),
            "crypto": (
                "No cash flows; valuation driven by adoption and liquidity; behaves like a high-beta risk asset "
                "in recent years.",
                "Idiosyncratic adoption, regulatory and technology shocks.",
                "low",
            ),
            "private_businesses": (
                "Private valuations follow public multiples with a lag; higher hurdle rates for "
                "owners' own investment.",
                "Illiquidity and stale marks hide repricing.",
                "low",
            ),
        },
    ),
    Mechanism(
        "policy-rate-cash-yield",
        "Policy rate sets the return on cash and short-term funding costs",
        "Fed funds target range, EFFR, SOFR, 3m T-bill",
        "Short-term interest rates follow the policy rate. Cash returns rise with the policy rate; floating-rate "
        "borrowing costs rise immediately, fixed-rate costs only when debt reprices.",
        "Money-market rates track the administered policy rate closely in the ample-reserves regime (by construction). "
        "Transmission to loan rates varies by contract type and competition (Federal Reserve communications; "
        "bank-lending-channel literature, e.g. Bernanke & Gertler, 1995).",
        "Real cash returns depend on realized inflation; a backward-looking real policy rate proxy is not the same as "
        "the stance of policy relative to an unobservable neutral rate.",
        ("FFR_UPPER", "FFR_LOWER", "EFFR", "SOFR", "UST3M", "PCE_CORE"),
        {
            "cash": (
                "Nominal yield ≈ T-bill/money-market rate; the real return is that rate minus inflation.",
                "Reinvestment risk when rates fall.",
                "high",
            ),
            "private_businesses": (
                "Small and private firms rely more on floating-rate bank credit; costs rise quickly.",
                "Pricing power in strong demand.",
                "medium",
            ),
            "public_equities": (
                "Higher cash yields raise the hurdle for risky assets (competition for capital).",
                "Corporate cash balances earn more.",
                "low",
            ),
        },
    ),
    Mechanism(
        "inflation-real-value",
        "Inflation erodes nominal claims and supports some real assets",
        "Core/headline PCE and CPI inflation; inflation compensation",
        "Unexpected inflation transfers value from nominal lenders to nominal borrowers. Assets whose cash flows or "
        "prices adjust with the price level can preserve real value; nominal bonds and cash cannot (beyond their "
        "yield).",
        "US equities have historically been a poor short-run hedge against inflation surprises, while commodities "
        "and TIPS hedge better by construction (e.g. Fama & Schwert, 1977; Bodie, 1976). Long-run real returns of "
        "real assets vary widely by asset and period.",
        "Inflation compensation contains risk and liquidity premia; realized vs expected inflation matter differently.",
        ("PCE_CORE", "PCE_PRICE", "CPI", "UST10Y", "TIPS10Y"),
        {
            "fixed_income": (
                "Nominal bonds lose real value with unexpected inflation; TIPS principal is CPI-indexed.",
                "Higher nominal yields compensate if inflation is expected.",
                "high",
            ),
            "cash": ("Real value falls if rates lag inflation.", "Rates reset quickly.", "high"),
            "residential_real_estate": (
                "Rents and replacement costs tend to rise with inflation over time.",
                "Higher mortgage rates that accompany inflation reduce affordability.",
                "low",
            ),
            "collectibles": (
                "Scarce physical goods are sometimes described as inflation hedges; long-run evidence is "
                "thin and returns are idiosyncratic (Dimson & Spaenjers, 2014).",
                "Wealth effects and liquidity matter more than inflation.",
                "low",
            ),
            "precious_metals": (
                "Popularly viewed as an inflation hedge; reliable only over very long horizons, if at "
                "all (Erb & Harvey, 2013).",
                "Real-yield and dollar effects.",
                "low",
            ),
            "human_capital": (
                "Real wages fall when inflation outpaces nominal wage growth.",
                "Tight labor markets raise nominal wages.",
                "medium",
            ),
        },
    ),
    Mechanism(
        "credit-availability",
        "Credit availability and lending standards",
        "SLOOS net tightening; delinquency",
        "Tighter bank lending standards restrict credit to borrowers without capital-market access, reducing "
        "investment and spending beyond the effect of rates alone (credit channel).",
        "Tighter SLOOS standards have historically been followed by weaker loan growth and activity (e.g. Lown & "
        "Morgan, 2006; Bassett, Chosak, Driscoll & Zakrajšek, 2014).",
        "Survey of standards, not credit quantities; nonbank and private credit are not covered; credit spreads are "
        "not ingested (no permitted source verified).",
        ("SLOOS_CI", "DELINQ_CONSUMER", "CONSUMER_CREDIT"),
        {
            "private_businesses": (
                "Bank-dependent firms are most exposed.",
                "Private credit funds may substitute.",
                "medium",
            ),
            "commercial_real_estate": (
                "CRE is heavily bank-financed; tighter standards hit refinancing.",
                "Debt funds and insurers.",
                "medium",
            ),
            "residential_real_estate": (
                "Mortgage standards affect marginal buyers.",
                "Agency mortgage market.",
                "low",
            ),
            "public_equities": (
                "Small caps and highly levered firms most affected.",
                "Large firms access bond markets.",
                "low",
            ),
        },
    ),
    Mechanism(
        "liquidity-reserves",
        "System liquidity: reserves, Fed balance sheet, ON RRP and TGA",
        "Reserves, Fed total assets, ON RRP, TGA",
        "Changes in the Fed's balance sheet and Treasury cash balances alter bank reserves and money-market "
        "liquidity. Very low reserves can tighten funding markets (e.g. repo pressures).",
        "Repo-rate spikes when reserves were scarce (September 2019) are documented by the Fed and NY Fed; "
        "evidence that balance-sheet changes move risk-asset prices beyond announcement effects is contested.",
        "Liquidity aggregates are noisy weekly series with calendar effects (tax dates, quarter ends).",
        ("RESERVES", "FED_ASSETS", "ON_RRP", "TGA", "SOFR", "EFFR"),
        {
            "fixed_income": (
                "Funding-market stress shows up first in repo (SOFR vs EFFR, vs IORB).",
                "Fed facilities.",
                "medium",
            ),
            "crypto": (
                "Often described as sensitive to liquidity conditions; evidence is short and noisy.",
                "Idiosyncratic shocks dominate.",
                "low",
            ),
            "public_equities": ("Contested channel beyond rates.", "Earnings.", "low"),
        },
    ),
    Mechanism(
        "growth-labor-income",
        "Growth and labor income drive earnings, rents and human-capital returns",
        "Real GDP, payrolls, unemployment, real income",
        "Asset cash flows (profits, rents, business income, wages) depend on real activity and employment.",
        "Corporate profits and employment are procyclical; recessions coincide with earnings declines and higher "
        "unemployment (NBER business-cycle chronology; BEA profits data).",
        "Revised data; markets anticipate growth, so contemporaneous data explain little of asset returns.",
        ("GDP", "PAYROLLS", "UNRATE", "CORP_PROFITS", "REAL_PI_EX_TRANSFERS"),
        {
            "public_equities": (
                "Earnings follow nominal growth and margins.",
                "Valuation changes dominate short run.",
                "medium",
            ),
            "private_businesses": ("Revenue tied to local demand.", "Sector mix.", "medium"),
            "human_capital": (
                "Job security and wage growth; technology changes skill premia.",
                "Productivity gains can raise real wages.",
                "medium",
            ),
            "watches_alternatives": (
                "Luxury and alternative goods depend on high-income wealth and confidence.",
                "Fashion and supply control by manufacturers.",
                "low",
            ),
            "collectibles": ("Demand depends on discretionary wealth.", "Collector-specific trends.", "low"),
        },
    ),
]


def _last(store: Store, key: str, col: str = "value"):
    f = T.frame(store, key)
    if f.empty or col not in f or f[col].dropna().empty:
        return None, None
    s = f[col].dropna()
    return float(s.iloc[-1]), s.index[-1]


def channel_state(store: Store) -> list[dict]:
    """Current state of each channel from stored data; numbers only from observations."""
    rows = []

    def add(mid, label, key, col, fmt):
        v, t = _last(store, key, col)
        rows.append(
            {
                "mechanism": mid,
                "measure": label,
                "series_key": key,
                "field": col,
                "value": v,
                "period": None if t is None else str(pd.Timestamp(t).date()),
                "display": "n/a" if v is None else (fmt(v) if callable(fmt) else fmt.format(v)),
            }
        )

    add("real-discount-rate", "10y TIPS real yield", "TIPS10Y", "value", "{:.2f}%")
    add("real-discount-rate", "10y TIPS 12m change", "TIPS10Y", "chg_12m_bp", "{:+.0f}bp")
    add("real-discount-rate", "10y nominal yield", "UST10Y", "value", "{:.2f}%")
    add("policy-rate-cash-yield", "Effective fed funds rate", "EFFR", "value", "{:.2f}%")
    add("policy-rate-cash-yield", "3-month Treasury bill", "UST3M", "value", "{:.2f}%")
    add("policy-rate-cash-yield", "30y mortgage rate (PMMS)", "MORTGAGE30", "value", "{:.2f}%")
    add("inflation-real-value", "Core PCE inflation y/y", "PCE_CORE", "yoy_pct", "{:.1f}%")
    add("inflation-real-value", "CPI inflation y/y", "CPI", "yoy_pct", "{:.1f}%")
    add("credit-availability", "SLOOS C&I net tightening", "SLOOS_CI", "value", "{:+.1f}%")
    add("credit-availability", "Consumer loan delinquency", "DELINQ_CONSUMER", "value", "{:.2f}%")
    add("liquidity-reserves", "Reserve balances", "RESERVES", "value", lambda x: f"${x / 1000:,.0f}bn")
    add("liquidity-reserves", "ON RRP", "ON_RRP", "value", lambda x: f"${x / 1000:,.1f}bn")
    add("growth-labor-income", "Real GDP y/y", "GDP", "yoy_pct", "{:.1f}%")
    add("growth-labor-income", "Unemployment rate", "UNRATE", "value", "{:.1f}%")
    add("growth-labor-income", "Real income ex transfers y/y", "REAL_PI_EX_TRANSFERS", "yoy_pct", "{:.1f}%")
    b, _ = _last(store, "UST3M")
    c, _ = _last(store, "PCE_CORE", "yoy_pct")
    rows.append(
        {
            "mechanism": "policy-rate-cash-yield",
            "measure": "3m T-bill minus core PCE y/y (backward real cash yield proxy)",
            "series_key": "UST3M-PCE_CORE",
            "field": "derived",
            "value": None if b is None or c is None else b - c,
            "period": None,
            "display": "n/a" if b is None or c is None else f"{b - c:+.2f}pp",
        }
    )
    return rows


def render(store: Store, as_of) -> str:
    state = pd.DataFrame(channel_state(store))
    out = [
        "# Cross-asset transmission report",
        "",
        f"Methodology `{CROSS_ASSET_VERSION}` · data as of {as_of} UTC. This report links observed US macro "
        "conditions to asset classes through documented mechanisms. It contains **no asset prices, returns or "
        "forecasts** (asset-price data is not ingested; no permitted free source has been verified), and **no "
        "allocation or trading recommendations**. Confidence ratings are qualitative judgments about the strength "
        "of the *mechanism*, not about future returns.",
        "",
        "## Current state of the transmission channels (observed data)",
        "",
        "| Channel | Measure | Value | Period | Series |",
        "|---|---|---|---|---|",
    ]
    for r in state.itertuples():
        out.append(f"| {r.mechanism} | {r.measure} | {r.display} | {r.period or ''} | {r.series_key} |")
    out += ["", "## Mechanisms", ""]
    for m in MECHANISMS:
        out += [
            f"### {m.title} (`{m.mechanism_id}`)",
            "",
            f"- **Macro channel:** {m.channel}",
            f"- **Theory:** {m.theory}",
            f"- **Empirical evidence:** {m.evidence}",
            f"- **Limitations:** {m.limitations}",
            "",
            "| Asset class | Asset-specific consideration | Offsetting effects | Confidence |",
            "|---|---|---|---|",
        ]
        for a, (cons, off, conf) in m.assets.items():
            out.append(f"| {ASSET_CLASSES[a]} | {cons} | {off} | {conf} |")
        out.append("")
    out += ["## Coverage by asset class", ""]
    for a, name in ASSET_CLASSES.items():
        ms = [m.mechanism_id for m in MECHANISMS if a in m.assets]
        out.append(f"- **{name}:** {', '.join(ms) if ms else 'no mechanism documented yet'}")
    out += [
        "",
        "## Limitations",
        "",
        "- Asset prices, returns, valuations and flows are not ingested; links cannot be tested here and are "
        "documented hypotheses. Asset-specific labs own asset-level research.",
        "- Credit spreads, term-premium estimates, the dollar exchange rate and household balance sheets (Z.1) "
        "are not ingested; several channels are therefore observed only partially.",
        "- Literature citations describe published findings qualitatively; effect sizes depend on sample and method.",
        "- Collectibles, watches and private businesses have sparse, appraisal-based or transaction-selected price "
        "data; macro sensitivities are especially uncertain.",
        "",
    ]
    return "\n".join(out)
