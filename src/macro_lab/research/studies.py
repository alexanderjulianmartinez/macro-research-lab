"""Historical studies A-D (descriptive, latest-vintage data unless stated). Methodology `historical-studies-v1`.

Episode thresholds are defined relative to each series' own historical distribution (percentiles), and every
study reports sensitivity to those choices. Outcomes are compared with the unconditional distribution of the same
quantity over the same sample. Nothing here is a forecast or a trading rule.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult, inputs_fingerprint
from macro_lab.store import Store

METHOD = "historical-studies-v1"
PANDEMIC = (pd.Timestamp("2020-01-01"), pd.Timestamp("2021-12-31"))


def _excl_pandemic(s: pd.Series) -> pd.Series:
    return s[(s.index < PANDEMIC[0]) | (s.index > PANDEMIC[1])]


def _pct_rank(s: pd.Series, v: float) -> float:
    s = s.dropna()
    return float((s <= v).mean() * 100) if len(s) else float("nan")


def _f(v, d=1, unit="") -> str:
    return "n/a" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{d}f}{unit}"


# ---------------------------------------------------------------- Study A
def study_growth_employment(store: Store) -> StudyResult:
    keys = ("GDP", "PAYROLLS", "UNRATE", "PRODUCTIVITY", "NFB_OUTPUT", "NFB_HOURS", "GDPC_EQUIP", "GDPC_IPP")
    st = Study(
        "growth-employment-divergence",
        "Study A: Growth and employment divergence",
        "In which historical periods did real output growth stay relatively strong while payroll growth "
        "weakened, and what followed: productivity gains, delayed hiring, or cyclical weakness?",
        ("1971-Q1", "latest"),
        "latest",
        METHOD,
        keys,
    )
    gdp = T.frame(store, "GDP")["yoy_pct"].dropna()
    pay_q = T.to_quarterly(T.frame(store, "PAYROLLS")["value"])
    pay = T.yoy(pay_q, 4).dropna()
    ur = T.to_quarterly(T.frame(store, "UNRATE")["value"])
    df = pd.concat({"gdp_yoy": gdp, "pay_yoy": pay, "unrate": ur}, axis=1).dropna()
    df["gap"] = df["gdp_yoy"] - df["pay_yoy"]
    for k, col in [
        ("PRODUCTIVITY", "prod_yoy"),
        ("NFB_OUTPUT", "nfb_output_yoy"),
        ("NFB_HOURS", "nfb_hours_yoy"),
    ]:
        f = T.frame(store, k)
        df[col] = f["yoy_pct"] if not f.empty else np.nan
    eq, ipp = T.frame(store, "GDPC_EQUIP"), T.frame(store, "GDPC_IPP")
    df["capex_contrib"] = (eq["value"] + ipp["value"]) if not eq.empty and not ipp.empty else np.nan
    df["fwd4_gdp_yoy"] = df["gdp_yoy"].shift(-4)
    df["fwd4_pay_yoy"] = df["pay_yoy"].shift(-4)
    df["fwd4_unrate_chg"] = df["unrate"].shift(-4) - df["unrate"]
    rec = T.recession_quarters()
    df["recession_within_8q"] = [
        bool(any((rec > t) & (rec <= t + pd.DateOffset(months=24)))) for t in df.index
    ]

    def run(gap_pct: float, gdp_floor: str, excl: bool) -> tuple[pd.Series, pd.DataFrame]:
        d = _excl_pandemic(df) if excl else df
        thr_gap = d["gap"].quantile(gap_pct)
        floor = d["gdp_yoy"].median() if gdp_floor == "median" else -np.inf
        mask = (d["gap"] >= thr_gap) & (d["gdp_yoy"] >= floor) & (d.index.isin(rec) == False)  # noqa: E712
        return mask, d

    mask, d = run(0.75, "median", True)
    eps = T.episodes(mask)
    rows = []
    for start, end, n in eps:
        w = d.loc[start:end]
        after = d.loc[end]
        prod_med = d["prod_yoy"].median()
        mech = []
        if w["prod_yoy"].notna().any() and w["prod_yoy"].mean() > prod_med:
            mech.append("productivity above median")
        if pd.notna(after["fwd4_pay_yoy"]) and after["fwd4_pay_yoy"] > w["pay_yoy"].mean() + 0.5:
            mech.append("hiring caught up (+0.5pp)")
        if after["recession_within_8q"] or (
            pd.notna(after["fwd4_unrate_chg"]) and after["fwd4_unrate_chg"] >= 0.5
        ):
            mech.append("cyclical weakening followed")
        rows.append(
            {
                "start": T.fmt_period(start),
                "end": T.fmt_period(end),
                "quarters": n,
                "gdp_yoy": w["gdp_yoy"].mean(),
                "payroll_yoy": w["pay_yoy"].mean(),
                "productivity_yoy": w["prod_yoy"].mean(),
                "hours_yoy": w["nfb_hours_yoy"].mean(),
                "capex_contrib_pp": w["capex_contrib"].mean(),
                "next4q_gdp_yoy": after["fwd4_gdp_yoy"],
                "next4q_payroll_yoy": after["fwd4_pay_yoy"],
                "next4q_unrate_chg": after["fwd4_unrate_chg"],
                "recession_within_8q": after["recession_within_8q"],
                "pattern": "; ".join(mech) or "none of the defined patterns",
            }
        )
    ep = pd.DataFrame(rows)
    inq, outq = d[mask], d[~mask]
    comp = pd.DataFrame(
        [
            {
                "group": "divergence quarters",
                "n": len(inq),
                "productivity_yoy": inq["prod_yoy"].mean(),
                "hours_yoy": inq["nfb_hours_yoy"].mean(),
                "capex_contrib_pp": inq["capex_contrib"].mean(),
                "next4q_gdp_yoy": inq["fwd4_gdp_yoy"].mean(),
                "next4q_payroll_yoy": inq["fwd4_pay_yoy"].mean(),
                "next4q_unrate_chg": inq["fwd4_unrate_chg"].mean(),
                "recession_within_8q_share": inq["recession_within_8q"].mean(),
            },
            {
                "group": "all other quarters",
                "n": len(outq),
                "productivity_yoy": outq["prod_yoy"].mean(),
                "hours_yoy": outq["nfb_hours_yoy"].mean(),
                "capex_contrib_pp": outq["capex_contrib"].mean(),
                "next4q_gdp_yoy": outq["fwd4_gdp_yoy"].mean(),
                "next4q_payroll_yoy": outq["fwd4_pay_yoy"].mean(),
                "next4q_unrate_chg": outq["fwd4_unrate_chg"].mean(),
                "recession_within_8q_share": outq["recession_within_8q"].mean(),
            },
        ]
    )
    sens = []
    for gp in (0.66, 0.75, 0.90):
        for fl in ("median", "none"):
            for ex in (True, False):
                m, dd = run(gp, fl, ex)
                sub = dd[m]
                sens.append(
                    f"gap ≥ p{int(gp * 100)}, GDP floor {fl}, pandemic {'excluded' if ex else 'included'}: "
                    f"{int(m.sum())} quarters in {len(T.episodes(m))} episodes; next-4q payroll y/y "
                    f"{_f(sub['fwd4_pay_yoy'].mean())}% vs {_f(dd.loc[~m, 'fwd4_pay_yoy'].mean())}% otherwise; "
                    f"recession within 8q {_f(sub['recession_within_8q'].mean() * 100, 0)}% vs "
                    f"{_f(dd.loc[~m, 'recession_within_8q'].mean() * 100, 0)}%"
                )
    cur = df.iloc[-1]
    cur_pct = _pct_rank(_excl_pandemic(df)["gap"], cur["gap"])
    has_prod = df["prod_yoy"].notna().any()
    findings = [
        Finding(
            f"Defined divergence (output−payroll growth gap ≥ 75th percentile, GDP y/y ≥ median, outside NBER "
            f"recessions, pandemic excluded): {int(mask.sum())} quarters in {len(eps)} episodes since "
            f"{T.fmt_period(d.index[0])}.",
            ["table:episodes"],
        ),
        Finding(
            f"After divergence quarters, payroll growth 4 quarters later averaged {_f(comp.at[0, 'next4q_payroll_yoy'])}% "
            f"vs {_f(comp.at[1, 'next4q_payroll_yoy'])}% after other quarters; GDP growth "
            f"{_f(comp.at[0, 'next4q_gdp_yoy'])}% vs {_f(comp.at[1, 'next4q_gdp_yoy'])}%; a recession began within "
            f"8 quarters in {_f(comp.at[0, 'recession_within_8q_share'] * 100, 0)}% vs "
            f"{_f(comp.at[1, 'recession_within_8q_share'] * 100, 0)}% of cases.",
            ["table:comparison"],
            "statistical",
        ),
    ]
    if has_prod:
        findings.append(
            Finding(
                f"Nonfarm business productivity growth averaged {_f(comp.at[0, 'productivity_yoy'])}% y/y in divergence "
                f"quarters vs {_f(comp.at[1, 'productivity_yoy'])}% otherwise; hours {_f(comp.at[0, 'hours_yoy'])}% vs "
                f"{_f(comp.at[1, 'hours_yoy'])}%.",
                ["table:comparison"],
            )
        )
    findings.append(
        Finding(
            f"Current reading ({T.fmt_period(df.index[-1])}): GDP {_f(cur['gdp_yoy'])}% y/y, payrolls {_f(cur['pay_yoy'])}% "
            f"y/y, gap {_f(cur['gap'])}pp = percentile {_f(cur_pct, 0)} of the pandemic-excluded history; the current "
            f"quarter {'meets' if bool(mask.iloc[-1]) else 'does not meet'} the episode definition."
        )
    )
    pattern_counts = ep["pattern"].value_counts().to_dict() if not ep.empty else {}
    findings.append(
        Finding(f"Episode patterns (non-exclusive, rule-based): {pattern_counts}.", ["table:episodes"])
    )
    lim = [
        "Latest-vintage data: GDP and payrolls are revised (payroll benchmarks can move levels by hundreds of "
        "thousands); episodes identified here may not have been visible in real time.",
        "Payroll history in the store starts 1970; productivity/hours are nonfarm business only and cover a "
        "different scope than GDP.",
        "Episodes overlap with recoveries (output rebounds before hiring), which mechanically widens the gap.",
        "Small number of independent episodes; averages are descriptive and not statistically robust.",
        "Mechanism labels are rule-based and non-exclusive; they do not identify causes (e.g. AI or automation "
        "is not testable here).",
    ]
    if not has_prod:
        lim.insert(
            0, "Productivity and hours series are not loaded yet; the productivity comparison is omitted."
        )
    return StudyResult(
        st,
        summary=(
            "Periods of strong output with weak payroll growth are identified from history and compared with "
            "all other quarters on productivity, hours, investment and what followed. " + findings[1].text
        ),
        findings=findings,
        tables={"episodes": ep, "comparison": comp},
        table_notes={
            "episodes": "Averages over each episode; 'next4q' values are measured 4 quarters after the "
            "episode's last quarter."
        },
        sample={
            "quarters analysed": len(d),
            "first quarter": T.fmt_period(d.index[0]),
            "last quarter": T.fmt_period(d.index[-1]),
            "divergence quarters": int(mask.sum()),
            "episodes": len(eps),
        },
        sensitivity=sens,
        limitations=lim,
        next_steps=[
            "Repeat with first-published GDP from the BEA archive (real-time episodes).",
            "Add CES industry detail to see which sectors drive the gap.",
        ],
        inputs_sha256=inputs_fingerprint(store, keys, METHOD),
    )


# ---------------------------------------------------------------- Study B
def study_household_spending(store: Store) -> StudyResult:
    keys = (
        "PCE_REAL_Q",
        "DPI_REAL_Q",
        "SAVING_RATE_Q",
        "CONSUMER_CREDIT",
        "DELINQ_CONSUMER",
        "PAYROLLS",
        "GDP",
    )
    st = Study(
        "household-spending-sustainability",
        "Study B: Household spending sustainability",
        "When real consumption grew faster than real disposable income while the saving rate was low, did "
        "consumption growth subsequently slow, and what happened to credit, employment and GDP?",
        ("1947-Q1", "latest"),
        "latest",
        METHOD,
        keys,
    )
    c = T.frame(store, "PCE_REAL_Q")["yoy_pct"]
    y = T.frame(store, "DPI_REAL_Q")["yoy_pct"]
    sr = T.frame(store, "SAVING_RATE_Q")["value"]
    df = pd.concat({"pce_yoy": c, "dpi_yoy": y, "saving": sr}, axis=1).dropna()
    df["gap"] = df["pce_yoy"] - df["dpi_yoy"]
    df["saving_pct_rank_10y"] = (
        df["saving"].rolling(40, min_periods=20).apply(lambda w: (w <= w[-1]).mean() * 100, raw=True)
    )
    cc = T.frame(store, "CONSUMER_CREDIT")
    if not cc.empty:
        ccq = T.to_quarterly(cc["value"], "last")
        df["credit_yoy"] = T.yoy(ccq, 4)
    pay = T.yoy(T.to_quarterly(T.frame(store, "PAYROLLS")["value"]), 4)
    df["pay_yoy"] = pay
    df["gdp_yoy"] = T.frame(store, "GDP")["yoy_pct"]
    dq = T.frame(store, "DELINQ_CONSUMER")
    df["delinq"] = dq["value"] if not dq.empty else np.nan
    for col in ("pce_yoy", "gdp_yoy", "pay_yoy", "saving"):
        df[f"fwd4_{col}"] = df[col].shift(-4)
    df["fwd4_pce_chg"] = df["fwd4_pce_yoy"] - df["pce_yoy"]
    rec = T.recession_quarters()
    df["recession_within_8q"] = [
        bool(any((rec > t) & (rec <= t + pd.DateOffset(months=24)))) for t in df.index
    ]

    def run(gap_min: float, saving_rank_max: float, excl: bool):
        d = _excl_pandemic(df) if excl else df
        m = (d["gap"] > gap_min) & (d["saving_pct_rank_10y"] <= saving_rank_max)
        return m, d

    mask, d = run(0.5, 25, True)
    eps = T.episodes(mask)
    rows = []
    for start, end, n in eps:
        w, after = d.loc[start:end], d.loc[end]
        rows.append(
            {
                "start": T.fmt_period(start),
                "end": T.fmt_period(end),
                "quarters": n,
                "pce_yoy": w["pce_yoy"].mean(),
                "dpi_yoy": w["dpi_yoy"].mean(),
                "saving_rate": w["saving"].mean(),
                "credit_yoy": w["credit_yoy"].mean() if "credit_yoy" in w else np.nan,
                "next4q_pce_yoy": after["fwd4_pce_yoy"],
                "next4q_gdp_yoy": after["fwd4_gdp_yoy"],
                "next4q_payroll_yoy": after["fwd4_pay_yoy"],
                "next4q_saving": after["fwd4_saving"],
                "recession_within_8q": after["recession_within_8q"],
            }
        )
    ep = pd.DataFrame(rows)
    ev = T.event_study(d["pce_yoy"], [d.index[i] for i in range(len(d)) if mask.iloc[i]], [2, 4, 8])
    inq, outq = d[mask], d[~mask]
    # Matched control for mean reversion: non-episode quarters with consumption growth at least as strong as the
    # median episode quarter (strong spending without the low-saving / income-gap condition).
    ctrl = outq[outq["pce_yoy"] >= inq["pce_yoy"].median()]
    comp = pd.DataFrame(
        [
            {
                "group": g,
                "n": len(x),
                "pce_yoy": x["pce_yoy"].mean(),
                "next4q_pce_yoy": x["fwd4_pce_yoy"].mean(),
                "next4q_pce_yoy_change": x["fwd4_pce_chg"].mean(),
                "next4q_gdp_yoy": x["fwd4_gdp_yoy"].mean(),
                "next4q_payroll_yoy": x["fwd4_pay_yoy"].mean(),
                "credit_yoy": x["credit_yoy"].mean() if "credit_yoy" in x else np.nan,
                "recession_within_8q_share": x["recession_within_8q"].mean(),
            }
            for g, x in (
                ("spending>income & low saving", inq),
                ("all other quarters", outq),
                ("control: other quarters with equally strong spending", ctrl),
            )
        ]
    )
    sens = []
    for gm in (0.0, 0.5, 1.0):
        for rk in (20, 25, 33):
            for ex in (True, False):
                m, dd = run(gm, rk, ex)
                sens.append(
                    f"gap > {gm}pp, saving ≤ p{rk} of trailing 10y, pandemic {'excl.' if ex else 'incl.'}: "
                    f"{int(m.sum())} quarters; change in PCE y/y over next 4q {_f(dd.loc[m, 'fwd4_pce_chg'].mean())}pp "
                    f"vs {_f(dd.loc[~m, 'fwd4_pce_chg'].mean())}pp otherwise"
                )
    cur = df.iloc[-1]
    findings = [
        Finding(
            f"Defined episodes (real PCE y/y exceeds real DPI y/y by >0.5pp while the saving rate is at or below "
            f"the 25th percentile of its trailing 10 years; pandemic excluded): {int(mask.sum())} quarters in "
            f"{len(eps)} episodes.",
            ["table:episodes"],
        ),
        Finding(
            f"Real PCE growth slowed after episode quarters: from {_f(comp.at[0, 'pce_yoy'])}% to "
            f"{_f(comp.at[0, 'next4q_pce_yoy'])}% four quarters later (change {_f(comp.at[0, 'next4q_pce_yoy_change'])}pp), "
            f"vs {_f(comp.at[1, 'next4q_pce_yoy_change'])}pp after all other quarters. The slowdown is not distinctive: "
            f"other quarters with at least as strong spending (n = {int(comp.at[2, 'n'])}, average "
            f"{_f(comp.at[2, 'pce_yoy'])}%) slowed by {_f(comp.at[2, 'next4q_pce_yoy_change'])}pp, consistent with "
            f"mean reversion rather than a saving-specific effect. "
            f"A recession began within 8 quarters in {_f(comp.at[0, 'recession_within_8q_share'] * 100, 0)}% vs "
            f"{_f(comp.at[1, 'recession_within_8q_share'] * 100, 0)}%.",
            ["table:comparison", "table:event_study"],
            "statistical",
        ),
        Finding(
            f"Current ({T.fmt_period(df.index[-1])}): real PCE {_f(cur['pce_yoy'])}% vs real DPI {_f(cur['dpi_yoy'])}% "
            f"y/y, saving rate {_f(cur['saving'])}% (percentile {_f(cur['saving_pct_rank_10y'], 0)} of its trailing "
            f"10 years); the episode definition is {'met' if bool(df.index[-1] in d.index and mask.iloc[-1]) else 'not met'}."
        ),
        Finding(
            "Aggregate consumer credit growth measures the net change in balances (new borrowing minus repayments "
            "and charge-offs). Weak real aggregate credit growth does not rule out borrowing as a contributor for "
            "some households; gross flows and distribution are not observed here.",
            kind="limitation",
        ),
    ]
    return StudyResult(
        st,
        summary=findings[1].text,
        findings=findings,
        tables={"episodes": ep, "comparison": comp, "event_study": ev},
        table_notes={
            "event_study": "Change in real PCE y/y growth h quarters after each episode quarter, vs all quarters."
        },
        sample={
            "quarters analysed": len(d),
            "first quarter": T.fmt_period(d.index[0]),
            "episodes": len(eps),
            "consumer credit history from": str(cc.index.min().date()) if not cc.empty else "n/a",
        },
        sensitivity=sens,
        limitations=[
            "Latest-vintage data; the saving rate is revised heavily (annual updates can move it by more than "
            "1pp), so real-time readings could differ materially.",
            "Household debt service ratios and gross borrowing/repayment flows are not ingested (debt service "
            "is published by the Board only through the retiring Data Download Program).",
            "No wealth (Z.1) or distributional data: the mechanism behind low saving cannot be identified.",
            "Episodes overlap; outcomes are not independent observations.",
        ],
        next_steps=[
            "Add Z.1 household net worth and the Board's household debt service ratio after the DDP migration.",
            "Repeat with first-published saving rates from the BEA archive.",
        ],
        inputs_sha256=inputs_fingerprint(store, keys, METHOD),
    )


# ---------------------------------------------------------------- Study C
def study_inflation_persistence(store: Store) -> StudyResult:
    keys = (
        "PCE_PRICE",
        "PCE_CORE",
        "PCE_GOODS_PRICE",
        "PCE_SERVICES_PRICE",
        "PCE_HOUSING_PRICE",
        "AHE",
        "ULC",
        "PRODUCTIVITY",
        "CPI_SHELTER",
    )
    st = Study(
        "inflation-persistence",
        "Study C: Inflation persistence",
        "When short-term (3-month annualized) core inflation accelerated above its year-over-year rate, did the "
        "acceleration persist or reverse, and how did goods, services, housing, wages and unit labor costs "
        "behave?",
        ("1960-01", "latest"),
        "latest",
        METHOD,
        keys,
    )
    core = T.frame(store, "PCE_CORE")
    head = T.frame(store, "PCE_PRICE")
    df = pd.DataFrame(
        {
            "core_3m": core["ann3m_pct"],
            "core_yoy": core["yoy_pct"],
            "head_3m": head["ann3m_pct"],
            "head_yoy": head["yoy_pct"],
        }
    )
    for k, col in [
        ("PCE_GOODS_PRICE", "goods_yoy"),
        ("PCE_SERVICES_PRICE", "services_yoy"),
        ("PCE_HOUSING_PRICE", "housing_yoy"),
        ("AHE", "wages_yoy"),
    ]:
        f = T.frame(store, k)
        df[col] = f["yoy_pct"] if not f.empty else np.nan
    df = df.dropna(subset=["core_3m", "core_yoy"])
    df["accel"] = df["core_3m"] - df["core_yoy"]
    df["fwd6_core_yoy_chg"] = df["core_yoy"].shift(-6) - df["core_yoy"]
    df["fwd12_core_yoy_chg"] = df["core_yoy"].shift(-12) - df["core_yoy"]
    df["fwd6_core_3m"] = df["core_3m"].shift(-6)

    def run(band: float, excl: bool):
        d = _excl_pandemic(df) if excl else df
        start = (d["accel"] > band) & (d["accel"].shift(1) <= band)  # first month crossing above the band
        return start, d

    start, d = run(0.5, True)
    ev_dates = list(d.index[start])
    outcome = pd.DataFrame({"date": [x.strftime("%Y-%m") for x in ev_dates]})
    if ev_dates:
        sub = d.loc[ev_dates]
        outcome["core_3m"] = sub["core_3m"].to_numpy()
        outcome["core_yoy"] = sub["core_yoy"].to_numpy()
        outcome["core_yoy_chg_next6m"] = sub["fwd6_core_yoy_chg"].to_numpy()
        outcome["core_yoy_chg_next12m"] = sub["fwd12_core_yoy_chg"].to_numpy()
        outcome["core_3m_after_6m"] = sub["fwd6_core_3m"].to_numpy()
        outcome["persisted_6m"] = (sub["fwd6_core_3m"] > sub["core_yoy"]).to_numpy()
    persist_share = outcome["persisted_6m"].mean() if ev_dates else np.nan
    base = (d["fwd6_core_3m"] > d["core_yoy"]).mean()
    # Regression: change in core y/y over next 12 months on current acceleration (descriptive association)
    ols = T.ols_hac(d["fwd12_core_yoy_chg"], d[["accel"]], lags=12)
    comp_rows = []
    for col in ("goods_yoy", "services_yoy", "housing_yoy", "wages_yoy"):
        s = d[col].dropna()
        if s.empty:
            continue
        comp_rows.append(
            {
                "component": col,
                "corr_with_core_yoy": s.corr(d.loc[s.index, "core_yoy"]),
                "std": s.std(),
                "autocorr_12m": s.autocorr(12),
                "history_from": s.index.min().strftime("%Y-%m"),
            }
        )
    comp = pd.DataFrame(comp_rows)
    ulc = T.frame(store, "ULC")
    ulc_note = None
    if not ulc.empty:
        uq = ulc["yoy_pct"].dropna()
        cq = T.to_quarterly(d["core_yoy"])
        pair = pd.concat({"ulc": uq, "core": cq}, axis=1).dropna()
        ulc_note = (
            f"Unit labor cost growth and core PCE inflation (quarterly, y/y): correlation {pair['ulc'].corr(pair['core']):.2f} "
            f"over {len(pair)} quarters; ULC leads core by 4 quarters: "
            f"{pair['ulc'].corr(pair['core'].shift(-4)):.2f}."
        )
    sens = []
    for b in (0.25, 0.5, 1.0):
        for ex in (True, False):
            s2, d2 = run(b, ex)
            dd = d2.loc[s2]
            sens.append(
                f"band {b}pp, pandemic {'excl.' if ex else 'incl.'}: {int(s2.sum())} accelerations; still above "
                f"y/y 6 months later in {_f((dd['fwd6_core_3m'] > dd['core_yoy']).mean() * 100, 0)}% "
                f"(base rate {_f((d2['fwd6_core_3m'] > d2['core_yoy']).mean() * 100, 0)}%); median change in "
                f"core y/y over 12m {_f(dd['fwd12_core_yoy_chg'].median(), 2)}pp"
            )
    cur = df.iloc[-1]
    findings = [
        Finding(
            f"Accelerations (core PCE 3m annualized first rising more than 0.5pp above its y/y rate; pandemic "
            f"excluded): {len(ev_dates)} events since {d.index[0]:%Y-%m}. Six months later the 3m rate was still above "
            f"the starting y/y rate in {_f(persist_share * 100, 0)}% of events, vs a base rate of {_f(base * 100, 0)}% "
            f"across all months.",
            ["table:accelerations"],
            "statistical",
        ),
        Finding(
            f"OLS (HAC, 12 lags): next-12-month change in core y/y = {ols.params['const']:.2f} + "
            f"{ols.params['accel']:.2f} × acceleration (t = {ols.t['accel']:.1f}, n = {ols.n}, R² = {ols.r2:.2f}). "
            "A descriptive association on overlapping data, not a forecasting model.",
            ["table:regression"],
            "statistical",
        ),
        Finding(
            f"Current ({df.index[-1]:%Y-%m}): core 3m {_f(cur['core_3m'])}% vs y/y {_f(cur['core_yoy'])}% "
            f"(gap {_f(cur['accel'], 2)}pp); headline 3m {_f(cur['head_3m'])}% vs y/y {_f(cur['head_yoy'])}%."
        ),
    ]
    if not comp.empty:
        hi = comp.sort_values("autocorr_12m", ascending=False).iloc[0]
        findings.append(
            Finding(
                f"Persistence by component (12-month autocorrelation of y/y inflation): highest for "
                f"{hi['component']} ({hi['autocorr_12m']:.2f}).",
                ["table:components"],
            )
        )
    if ulc_note:
        findings.append(Finding(ulc_note))
    lim = [
        "Latest-vintage PCE prices (revised, notably at annual updates); real-time accelerations may differ.",
        "Monthly 3m annualized rates are noisy; overlapping 12-month outcomes inflate apparent significance (HAC "
        "errors partly address this).",
        "Component analysis uses PCE goods/services/housing price indexes; CPI shelter and the split of supply vs "
        "demand drivers are not available here.",
        "Regimes differ (1970s vs post-1990s anchored expectations); pooled statistics mix them.",
    ]
    if ulc.empty:
        lim.append("Unit labor costs and productivity are not loaded yet; their comparison is omitted.")
    return StudyResult(
        st,
        summary=findings[0].text,
        findings=findings,
        tables={
            "accelerations": outcome,
            "regression": ols.table().reset_index(names="term"),
            "components": comp,
        },
        sample={
            "months analysed": len(d),
            "first month": f"{d.index[0]:%Y-%m}",
            "acceleration events": len(ev_dates),
            "regression n": ols.n,
        },
        sensitivity=sens,
        limitations=lim,
        next_steps=[
            "Split the sample at 1995 (anchored expectations) and compare.",
            "Add CPI components once loaded and trimmed-mean measures after a terms review.",
        ],
        inputs_sha256=inputs_fingerprint(store, keys, METHOD),
    )


# ---------------------------------------------------------------- Study D
def study_real_yields(store: Store) -> StudyResult:
    keys = (
        "UST10Y",
        "TIPS10Y",
        "GDP",
        "PCE_CORE",
        "PAYROLLS",
        "HOUSING_STARTS",
        "MORTGAGE30",
        "FFR_UPPER",
        "FFR_LOWER",
    )
    st = Study(
        "real-yield-driven-rises",
        "Study D: Real yields and subsequent economic conditions",
        "When 10-year nominal Treasury yields rose mainly because 10-year TIPS real yields rose (rather than "
        "inflation compensation), what happened over the following year to growth, inflation, employment, "
        "housing, mortgage rates and policy?",
        ("2003-01", "latest"),
        "latest",
        METHOD,
        keys,
    )
    n = T.frame(store, "UST10Y")["value"].dropna()
    r = T.frame(store, "TIPS10Y")["value"].dropna()
    m = pd.DataFrame({"nominal": n.resample("MS").mean(), "real": r.resample("MS").mean()}).dropna()
    m["comp"] = m["nominal"] - m["real"]
    for c in ("nominal", "real", "comp"):
        m[f"d6_{c}"] = (m[c] - m[c].shift(6)) * 100
    pay = T.frame(store, "PAYROLLS")["value"]
    m["pay_yoy"] = T.yoy(pay, 12)
    m["core_yoy"] = T.frame(store, "PCE_CORE")["yoy_pct"]
    hs = T.frame(store, "HOUSING_STARTS")
    m["starts_3m"] = hs["avg3m"] if not hs.empty else np.nan
    m["mortgage"] = T.frame(store, "MORTGAGE30")["value"].resample("MS").mean()
    pol = (
        ((T.frame(store, "FFR_UPPER")["value"] + T.frame(store, "FFR_LOWER")["value"]) / 2)
        .resample("MS")
        .last()
    )
    m["policy_mid"] = pol
    gdp = T.frame(store, "GDP")["yoy_pct"]
    m["gdp_yoy"] = gdp.reindex(m.index, method="ffill")
    m["real_policy_proxy"] = m["policy_mid"] - m["core_yoy"].ffill(
        limit=3
    )  # latest core PCE may lag 1-2 months
    h = 12
    out_cols = {"gdp_yoy": "pp", "core_yoy": "pp", "pay_yoy": "pp", "mortgage": "pp", "policy_mid": "pp"}
    for c in out_cols:
        m[f"f{h}_{c}"] = m[c].shift(-h) - m[c]
    m["f12_starts_pct"] = (m["starts_3m"].shift(-h) / m["starts_3m"] - 1) * 100

    def classify(min_rise_bp: float, share: float):
        rise = m["d6_nominal"] >= min_rise_bp
        real_led = rise & (m["d6_real"] >= share * m["d6_nominal"]) & (m["d6_real"] > m["d6_comp"])
        comp_led = rise & (m["d6_comp"] > m["d6_real"])
        return rise, real_led, comp_led

    rise, real_led, comp_led = classify(50, 0.6)
    # one observation per episode start to limit overlap
    starts_real = [t for t in m.index[real_led & ~real_led.shift(1, fill_value=False)]]
    starts_comp = [t for t in m.index[comp_led & ~comp_led.shift(1, fill_value=False)]]
    rows = []
    for name, idx in (
        ("real-led rises (episode starts)", starts_real),
        ("compensation-led rises (episode starts)", starts_comp),
        ("all months", list(m.index)),
    ):
        sub = m.loc[idx]
        rows.append(
            {
                "group": name,
                "n": len(sub),
                **{f"next12m_{c}_chg": sub[f"f{h}_{c}"].mean() for c in out_cols},
                "next12m_housing_starts_pct": sub["f12_starts_pct"].mean(),
                "real_policy_proxy_at_start": sub["real_policy_proxy"].mean(),
            }
        )
    comp_tbl = pd.DataFrame(rows)
    ep_tbl = pd.DataFrame(
        [
            {
                "start": t.strftime("%Y-%m"),
                "d6_nominal_bp": m.at[t, "d6_nominal"],
                "d6_real_bp": m.at[t, "d6_real"],
                "d6_comp_bp": m.at[t, "d6_comp"],
                "real_policy_proxy": m.at[t, "real_policy_proxy"],
                "next12m_core_chg": m.at[t, "f12_core_yoy"],
                "next12m_payroll_chg": m.at[t, "f12_pay_yoy"],
                "next12m_mortgage_chg": m.at[t, "f12_mortgage"],
                "next12m_policy_chg": m.at[t, "f12_policy_mid"],
                "next12m_starts_pct": m.at[t, "f12_starts_pct"],
            }
            for t in starts_real
        ]
    )
    sens = []
    for bp in (25, 50, 75):
        for sh in (0.5, 0.6, 0.75):
            _, rl, cl = classify(bp, sh)
            s_r = [t for t in m.index[rl & ~rl.shift(1, fill_value=False)]]
            sub = m.loc[s_r]
            sens.append(
                f"rise ≥ {bp}bp over 6m, real share ≥ {int(sh * 100)}%: {len(s_r)} real-led episode starts; next-12m "
                f"change in payroll growth {_f(sub['f12_pay_yoy'].mean(), 2)}pp, core PCE {_f(sub['f12_core_yoy'].mean(), 2)}pp, "
                f"housing starts {_f(sub['f12_starts_pct'].mean())}%"
            )
    cur = m.iloc[-1]
    findings = [
        Finding(
            f"Since {m.index[0]:%Y-%m} ({len(m)} months), 6-month rises of ≥50bp in the 10y yield with ≥60% from the "
            f"real yield occurred at {len(starts_real)} episode starts; compensation-led rises at {len(starts_comp)}.",
            ["table:episodes", "table:comparison"],
        ),
        Finding(
            f"Over the following 12 months after real-led starts, on average: payroll growth changed "
            f"{_f(comp_tbl.at[0, 'next12m_pay_yoy_chg'], 2)}pp, core PCE inflation {_f(comp_tbl.at[0, 'next12m_core_yoy_chg'], 2)}pp, "
            f"housing starts {_f(comp_tbl.at[0, 'next12m_housing_starts_pct'])}%, mortgage rates "
            f"{_f(comp_tbl.at[0, 'next12m_mortgage_chg'], 2)}pp, policy midpoint {_f(comp_tbl.at[0, 'next12m_policy_mid_chg'], 2)}pp "
            f"(all-month averages: {_f(comp_tbl.at[2, 'next12m_pay_yoy_chg'], 2)}, {_f(comp_tbl.at[2, 'next12m_core_yoy_chg'], 2)}, "
            f"{_f(comp_tbl.at[2, 'next12m_housing_starts_pct'])}%, {_f(comp_tbl.at[2, 'next12m_mortgage_chg'], 2)}, "
            f"{_f(comp_tbl.at[2, 'next12m_policy_mid_chg'], 2)}).",
            ["table:comparison"],
            "statistical",
        ),
        Finding(
            f"Current: 10y {_f(cur['nominal'], 2)}%, real {_f(cur['real'], 2)}%, compensation {_f(cur['comp'], 2)}%; "
            f"6-month change nominal {_f(cur['d6_nominal'], 0)}bp = real {_f(cur['d6_real'], 0)}bp + compensation "
            f"{_f(cur['d6_comp'], 0)}bp. Backward-looking real policy proxy (midpoint − core PCE y/y): "
            f"{_f(cur['real_policy_proxy'], 2)}pp — a different concept from the market real yield."
        ),
    ]
    return StudyResult(
        st,
        summary=findings[1].text,
        findings=findings,
        tables={"comparison": comp_tbl, "episodes": ep_tbl},
        sample={
            "months": len(m),
            "first month": f"{m.index[0]:%Y-%m}",
            "real-led starts": len(starts_real),
            "compensation-led starts": len(starts_comp),
        },
        sensitivity=sens,
        limitations=[
            "TIPS history starts in 2003 (about two decades, few independent episodes); 2008 TIPS liquidity "
            "stress distorted real yields and compensation.",
            "Inflation compensation includes an inflation risk premium and a TIPS liquidity premium; it is not a "
            "pure expected-inflation measure, so 'real-led' partly reflects premium shifts.",
            "No term-premium estimate: real-yield rises can reflect term premia rather than expected real rates.",
            "Outcomes overlap with simultaneous policy cycles; associations are not causal.",
            "Latest-vintage macro data for outcomes.",
        ],
        next_steps=[
            "Add a term-premium decomposition after a terms review (e.g. NY Fed ACM).",
            "Condition on the policy cycle (hiking vs easing) once more episodes accumulate.",
        ],
        inputs_sha256=inputs_fingerprint(store, keys, METHOD),
    )


def _revisions(store):
    from macro_lab.research.revisions import study_revisions

    return study_revisions(store)


ALL = {
    "A": study_growth_employment,
    "B": study_household_spending,
    "C": study_inflation_persistence,
    "D": study_real_yields,
    "revisions": _revisions,
    "A-pit": lambda st: __import__("macro_lab.research.pit", fromlist=["x"]).study_growth_employment_pit(st),
    "C2": lambda st: __import__("macro_lab.research.inflation", fromlist=["x"]).study_inflation_v2(st),
    "uncertainty": lambda st: __import__("macro_lab.uncertainty", fromlist=["x"]).study_uncertainty(st),
    "signal-validation": lambda st: __import__(
        "macro_lab.research.signal_validation", fromlist=["x"]
    ).study_signal_validation(st),
    "B2": lambda st: __import__("macro_lab.research.household", fromlist=["x"]).study_household_v2(st),
}
