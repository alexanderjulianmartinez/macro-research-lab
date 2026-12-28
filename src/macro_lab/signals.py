"""Signal framework (methodology `signals-v1`).

A signal is a deterministic, documented condition on stored data. Each carries its trigger definition, the
interpretation, contradictory evidence, an evaluation horizon, an invalidation condition and a validation status.

Trigger rules avoid arbitrary cut-offs: they use signs (e.g. 3m annualized above y/y), a series' own historical
percentiles, or rules published by their authors (Sahm rule). Classes:
- `descriptive`: describes the current state with a widely used rule; no claim about what follows.
- `experimental`: a condition studied in research/studies whose historical association is under forward test.

Validation status: `unvalidated` (no historical or forward evidence yet), `historical_descriptive` (described on
revised historical data only; see the linked study), `forward_tracking` (forward evaluations accumulating).
No signal is validated as predictive; none is a trade or allocation recommendation.

Persistence: `signal_observations` gets one row per signal and data period (append-only; a state change for the
same period is a new row). `signal_evaluations` stores the forward outcome once the horizon has elapsed on data
observed after the signal (append-only).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from macro_lab.research import tools as T
from macro_lab.store import Store, utcnow

SIGNALS_VERSION = "signals-v1"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS signal_observations (
    observation_id VARCHAR PRIMARY KEY,
    signal_id VARCHAR NOT NULL,
    data_period DATE NOT NULL,
    state VARCHAR NOT NULL,
    observed_at TIMESTAMP NOT NULL,
    methodology_version VARCHAR NOT NULL,
    payload JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS signal_evaluations (
    evaluation_id VARCHAR PRIMARY KEY,
    signal_id VARCHAR NOT NULL,
    data_period DATE NOT NULL,
    horizon_end DATE NOT NULL,
    outcome VARCHAR NOT NULL,
    evaluated_at TIMESTAMP NOT NULL,
    methodology_version VARCHAR NOT NULL,
    detail JSON NOT NULL
);
"""

State = Literal["active", "inactive", "insufficient_data"]


@dataclass(frozen=True)
class SignalDef:
    signal_id: str
    title: str
    signal_class: Literal["descriptive", "experimental"]
    trigger: str
    interpretation: str
    horizon: str
    invalidation: str
    validation_status: Literal["unvalidated", "historical_descriptive", "forward_tracking"]
    indicators: tuple[str, ...]
    study: str | None = None
    outcome_rule: str | None = None


@dataclass
class SignalReading:
    definition: SignalDef
    state: State
    data_period: pd.Timestamp | None
    evidence: list[dict] = field(default_factory=list)
    contradictory: list[str] = field(default_factory=list)
    note: str = ""

    def payload(self, observed_at) -> dict:
        d = self.definition
        return {
            "signal_id": d.signal_id,
            "title": d.title,
            "class": d.signal_class,
            "state": self.state,
            "data_period": None if self.data_period is None else self.data_period.date().isoformat(),
            "observed_at": observed_at.isoformat(),
            "methodology_version": SIGNALS_VERSION,
            "trigger": d.trigger,
            "interpretation": d.interpretation,
            "horizon": d.horizon,
            "invalidation": d.invalidation,
            "validation_status": d.validation_status,
            "study": d.study,
            "evidence": self.evidence,
            "contradictory_evidence": self.contradictory,
            "note": self.note,
            "advisory_only": True,
        }


def ensure_schema(store: Store) -> None:
    if not getattr(store, "read_only", False):
        store.con.execute(SCHEMA_SQL)


def _ev(key: str, period, field_: str, value) -> dict:
    return {
        "series_key": key,
        "period": str(pd.Timestamp(period).date()),
        "field": field_,
        "value": None if pd.isna(value) else round(float(value), 4),
    }


# ------------------------------------------------------------------ definitions and evaluators
DEFS: dict[str, SignalDef] = {}
EVALUATORS: dict[str, Callable[[Store], SignalReading]] = {}
OUTCOMES: dict[str, Callable[[Store, pd.Timestamp], dict | None]] = {}


def _register(d: SignalDef):
    def deco(fn):
        DEFS[d.signal_id] = d
        EVALUATORS[d.signal_id] = fn
        return fn

    return deco


_INFL = SignalDef(
    "SIG-INFL-MOMENTUM",
    "Core PCE momentum above trend",
    "experimental",
    "Core PCE price index 3-month annualized rate is above its 12-month rate (sign rule; no threshold).",
    "Recent core inflation is running faster than the past year's pace. Historically (Study C) such accelerations "
    "persisted somewhat more often than the unconditional base rate, but reversals were common.",
    "6 months",
    "Core PCE 3m annualized falls back below its 12-month rate in a subsequent month.",
    "historical_descriptive",
    ("PCE_CORE",),
    "inflation-persistence",
    "Outcome after 6 months: did core PCE 12-month inflation rise (persisted) or not (reversed)?",
)


@_register(_INFL)
def _infl(store: Store) -> SignalReading:
    f = T.frame(store, "PCE_CORE").dropna(subset=["ann3m_pct", "yoy_pct"])
    if f.empty:
        return SignalReading(_INFL, "insufficient_data", None)
    t, r = f.index[-1], f.iloc[-1]
    state = "active" if r["ann3m_pct"] > r["yoy_pct"] else "inactive"
    contra = []
    h = T.frame(store, "PCE_SERVICES_PRICE")
    if (
        not h.empty
        and h["ann3m_pct"].dropna().size
        and h["ann3m_pct"].dropna().iloc[-1] < h["yoy_pct"].dropna().iloc[-1]
    ):
        contra.append("PCE services price momentum (3m annualized) is below its 12-month rate.")
    ulc = T.frame(store, "ULC")
    if not ulc.empty and ulc["yoy_pct"].dropna().size and ulc["yoy_pct"].dropna().iloc[-1] < 2:
        contra.append(
            f"Unit labor cost growth is {ulc['yoy_pct'].dropna().iloc[-1]:.1f}% y/y (subdued labor cost pressure)."
        )
    contra.append("Monthly 3m annualized rates are noisy; one or two months can flip the sign.")
    return SignalReading(
        _INFL,
        state,
        t,
        [_ev("PCE_CORE", t, "ann3m_pct", r["ann3m_pct"]), _ev("PCE_CORE", t, "yoy_pct", r["yoy_pct"])],
        contra,
    )


def _infl_outcome(store: Store, period: pd.Timestamp) -> dict | None:
    f = T.frame(store, "PCE_CORE")["yoy_pct"].dropna()
    end = period + pd.DateOffset(months=6)
    if end not in f.index or period not in f.index:
        return None
    chg = f[end] - f[period]
    return {
        "outcome": "persisted" if chg > 0 else "reversed",
        "horizon_end": end,
        "core_yoy_start": f[period],
        "core_yoy_end": f[end],
        "change_pp": chg,
    }


OUTCOMES[_INFL.signal_id] = _infl_outcome

_SAHM = SignalDef(
    "SIG-SAHM",
    "Sahm rule recession indicator",
    "descriptive",
    "3-month average unemployment rate minus its minimum over the prior 12 months ≥ 0.50pp (rule published by "
    "Claudia Sahm, 2019; threshold is the author's).",
    "The rule historically triggered early in US recessions on revised data; its author has noted it can misfire "
    "when labor supply rises quickly. Reported as a state, not a forecast.",
    "12 months",
    "The indicator falls back below 0.50pp without an NBER-dated recession.",
    "unvalidated",
    ("UNRATE",),
    None,
    "Outcome after 12 months: was the indicator still ≥ 0.50pp, and did payroll growth turn negative?",
)


@_register(_SAHM)
def _sahm(store: Store) -> SignalReading:
    f = T.frame(store, "UNRATE").dropna(subset=["sahm_pp"])
    if f.empty:
        return SignalReading(_SAHM, "insufficient_data", None)
    t, v = f.index[-1], f["sahm_pp"].iloc[-1]
    contra = []
    state = "active" if v >= 0.5 else "inactive"
    cl = T.frame(store, "CLAIMS_INITIAL")
    if not cl.empty and cl["yoy_pct"].dropna().size:
        c = cl["yoy_pct"].dropna().iloc[-1]
        if (state == "active") == (c < 0):
            contra.append(f"Initial claims (4-week average) {c:+.1f}% y/y.")
    return SignalReading(
        _SAHM, state, t, [_ev("UNRATE", t, "sahm_pp", v)], contra, note=f"Current value {v:+.2f}pp."
    )


_CURVE = SignalDef(
    "SIG-CURVE-INVERSION",
    "10y–3m Treasury curve inverted",
    "descriptive",
    "Monthly average 10-year minus 3-month Treasury yield is below zero (sign rule).",
    "An inverted curve means markets price lower short rates ahead and/or term premia are low; inversions preceded "
    "several past US recessions with long and variable lags, and some did not.",
    "12–24 months",
    "The spread returns above zero for three consecutive months.",
    "unvalidated",
    ("UST10Y", "UST3M"),
)


@_register(_CURVE)
def _curve(store: Store) -> SignalReading:
    a = T.frame(store, "UST10Y")["value"].resample("MS").mean()
    b = T.frame(store, "UST3M")["value"].resample("MS").mean()
    s = (a - b).dropna()
    if s.empty:
        return SignalReading(_CURVE, "insufficient_data", None)
    t, v = s.index[-1], s.iloc[-1]
    contra = (
        ["A positive spread can coexist with recession risk if driven by a rising term premium."]
        if v > 0
        else []
    )
    return SignalReading(
        _CURVE,
        "active" if v < 0 else "inactive",
        t,
        [
            {
                "series_key": "UST10Y-UST3M",
                "period": str(t.date()),
                "field": "monthly_avg_spread_pp",
                "value": round(float(v), 3),
            }
        ],
        contra,
        note="Month to date for the latest month.",
    )


_REAL = SignalDef(
    "SIG-REAL-LED-RISE",
    "Real-yield-led rise in long yields",
    "experimental",
    "Over 6 months the 10y Treasury yield rose and the 10y TIPS real yield accounts for more of the change than "
    "inflation compensation (decomposition sign rule; no size threshold).",
    "Rising long yields are being driven by real yields rather than inflation compensation. Study D describes what "
    "followed such episodes since 2003 (small sample). Compensation includes risk and liquidity premia.",
    "12 months",
    "The 6-month change in the 10y yield turns negative, or compensation becomes the larger driver.",
    "historical_descriptive",
    ("UST10Y", "TIPS10Y"),
    "real-yield-driven-rises",
    "Outcome after 12 months: change in payroll growth, core PCE inflation and housing starts (recorded, not scored).",
)


@_register(_REAL)
def _real(store: Store) -> SignalReading:
    n = T.frame(store, "UST10Y")["value"].resample("MS").mean()
    r = T.frame(store, "TIPS10Y")["value"].resample("MS").mean()
    m = pd.DataFrame({"n": n, "r": r}).dropna()
    if len(m) < 7:
        return SignalReading(_REAL, "insufficient_data", None)
    t = m.index[-1]
    dn = (m["n"].iloc[-1] - m["n"].iloc[-7]) * 100
    dr = (m["r"].iloc[-1] - m["r"].iloc[-7]) * 100
    dc = dn - dr
    state = "active" if dn > 0 and dr > dc else "inactive"
    contra = [
        "Inflation compensation is not a pure inflation expectation; a falling compensation can reflect a lower "
        "inflation risk premium or TIPS liquidity effects.",
        "No term-premium estimate is available: a real-yield rise can reflect term premia rather than expected "
        "real policy rates.",
    ]
    return SignalReading(
        _REAL,
        state,
        t,
        [
            {"series_key": "UST10Y", "period": str(t.date()), "field": "chg_6m_bp", "value": round(dn, 1)},
            {"series_key": "TIPS10Y", "period": str(t.date()), "field": "chg_6m_bp", "value": round(dr, 1)},
            {
                "series_key": "UST10Y-TIPS10Y",
                "period": str(t.date()),
                "field": "chg_6m_bp",
                "value": round(dc, 1),
            },
        ],
        contra,
        note="Month to date for the latest month.",
    )


_SPEND = SignalDef(
    "SIG-SPEND-ABOVE-INCOME",
    "Spending outpacing income with low saving",
    "experimental",
    "Real PCE y/y growth exceeds real disposable income y/y growth (sign) AND the personal saving rate is at or "
    "below the 25th percentile of its own trailing 10 years (quarterly data).",
    "Household spending is being sustained partly by a lower saving rate. In Study B consumption growth slowed after "
    "such episodes on average, but no more than after other periods of equally strong spending (consistent with "
    "mean reversion); outcomes varied widely.",
    "4 quarters",
    "Real income growth overtakes consumption growth, or the saving rate rises above its trailing 10-year 25th percentile.",
    "historical_descriptive",
    ("PCE_REAL_Q", "DPI_REAL_Q", "SAVING_RATE_Q"),
    "household-spending-sustainability",
    "Outcome after 4 quarters: change in real PCE y/y growth (recorded).",
)


@_register(_SPEND)
def _spend(store: Store) -> SignalReading:
    c = T.frame(store, "PCE_REAL_Q")["yoy_pct"]
    y = T.frame(store, "DPI_REAL_Q")["yoy_pct"]
    s = T.frame(store, "SAVING_RATE_Q")["value"]
    d = pd.DataFrame({"c": c, "y": y, "s": s}).dropna()
    if len(d) < 41:
        return SignalReading(_SPEND, "insufficient_data", None)
    t = d.index[-1]
    trailing = d["s"].iloc[-41:-1]
    p25 = trailing.quantile(0.25)
    state = "active" if d["c"].iloc[-1] > d["y"].iloc[-1] and d["s"].iloc[-1] <= p25 else "inactive"
    contra = [
        "Aggregate data cannot show which households are drawing down savings or borrowing.",
        "The saving rate is heavily revised; the current reading may change at annual updates.",
    ]
    dq = T.frame(store, "DELINQ_CONSUMER")
    if not dq.empty and dq["chg_4q_pp"].dropna().size and dq["chg_4q_pp"].dropna().iloc[-1] <= 0:
        contra.append(
            f"Consumer loan delinquency is {dq['chg_4q_pp'].dropna().iloc[-1]:+.2f}pp over 4 quarters (not rising)."
        )
    return SignalReading(
        _SPEND,
        state,
        t,
        [
            _ev("PCE_REAL_Q", t, "yoy_pct", d["c"].iloc[-1]),
            _ev("DPI_REAL_Q", t, "yoy_pct", d["y"].iloc[-1]),
            _ev("SAVING_RATE_Q", t, "value", d["s"].iloc[-1]),
            {
                "series_key": "SAVING_RATE_Q",
                "period": str(t.date()),
                "field": "trailing_10y_p25",
                "value": round(float(p25), 2),
            },
        ],
        contra,
    )


_GAP = SignalDef(
    "SIG-GROWTH-JOBS-GAP",
    "Output growth well above payroll growth",
    "experimental",
    "Real GDP y/y growth minus payroll employment y/y growth is at or above the 75th percentile of its history since "
    "1971 (pandemic excluded), outside recessions.",
    "Output is growing much faster than jobs: consistent with productivity gains, delayed hiring or a coming labor "
    "slowdown. Study A found hiring often caught up afterwards on revised data; patterns differed by episode.",
    "4 quarters",
    "The gap falls below its historical 75th percentile.",
    "historical_descriptive",
    ("GDP", "PAYROLLS"),
    "growth-employment-divergence",
)


@_register(_GAP)
def _gap(store: Store) -> SignalReading:
    g = T.frame(store, "GDP")["yoy_pct"]
    p = T.yoy(T.to_quarterly(T.frame(store, "PAYROLLS")["value"]), 4)
    d = pd.DataFrame({"g": g, "p": p}).dropna()
    if d.empty:
        return SignalReading(_GAP, "insufficient_data", None)
    gap = d["g"] - d["p"]
    hist = gap[(gap.index < pd.Timestamp("2020-01-01")) | (gap.index > pd.Timestamp("2021-12-31"))]
    p75 = hist.quantile(0.75)
    t = d.index[-1]
    contra = [
        "GDP and payrolls are both revised; payroll benchmark revisions can change the gap materially.",
        "Gross domestic income and household-survey employment are not checked here.",
    ]
    return SignalReading(
        _GAP,
        "active" if gap.iloc[-1] >= p75 else "inactive",
        t,
        [
            _ev("GDP", t, "yoy_pct", d["g"].iloc[-1]),
            {
                "series_key": "PAYROLLS",
                "period": str(t.date()),
                "field": "quarterly_avg_yoy_pct",
                "value": round(float(d["p"].iloc[-1]), 3),
            },
            {
                "series_key": "GDP-PAYROLLS",
                "period": str(t.date()),
                "field": "gap_pp_p75",
                "value": round(float(p75), 3),
            },
        ],
        contra,
        note=f"Gap {gap.iloc[-1]:.2f}pp vs historical p75 {p75:.2f}pp.",
    )


_LEND = SignalDef(
    "SIG-LENDING-TIGHTENING",
    "Banks tightening C&I lending standards",
    "descriptive",
    "Net percentage of domestic banks tightening standards for C&I loans to large and middle-market firms is above "
    "zero (sign rule).",
    "More banks are tightening than easing business lending standards.",
    "4 quarters",
    "The net percentage returns to zero or below.",
    "unvalidated",
    ("SLOOS_CI",),
)


@_register(_LEND)
def _lend(store: Store) -> SignalReading:
    f = T.frame(store, "SLOOS_CI").dropna(subset=["value"])
    if f.empty:
        return SignalReading(_LEND, "insufficient_data", None)
    t, v = f.index[-1], f["value"].iloc[-1]
    return SignalReading(
        _LEND,
        "active" if v > 0 else "inactive",
        t,
        [_ev("SLOOS_CI", t, "value", v)],
        ["Survey of standards, not volumes or prices of credit; quarterly and small panel."],
    )


# ------------------------------------------------------------------ run, persist, evaluate
def evaluate_all(store: Store) -> list[SignalReading]:
    return [fn(store) for fn in EVALUATORS.values()]


def record(store: Store, readings: list[SignalReading]) -> int:
    """Append a row per signal/data period/state when it is new. Returns rows written."""
    ensure_schema(store)
    now = utcnow()
    n = 0
    for r in readings:
        if r.data_period is None:
            continue
        last = store.con.execute(
            "SELECT state FROM signal_observations WHERE signal_id=? AND data_period=? ORDER BY observed_at DESC LIMIT 1",
            [r.definition.signal_id, r.data_period.date()],
        ).fetchone()
        if last and last[0] == r.state:
            continue
        p = r.payload(now)
        oid = hashlib.sha256(
            f"{r.definition.signal_id}|{r.data_period.date()}|{r.state}|{now.isoformat()}".encode()
        ).hexdigest()[:24]
        store.con.execute(
            "INSERT INTO signal_observations VALUES (?,?,?,?,?,?,?)",
            [
                oid,
                r.definition.signal_id,
                r.data_period.date(),
                r.state,
                now,
                SIGNALS_VERSION,
                json.dumps(p, default=str),
            ],
        )
        n += 1
    return n


def evaluate_forward(store: Store) -> int:
    """Score forward-observed active signals whose horizon has elapsed (only signals first recorded by us)."""
    ensure_schema(store)
    rows = store.con.execute(
        "SELECT signal_id, data_period, min(observed_at) FROM signal_observations WHERE state='active' "
        "GROUP BY signal_id, data_period"
    ).fetchall()
    n = 0
    for sid, period, first_seen in rows:
        fn = OUTCOMES.get(sid)
        if fn is None:
            continue
        done = store.con.execute(
            "SELECT 1 FROM signal_evaluations WHERE signal_id=? AND data_period=?", [sid, period]
        ).fetchone()
        if done:
            continue
        res = fn(store, pd.Timestamp(period))
        if res is None:
            continue
        store.con.execute(
            "INSERT INTO signal_evaluations VALUES (?,?,?,?,?,?,?,?)",
            [
                f"{sid}-{period}",
                sid,
                period,
                pd.Timestamp(res["horizon_end"]).date(),
                res["outcome"],
                utcnow(),
                SIGNALS_VERSION,
                json.dumps({**res, "signal_first_recorded": first_seen}, default=str),
            ],
        )
        n += 1
    return n


def history(store: Store) -> pd.DataFrame:
    ensure_schema(store)
    return store.con.execute(
        "SELECT signal_id, data_period, state, observed_at FROM signal_observations ORDER BY observed_at"
    ).df()


def render(readings: list[SignalReading], as_of) -> str:
    out = [
        "# Signals",
        "",
        f"Methodology `{SIGNALS_VERSION}` · data as of {as_of} UTC. Signals are documented conditions on observed "
        "data. **Descriptive** signals report a state; **experimental** signals are under forward test. None is "
        "validated as predictive, and none is a trade, allocation or timing recommendation.",
        "",
        "| Signal | Class | State | Data period | Validation |",
        "|---|---|---|---|---|",
    ]
    for r in readings:
        d = r.definition
        out.append(
            f"| {d.title} (`{d.signal_id}`) | {d.signal_class} | **{r.state}** | "
            f"{'' if r.data_period is None else r.data_period.date()} | {d.validation_status} |"
        )
    for r in readings:
        d = r.definition
        out += [
            "",
            f"## {d.title} — {r.state}",
            "",
            f"- **Trigger:** {d.trigger}",
            f"- **Interpretation:** {d.interpretation}",
            f"- **Horizon:** {d.horizon}",
            f"- **Invalidation:** {d.invalidation}",
            "- **Evidence:** "
            + "; ".join(f"{e['series_key']} {e['field']} = {e['value']} ({e['period']})" for e in r.evidence),
        ]
        if r.note:
            out.append(f"- **Note:** {r.note}")
        if r.contradictory:
            out.append("- **Contradictory evidence / caveats:** " + " ".join(r.contradictory))
        if d.study:
            out.append(f"- **Study:** `{d.study}` (research/studies/)")
        if d.outcome_rule:
            out.append(f"- **Forward evaluation:** {d.outcome_rule}")
    return "\n".join(out) + "\n"
