"""Financial-conditions research report (methodology `financial-conditions-v1`).

Describes US financial conditions along four dimensions that are kept separate on purpose, because they can move in
different directions and answer different questions:

1. COSTS: what borrowing costs today (policy rate, overnight rates, Treasury nominal/real yields, mortgage rate,
   model estimates of the term premium).
2. AVAILABILITY: whether lenders are willing to lend and credit is growing (SLOOS standards by loan type, bank
   credit growth by type, nominal and approximately real).
3. QUALITY: how borrowers are performing (delinquency and charge-off rates by loan type; corporate credit spread and
   excess bond premium where permitted).
4. STRESS: whether financial markets and funding markets are strained (OFR FSI, SOFR minus EFFR, reserves, ON RRP).

Each line reports the latest value and period, changes over two defined windows, the percentile of the latest value
within the series' own stored history (window stated per line) and the source. There is deliberately NO composite
score, ranking or "tight/loose" verdict: the dimensions are not commensurable and a weighting would be an untested
model. Lines whose registry keys are not registered or have no stored observations are listed as unavailable.

Windows (applied identically to every line):
- Δ3m / Δ12m: latest value minus the value at the latest observation on or before the same date 3 / 12 months
  earlier. Daily and weekly series accept an observation up to 7 days before that date; monthly and quarterly series
  require that exact period; the policy rate uses the rate in force on that date. Quarterly series: Δ3m = one quarter.
- Percentile: share of all stored observations of that measure (from the first stored period to the latest) that
  are at or below the latest value, in percent (policy rate: share of calendar days, since it is a step function). History windows differ by series, so percentiles are not comparable
  across lines and are descriptive, not signals.

Derived measures (our calculations, labelled as such): spreads between two stored series, 12-month averages of the
Board's break-adjusted H.8 growth rates, y/y growth from levels, and "real" growth approximated as nominal growth
minus headline PCE price inflation (y/y).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

import pandas as pd

from macro_lab.registry import BY_KEY, SOURCE_NAMES, Frequency
from macro_lab.store import Store

FINANCIAL_CONDITIONS_VERSION = "financial-conditions-v1"

DIMENSIONS = {
    "costs": "1. Financing costs",
    "availability": "2. Credit availability",
    "quality": "3. Borrower quality",
    "stress": "4. Financial stress",
}

PCE_KEY = "PCE_PRICE"  # deflator for approximate real growth


@dataclass(frozen=True)
class Line:
    dimension: str
    label: str
    keys: tuple[str, ...]  # registry keys required (first = primary)
    kind: str  # rate | survey | ratio | spread | growth_h8 | growth_level | balance | index
    unit: str  # display unit of the value
    change_unit: str  # display unit of changes: bp | pp | pt | $bn
    note: str = ""
    estimate: bool = False  # model estimate, not an observed price or statistic
    fallback: tuple[str, ...] = field(default_factory=tuple)  # growth_h8: level key used if growth key absent


L = Line
LINES: list[Line] = [
    # ---------------------------------------------------------------- 1. costs
    L("costs", "Federal funds target range, upper limit", ("FFR_UPPER",), "rate", "%", "bp"),
    L("costs", "Effective federal funds rate (EFFR)", ("EFFR",), "rate", "%", "bp"),
    L("costs", "SOFR", ("SOFR",), "rate", "%", "bp"),
    L("costs", "2-year Treasury par yield", ("UST2Y",), "rate", "%", "bp"),
    L("costs", "10-year Treasury par yield", ("UST10Y",), "rate", "%", "bp"),
    L("costs", "10-year TIPS real par yield", ("TIPS10Y",), "rate", "%", "bp"),
    L("costs", "30-year fixed mortgage rate (PMMS)", ("MORTGAGE30",), "rate", "%", "bp"),
    L(
        "costs",
        "Mortgage rate minus 10-year Treasury",
        ("MORTGAGE30", "UST10Y"),
        "spread",
        "pp",
        "bp",
        note="Derived: PMMS weekly rate minus the 10y par yield on the same date (or up to 3 days earlier).",
    ),
    L(
        "costs",
        "10-year term premium, Kim–Wright",
        ("TERM_PREMIUM_10Y_KW",),
        "rate",
        "pp",
        "bp",
        note="Model estimate (zero-coupon); Board staff research product.",
        estimate=True,
    ),
    L(
        "costs",
        "10-year term premium, ACM",
        ("TERM_PREMIUM_10Y_ACM",),
        "rate",
        "pp",
        "bp",
        note="Model estimate; re-estimated monthly by the NY Fed.",
        estimate=True,
    ),
    # ---------------------------------------------------------------- 2. availability
    L(
        "availability",
        "SLOOS: C&I standards, large & middle-market firms",
        ("SLOOS_CI",),
        "survey",
        "net %",
        "pp",
    ),
    L("availability", "SLOOS: C&I standards, small firms", ("SLOOS_CI_SMALL",), "survey", "net %", "pp"),
    L("availability", "SLOOS: credit card standards", ("SLOOS_CONSUMER_CC",), "survey", "net %", "pp"),
    L("availability", "SLOOS: auto loan standards", ("SLOOS_AUTO",), "survey", "net %", "pp"),
    L("availability", "SLOOS: GSE-eligible mortgage standards", ("SLOOS_MORTGAGE",), "survey", "net %", "pp"),
    L(
        "availability",
        "SLOOS: CRE standards, nonfarm nonresidential",
        ("SLOOS_CRE",),
        "survey",
        "net %",
        "pp",
    ),
    L(
        "availability",
        "SLOOS: CRE standards, construction & land development",
        ("SLOOS_CRE_CONSTR",),
        "survey",
        "net %",
        "pp",
    ),
    L(
        "availability",
        "SLOOS: C&I loan DEMAND, large & middle-market (context)",
        ("SLOOS_CI_DEMAND",),
        "survey",
        "net %",
        "pp",
        note="Demand, not supply: net % of banks reporting stronger demand.",
    ),
    *[
        L(
            "availability",
            f"Bank credit growth: {name}",
            (f"{k}_GROWTH",),
            "growth_h8",
            "% (≈y/y)",
            "pp",
            fallback=(k,),
        )
        for k, name in [
            ("BANK_CREDIT", "total bank credit"),
            ("CI_LOANS", "C&I loans"),
            ("CONSUMER_LOANS_BANKS", "consumer loans"),
            ("CC_LOANS_BANKS", "credit cards & other revolving"),
            ("RE_LOANS", "real estate loans"),
            ("RRE_LOANS", "residential real estate loans"),
            ("CRE_LOANS", "commercial real estate loans"),
        ]
    ],
    L(
        "availability",
        "Consumer credit outstanding (G.19), y/y",
        ("CONSUMER_CREDIT",),
        "growth_level",
        "% y/y",
        "pp",
        note="All holders (banks and nonbanks); y/y from levels, not break-adjusted.",
    ),
    # ---------------------------------------------------------------- 3. quality
    *[
        L("quality", label, (k,), "ratio", "%", "pp")
        for k, label in [
            ("DELINQ_CONSUMER", "Delinquency rate: consumer loans"),
            ("DELINQ_CC", "Delinquency rate: credit cards"),
            ("DELINQ_RRE", "Delinquency rate: residential real estate"),
            ("DELINQ_CRE", "Delinquency rate: commercial real estate"),
            ("DELINQ_CI", "Delinquency rate: C&I loans"),
            ("CHGOFF_CC", "Charge-off rate: credit cards (annualized)"),
            ("CHGOFF_RRE", "Charge-off rate: residential real estate (annualized)"),
            ("CHGOFF_CRE", "Charge-off rate: commercial real estate (annualized)"),
            ("CHGOFF_CI", "Charge-off rate: C&I loans (annualized)"),
        ]
    ],
    L(
        "quality",
        "Gilchrist–Zakrajšek corporate credit spread",
        ("GZ_SPREAD",),
        "rate",
        "pp",
        "bp",
        note="Index constructed by Board staff from bond prices; whole history may revise monthly.",
    ),
    L(
        "quality",
        "Excess bond premium (EBP)",
        ("EBP",),
        "rate",
        "pp",
        "bp",
        note="Model residual: GZ spread not explained by expected default risk.",
        estimate=True,
    ),
    # ---------------------------------------------------------------- 4. stress
    L(
        "stress",
        "OFR Financial Stress Index",
        ("OFR_FSI",),
        "index",
        "index (0 = average)",
        "pt",
        note="Global, 33 market variables; positive = above-average stress.",
    ),
    L("stress", "OFR FSI: credit contribution", ("OFR_FSI_CREDIT",), "index", "index", "pt"),
    L("stress", "OFR FSI: funding contribution", ("OFR_FSI_FUNDING",), "index", "index", "pt"),
    L(
        "stress",
        "SOFR minus EFFR",
        ("SOFR", "EFFR"),
        "spread",
        "pp",
        "bp",
        note="Derived: same-date difference; quarter-end and settlement dates cause spikes.",
    ),
    L("stress", "Reserve balances with Federal Reserve Banks", ("RESERVES",), "balance", "$bn", "$bn"),
    L("stress", "Reverse repos with others (mostly ON RRP)", ("ON_RRP",), "balance", "$bn", "$bn"),
]

STEP_KEYS = {"FFR_UPPER", "FFR_LOWER"}


# ---------------------------------------------------------------- data access
def _series(store: Store, key: str, as_of: datetime | None) -> pd.Series:
    df = store.series(key, as_of=as_of)
    if df.empty:
        return pd.Series(dtype=float)
    s = pd.Series(df["value"].astype(float).to_numpy(), index=pd.DatetimeIndex(pd.to_datetime(df["period"])))
    return s.dropna().sort_index()


def _tolerance(key: str) -> pd.Timedelta | None:
    """Max gap allowed between the target date and the observation used; None = step function (any gap)."""
    if key in STEP_KEYS:
        return None
    ind = BY_KEY.get(key)
    if ind is not None and ind.frequency in (Frequency.DAILY, Frequency.WEEKLY):
        return pd.Timedelta(days=7)
    return pd.Timedelta(0)


def _value_at(s: pd.Series, target: pd.Timestamp, tol: pd.Timedelta | None) -> float | None:
    past = s[:target]
    if past.empty:
        return None
    if tol is not None and target - past.index[-1] > tol:
        return None
    return float(past.iloc[-1])


def _change(
    s: pd.Series, months: int, tol: pd.Timedelta | None, ref: pd.Timestamp | None = None
) -> float | None:
    """Latest value minus the value `months` before the reference date (default: the latest observation).

    Step functions (tol None, e.g. the policy rate) are measured from the report date: the rate in force now
    minus the rate in force then."""
    if s.empty:
        return None
    t = s.index[-1] if ref is None else ref
    past = _value_at(s, t - pd.DateOffset(months=months), tol)
    return None if past is None else float(s.iloc[-1]) - past


def _percentile(s: pd.Series) -> float | None:
    return None if s.empty else float((s <= s.iloc[-1]).mean() * 100)


def _daily_steps(s: pd.Series, end: pd.Timestamp) -> pd.Series:
    """A step series (value in force from each decision date) expanded to calendar days through `end`."""
    idx = pd.date_range(s.index[0], max(end, s.index[-1]), freq="D")
    return s[~s.index.duplicated(keep="last")].reindex(idx).ffill()


def _spread(a: pd.Series, b: pd.Series, tol_days: int) -> pd.Series:
    """a minus b, with b taken on a's date or up to `tol_days` earlier."""
    if a.empty or b.empty:
        return pd.Series(dtype=float)
    left = a.rename("a").to_frame().reset_index(names="d")
    right = b.rename("b").to_frame().reset_index(names="d")
    m = pd.merge_asof(left, right, on="d", tolerance=pd.Timedelta(days=tol_days), direction="backward")
    m = m.dropna()
    return pd.Series((m["a"] - m["b"]).to_numpy(), index=pd.DatetimeIndex(m["d"]))


def _yoy_from_level(s: pd.Series) -> pd.Series:
    # Exact 12-month-earlier period only (monthly levels stored on the 1st of the month).
    if s.empty:
        return s
    prior = s.reindex(s.index - pd.DateOffset(months=12))
    out = (s.to_numpy() / prior.to_numpy() - 1) * 100
    return pd.Series(out, index=s.index).dropna()


def _mean12_of_monthly_rates(s: pd.Series) -> pd.Series:
    """12-month average of monthly annualized growth rates, only where 12 consecutive months exist."""
    if s.empty:
        return s
    full = s.asfreq("MS")
    return full.rolling(12, min_periods=12).mean().dropna()


# ---------------------------------------------------------------- assessment
def _availability_of(keys: tuple[str, ...], store: Store, as_of) -> tuple[dict[str, pd.Series], str | None]:
    got: dict[str, pd.Series] = {}
    for k in keys:
        if k not in BY_KEY:
            return got, f"{k} not registered"
        s = _series(store, k, as_of)
        if s.empty:
            return got, f"{k} has no stored observations"
        got[k] = s
    return got, None


def _source(keys) -> str:
    names = []
    for k in keys:
        ind = BY_KEY.get(k)
        n = SOURCE_NAMES.get(ind.source, ind.source.value) if ind else "unknown"
        if n not in names:
            names.append(n)
    return "; ".join(names)


def _period_label(ts: pd.Timestamp, key: str) -> str:
    ind = BY_KEY.get(key)
    f = ind.frequency if ind else None
    if f == Frequency.QUARTERLY:
        return f"{ts.year}-Q{(ts.month - 1) // 3 + 1}"
    if f == Frequency.MONTHLY:
        return f"{ts:%Y-%m}"
    return f"{ts:%Y-%m-%d}"


def _pce_yoy(store: Store, as_of) -> pd.Series:
    if PCE_KEY not in BY_KEY:
        return pd.Series(dtype=float)
    return _yoy_from_level(_series(store, PCE_KEY, as_of))


def _evaluate(line: Line, store: Store, as_of, pce: pd.Series) -> dict:
    base = {
        "dimension": line.dimension,
        "label": line.label,
        "keys": list(line.keys),
        "kind": line.kind,
        "unit": line.unit,
        "change_unit": line.change_unit,
        "estimate": line.estimate,
        "note": line.note,
    }
    got, missing = _availability_of(line.keys, store, as_of)
    method = ""
    keys_used = line.keys
    if missing and line.kind == "growth_h8" and line.fallback:
        got2, missing2 = _availability_of(line.fallback, store, as_of)
        if not missing2:
            got, missing, keys_used = got2, None, line.fallback
            method = "y/y from levels (NOT break-adjusted: the Board's break-adjusted growth series is unavailable)"
    if missing:
        return base | {"available": False, "reason": missing}

    primary = keys_used[0]
    tol = _tolerance(primary)
    s = got[primary]
    scale = 1.0
    if line.kind == "spread":
        s = _spread(got[line.keys[0]], got[line.keys[1]], tol_days=0 if line.keys == ("SOFR", "EFFR") else 3)
        tol = pd.Timedelta(days=7)
        method = f"{line.keys[0]} minus {line.keys[1]} (our calculation)"
    elif line.kind == "growth_h8":
        if keys_used == line.keys:
            s = _mean12_of_monthly_rates(s)
            method = "12-month average of the Board's break-adjusted annualized monthly growth rates (our calculation)"
        else:
            s = _yoy_from_level(s)
    elif line.kind == "growth_level":
        s = _yoy_from_level(s)
        method = "y/y % change of the stored level (our calculation)"
    elif line.kind == "balance":
        scale = 1 / 1000  # millions -> billions of dollars
    if s.empty:
        return base | {"available": False, "reason": f"{primary}: not enough history for this measure"}
    s = s * scale
    latest_ts = s.index[-1]
    ref = None
    if tol is None:  # step function: rate in force at the report date
        ref = pd.Timestamp(as_of.date() if as_of else datetime.now(UTC).date())
    out = base | {
        "available": True,
        "keys_used": list(keys_used),
        "method": method,
        "value": float(s.iloc[-1]),
        "period": _period_label(latest_ts, primary),
        "change_3m": _change(s, 3, tol, ref),
        "change_12m": _change(s, 12, tol, ref),
        "percentile": _percentile(_daily_steps(s, ref) if ref is not None else s),
        "percentile_basis": "days in force" if ref is not None else "observations",
        "history_start": _period_label(s.index[0], primary),
        "history_n": int(len(s)),
        "source": _source(keys_used),
    }
    if line.kind in ("growth_h8", "growth_level"):
        p = pce[:latest_ts]
        if not p.empty:
            out["real_value"] = out["value"] - float(p.iloc[-1])
            out["real_deflator_period"] = f"{p.index[-1]:%Y-%m}"
    return out


def assess(store: Store, as_of: datetime | None = None) -> dict:
    """Financial-conditions snapshot by dimension. `as_of` (datetime) restricts to what the store knew then."""
    as_of = as_of if isinstance(as_of, datetime) else None
    pce = _pce_yoy(store, as_of)
    lines = [_evaluate(line, store, as_of, pce) for line in LINES]
    dims = {d: [x for x in lines if x["dimension"] == d] for d in DIMENSIONS}
    return {
        "methodology": FINANCIAL_CONDITIONS_VERSION,
        "as_of": as_of.isoformat() if as_of else None,
        "dimensions": dims,
        "unavailable": [{"label": x["label"], "reason": x["reason"]} for x in lines if not x["available"]],
        "deflator": PCE_KEY if not pce.empty else None,
        "limitations": limitations(lines),
    }


def limitations(lines: list[dict]) -> list[str]:
    avail = {k for x in lines if x["available"] for k in x["keys_used"]}
    out = []
    if not {"GZ_SPREAD", "EBP"} & avail:
        out.append(
            "Corporate credit spreads are MISSING: the Board's GZ spread/EBP is not stored, and ICE BofA option-"
            "adjusted spreads are licensed (not ingested, even via aggregators). No Treasury-only proxy is "
            "substituted."
        )
    else:
        out.append(
            "Corporate credit: only the Board's GZ spread and EBP (monthly, US non-financial senior unsecured bonds; "
            "staff research product whose whole history can revise). No high-yield or rating-bucket OAS (ICE BofA is "
            "licensed), no CDS, leveraged-loan or private-credit data."
        )
    if not {"TERM_PREMIUM_10Y_KW", "TERM_PREMIUM_10Y_ACM"} & avail:
        out.append(
            "Term premium estimates are not stored; yields cannot be split into expectations and premium."
        )
    else:
        out.append(
            "Term premia are MODEL ESTIMATES (Kim–Wright, ACM) that differ by construction and are revised; neither is "
            "an observed price."
        )
    out += [
        "SLOOS figures are net percentages of ~70-80 domestic banks (direction of change in standards, not their "
        "level), quarterly and dated by survey quarter. Mortgage categories start 2015 and CRE categories 2013-Q4; "
        "older discontinued SLOOS series are not spliced, so percentiles for those lines cover short histories.",
        "Bank credit covers commercial banks only (H.8): nonbank lenders, private credit, bonds and securitization "
        "are not included. Growth uses the Board's break-adjusted rates; published H.8 levels are not fully "
        "break-adjusted. The 12-month average of annualized monthly rates approximates y/y growth.",
        "'Real' growth subtracts headline PCE inflation (y/y, latest month available on or before the credit "
        "month): an approximation, our calculation.",
        "Delinquency and charge-off rates cover commercial banks only and arrive ~2 months after quarter end.",
        "The OFR FSI is a global market-based index (zero = average stress over its history); its category values "
        "are contributions that sum to the headline. Funding-market lines (SOFR-EFFR, reserves, ON RRP) are levels "
        "and spreads, not stress thresholds.",
        "Percentiles are within each series' own stored history (start shown per line); histories differ, so "
        "percentiles are not comparable across lines and are not signals. No composite score or ranking is formed.",
        "No market-implied policy path, consensus expectations or asset prices are used.",
    ]
    return out


# ---------------------------------------------------------------- rendering
def _fmt_value(x: dict) -> str:
    v = x["value"]
    if x["kind"] == "balance":
        return f"${v:,.0f} bn"
    if x["kind"] in ("growth_h8", "growth_level"):
        return f"{v:.1f}%"
    if x["kind"] == "index":
        return f"{v:.2f}"
    if x["kind"] == "survey":
        return f"{v:.1f}"
    if x["unit"] == "%":
        return f"{v:.2f}%"
    return f"{v:.2f} pp"


def _fmt_change(c: float | None, unit: str) -> str:
    if c is None:
        return "n/a"
    if unit == "bp":
        return f"{c * 100:+.0f} bp"
    if unit == "$bn":
        return f"{c:+,.0f} bn"
    if unit == "pt":
        return f"{c:+.2f}"
    return f"{c:+.1f} pp" if abs(c) >= 1 else f"{c:+.2f} pp"


def _row(x: dict) -> str:
    label = x["label"] + (" *(model estimate)*" if x["estimate"] else "")
    value = _fmt_value(x)
    if "real_value" in x:
        value += f" (real ≈ {x['real_value']:.1f}%, PCE {x['real_deflator_period']})"
    pct = "n/a" if x["percentile"] is None else f"{x['percentile']:.0f}"
    if x.get("percentile_basis") == "days in force":
        pct += " (time-weighted)"
    hist = f"{x['history_start']}–{x['period']} (n={x['history_n']})"
    notes = "; ".join(n for n in (x.get("method"), x.get("note")) if n)
    return (
        f"| {label} | {value} | {x['period']} | {_fmt_change(x['change_3m'], x['change_unit'])} | "
        f"{_fmt_change(x['change_12m'], x['change_unit'])} | {pct} | {hist} | {x['source']} | {notes} |"
    )


def render(store: Store, as_of: datetime | str | None = None) -> str:
    a = assess(store, as_of if isinstance(as_of, datetime) else None)
    out = [
        "# US financial conditions report",
        "",
        f"Methodology `{FINANCIAL_CONDITIONS_VERSION}` · data as of {as_of if as_of is not None else 'latest stored'}"
        " UTC. Research only: no recommendations, no composite score, no ranking. Four dimensions are reported "
        "separately because they can diverge: what credit **costs**, whether it is **available**, how borrowers "
        "are **performing**, and whether markets are **stressed**.",
        "",
        "**Windows.** Δ3m / Δ12m = latest value minus the value at the latest observation on or before the same "
        "date 3 / 12 months earlier (daily/weekly: within 7 days; monthly/quarterly: that exact period; policy "
        "rate: rate in force). Quarterly Δ3m = one quarter. **Percentile** = share of the series' stored history "
        "(window shown per line) at or below the latest value; for the policy rate, share of calendar days since the "
        "first stored decision.",
        "",
    ]
    header = [
        "| Measure | Value | Period | Δ3m | Δ12m | Percentile (0-100) | History window | Source | Method / notes |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for d, title in DIMENSIONS.items():
        rows = a["dimensions"][d]
        have = [x for x in rows if x["available"]]
        out += [f"## {title}", ""]
        if have:
            out += header + [_row(x) for x in have] + [""]
        else:
            out += ["No data available for this dimension.", ""]
        missing = [x for x in rows if not x["available"]]
        if missing:
            out.append("Unavailable: " + "; ".join(f"{x['label']} ({x['reason']})" for x in missing) + ".")
            out.append("")
    out += ["## Limitations", ""] + [f"- {t}" for t in a["limitations"]] + [""]
    used = sorted(
        {k for rows in a["dimensions"].values() for x in rows if x["available"] for k in x["keys_used"]}
    )
    out += ["## Series used", "", ", ".join(f"`{k}`" for k in used) or "none", ""]
    return "\n".join(out)


__all__: list[str] = ["FINANCIAL_CONDITIONS_VERSION", "LINES", "assess", "render", "limitations"]


METHOD = FINANCIAL_CONDITIONS_VERSION


def export_rows(store: Store) -> list[dict]:
    """One descriptive record per dimension for the advisory export (export.py v3); no score or ranking."""
    a = assess(store)
    out = []
    for dim, rows in a["dimensions"].items():
        avail = [x for x in rows if x.get("available")]
        parts = []
        ev = []
        for x in avail:
            pct = f", percentile {x['percentile']:.0f}" if x.get("percentile") is not None else ""
            parts.append(f"{x['label']} {_fmt_value(x)} ({x['period']}{pct})")
            v = x.get("value")
            ev.append(
                {
                    "indicator": "+".join(x.get("keys_used") or x["keys"]),
                    "measure": x.get("method") or "value",
                    "value": None if v is None else float(v),
                    "display": _fmt_value(x),
                    "period": str(x.get("period")),
                    "source": x.get("source") or "",
                    "first_seen_at": None,
                    "vintage_kind": None,
                }
            )
        out.append(
            {
                "dimension": dim,
                "title": f"US financial conditions — {DIMENSIONS.get(dim, dim)}",
                "summary": "; ".join(parts)
                + ". Percentiles are versus each series' own history; no composite score.",
                "evidence": ev,
                "unavailable": [f"{x['label']}: unavailable" for x in rows if not x.get("available")],
            }
        )
    return out
