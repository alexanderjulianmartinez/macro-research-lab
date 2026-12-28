"""Study B v2: household spending sustainability with wealth, debt service, credit flows and distribution.

Methodology `household-study-v2` (descriptive, latest-vintage data). Question: does the relationship between
spending, income and saving change once wealth (net worth relative to income) and debt service are considered?

Design (choices fixed before looking at outcomes; all are reported with sensitivity):
- **Episodes** use Study B v1's definition unchanged for comparability: real PCE y/y exceeds real DPI y/y by more
  than 0.5pp while the personal saving rate is at or below the 25th percentile of its trailing 10 years
  (40 quarters, at least 20), pandemic quarters 2020-2021 excluded. Outcome: change in real PCE y/y growth over
  the next 4 quarters.
- **Conditioning** on terciles of each conditioner *relative to its own history*: the percentile of the current
  value within the trailing 40 quarters (at least 20), the same convention as the saving-rate rank. Conditioners:
  household net worth / disposable income (Z.1, Board ratio), its 4-quarter change, the previous-methodology
  debt service ratio (1980-2024) and the current credit-bureau DSR (2005+). The two DSR series are never spliced.
  Full-sample and expanding-window terciles are sensitivity checks (full-sample terciles use future data).
- **Mean reversion**: as in v1, episode quarters are compared with non-episode quarters whose consumption growth is
  at least as strong as the median episode quarter (here within the same tercile), and regressions control for
  current consumption growth.
- **Credit**: Board aggregates are balances. The change in a balance is net borrowing (new borrowing minus
  repayments and charge-offs); gross flows are not observed. Nominal balances are deflated by the PCE price index
  for real growth. Net flows are expressed as a share of disposable income.
- **Distribution**: the Board's Distributional Financial Accounts (1989:Q3+) for bottom 50% vs top 10% by wealth.

Nothing here is a forecast, signal or recommendation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult, inputs_fingerprint
from macro_lab.store import Store

METHOD = "household-study-v2"
STUDY_ID = "household-spending-sustainability-v2"
PANDEMIC = (pd.Timestamp("2020-01-01"), pd.Timestamp("2021-12-31"))
RANK_WINDOW, RANK_MIN = 40, 20  # trailing 10 years of quarters, at least 5 (same as v1's saving-rate rank)
GAP_MIN, SAVING_RANK_MAX = 0.5, 25.0  # v1 central episode definition
HAC_LAGS = 4  # outcome is a 4-quarter-ahead change, so overlapping observations
# Revision study (research/studies/2026-12-18-gdp-pce-revisions.md): first-print monthly saving rate revised
# by +1.36pp on average (mean absolute 1.72pp) to the latest archived vintage, 274 months from 2004.
SAVING_FIRST_PRINT_REVISION_PP = 1.36

V1_KEYS = (
    "PCE_REAL_Q",
    "DPI_REAL_Q",
    "SAVING_RATE_Q",
    "CONSUMER_CREDIT",
    "DELINQ_CONSUMER",
    "PAYROLLS",
    "GDP",
)
WEALTH_KEYS = (
    "HH_NET_WORTH_DPI",
    "HH_NET_WORTH",
    "HH_LIABILITIES",
    "HH_MORTGAGES",
    "HH_CONSUMER_CREDIT_Z1",
    "HH_REAL_ESTATE",
    "HH_EQUITIES",
    "HH_DPI_Z1",
)
DEBT_KEYS = ("HH_DSR_LEGACY", "HH_DSR", "CONSUMER_CREDIT_REVOLVING", "CONSUMER_CREDIT_REVOLVING_FLOW")
DFA_GROUPS = ("BOTTOM50", "NEXT40", "NEXT9", "NEXT0_9", "TOP0_1")
TOP10 = ("NEXT9", "NEXT0_9", "TOP0_1")
DFA_KEYS = tuple(f"DFA_{m}_{g}" for m in ("NW", "LIAB") for g in DFA_GROUPS)
KEYS = V1_KEYS + ("PCE_PRICE",) + WEALTH_KEYS + DEBT_KEYS + DFA_KEYS

CONDITIONERS = {
    "nw_dpi": "net worth / disposable income (Z.1)",
    "nw_dpi_chg4": "4-quarter change in net worth / disposable income",
    "dsr_legacy": "debt service ratio, previous methodology (1980-2024)",
    "dsr": "debt service ratio, current credit-bureau methodology (2005+)",
}
TERCILES = ("low", "mid", "high")


# ---------------------------------------------------------------- helpers
def _f(v, d=1, unit="") -> str:
    return "n/a" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{d}f}{unit}"


def _raw(store: Store, key: str) -> pd.Series:
    """Latest-vintage stored values by period start (works whether or not the key is registered yet)."""
    df = store.series(key)
    if df.empty:
        return pd.Series(dtype=float)
    return pd.Series(df["value"].to_numpy(float), index=pd.to_datetime(df["period"])).dropna()


def _frame_col(store: Store, key: str, col: str) -> pd.Series:
    f = T.frame(store, key)
    return f[col] if not f.empty and col in f else pd.Series(dtype=float)


def _q_sum(s: pd.Series) -> pd.Series:
    """Monthly flows -> quarterly sums (complete quarters only)."""
    if s.empty:
        return s
    q = s.resample("QS")
    return q.sum()[q.count() == 3]


def _excl_pandemic(d: pd.DataFrame) -> pd.DataFrame:
    return d[(d.index < PANDEMIC[0]) | (d.index > PANDEMIC[1])]


def trailing_rank(s: pd.Series, window: int = RANK_WINDOW, min_periods: int = RANK_MIN) -> pd.Series:
    """Percentile (0-100) of each value within its trailing window, the value itself included."""
    s = s.dropna()
    if s.empty:
        return s
    return s.rolling(window, min_periods=min_periods).apply(lambda w: (w <= w[-1]).mean() * 100, raw=True)


def expanding_rank(s: pd.Series, min_periods: int = RANK_MIN) -> pd.Series:
    s = s.dropna()
    if s.empty:
        return s
    return s.expanding(min_periods=min_periods).apply(lambda w: (w <= w[-1]).mean() * 100, raw=True)


def tercile(rank: pd.Series) -> pd.Series:
    """Percentile rank -> low (≤33.3) / mid / high (>66.7); NaN stays NaN."""
    return pd.cut(rank, [-np.inf, 100 / 3, 200 / 3, np.inf], labels=list(TERCILES)).astype(object)


def full_sample_tercile(s: pd.Series) -> pd.Series:
    s = s.dropna()
    if len(s) < 3:
        return pd.Series(dtype=object)
    return pd.qcut(s, 3, labels=list(TERCILES)).astype(object)


def episode_mask(d: pd.DataFrame, gap_min: float = GAP_MIN, rank_max: float = SAVING_RANK_MAX) -> pd.Series:
    """Study B v1 episode condition (applied to whatever sample `d` is)."""
    return (d["gap"] > gap_min) & (d["saving_pct_rank_10y"] <= rank_max)


# ---------------------------------------------------------------- data
def build_frame(store: Store) -> pd.DataFrame:
    """Quarterly frame: v1 columns (identical construction) plus wealth, debt service, credit and price columns."""
    c = _frame_col(store, "PCE_REAL_Q", "yoy_pct")
    y = _frame_col(store, "DPI_REAL_Q", "yoy_pct")
    sr = _frame_col(store, "SAVING_RATE_Q", "value")
    df = pd.concat({"pce_yoy": c, "dpi_yoy": y, "saving": sr}, axis=1).dropna()
    if df.empty:
        return df
    df["gap"] = df["pce_yoy"] - df["dpi_yoy"]
    df["saving_pct_rank_10y"] = (
        df["saving"].rolling(40, min_periods=20).apply(lambda w: (w <= w[-1]).mean() * 100, raw=True)
    )
    price = T.to_quarterly(_frame_col(store, "PCE_PRICE", "value"))
    cc = _frame_col(store, "CONSUMER_CREDIT", "value")
    ccq = T.to_quarterly(cc, "last") if not cc.empty else pd.Series(dtype=float)
    df["credit_yoy"] = T.yoy(ccq, 4) if not ccq.empty else np.nan
    df["credit_real_yoy"] = T.yoy(ccq / price, 4) if not ccq.empty and not price.empty else np.nan
    pay = _frame_col(store, "PAYROLLS", "value")
    df["pay_yoy"] = T.yoy(T.to_quarterly(pay), 4) if not pay.empty else np.nan
    df["gdp_yoy"] = _frame_col(store, "GDP", "yoy_pct")
    df["delinq"] = _frame_col(store, "DELINQ_CONSUMER", "value")
    for col in ("pce_yoy", "gdp_yoy", "pay_yoy", "saving"):
        df[f"fwd4_{col}"] = df[col].shift(-4)
    df["fwd4_pce_chg"] = df["fwd4_pce_yoy"] - df["pce_yoy"]
    df["fwd4_saving_chg"] = df["fwd4_saving"] - df["saving"]
    rec = T.recession_quarters()
    df["recession_within_8q"] = [
        bool(any((rec > t) & (rec <= t + pd.DateOffset(months=24)))) for t in df.index
    ]

    # Wealth (Z.1). Levels are NSA end-of-quarter, so only 4-quarter changes are used.
    nw_dpi = _raw(store, "HH_NET_WORTH_DPI")
    df["nw_dpi"] = nw_dpi
    df["nw_dpi_chg4"] = nw_dpi.diff(4) if not nw_dpi.empty else np.nan
    dpi = _raw(store, "HH_DPI_Z1")
    for key, col in (
        ("HH_NET_WORTH", "nw"),
        ("HH_REAL_ESTATE", "house"),
        ("HH_EQUITIES", "equity"),
        ("HH_LIABILITIES", "liab"),
    ):
        s = _raw(store, key)
        df[f"{col}_real_yoy"] = T.yoy(s / price, 4) if not s.empty and not price.empty else np.nan
    for key, col in (("HH_LIABILITIES", "liab"), ("HH_MORTGAGES", "mort"), ("HH_CONSUMER_CREDIT_Z1", "cc")):
        s = _raw(store, key)
        # 4-quarter net change in the balance as % of (annual-rate) disposable income = net borrowing share
        df[f"{col}_netflow_dpi"] = (s - s.shift(4)) / dpi * 100 if not s.empty and not dpi.empty else np.nan
    liab = _raw(store, "HH_LIABILITIES")
    df["liab_dpi"] = liab / dpi * 100 if not liab.empty and not dpi.empty else np.nan

    # Debt service (two methodologies, never spliced) and revolving credit (G.19, monthly).
    for key, col in (("HH_DSR_LEGACY", "dsr_legacy"), ("HH_DSR", "dsr")):
        s = _raw(store, key)
        df[col] = s
        df[f"{col}_chg4"] = s.diff(4) if not s.empty else np.nan
    rev = _raw(store, "CONSUMER_CREDIT_REVOLVING")
    revq = T.to_quarterly(rev, "last") if not rev.empty else pd.Series(dtype=float)
    df["revolving_yoy"] = T.yoy(revq, 4) if not revq.empty else np.nan
    df["revolving_real_yoy"] = T.yoy(revq / price, 4) if not revq.empty and not price.empty else np.nan
    rflow = _q_sum(_raw(store, "CONSUMER_CREDIT_REVOLVING_FLOW"))
    df["revolving_netflow_dpi"] = (
        rflow.rolling(4).sum() / dpi * 100 if not rflow.empty and not dpi.empty else np.nan
    )

    # Ranks and terciles relative to own history (trailing 40 quarters).
    for col in CONDITIONERS:
        r = trailing_rank(df[col]) if df[col].notna().any() else pd.Series(dtype=float)
        df[f"{col}_rank"] = r
        df[f"{col}_terc"] = tercile(r) if not r.empty else np.nan
    return df


def dfa_frame(store: Store, price: pd.Series) -> pd.DataFrame:
    nw = {g: _raw(store, f"DFA_NW_{g}") for g in DFA_GROUPS}
    li = {g: _raw(store, f"DFA_LIAB_{g}") for g in DFA_GROUPS}
    if any(s.empty for s in (*nw.values(), *li.values())):
        return pd.DataFrame()
    nw_df, li_df = pd.DataFrame(nw), pd.DataFrame(li)
    tot_nw, tot_li = nw_df.sum(axis=1), li_df.sum(axis=1)
    out = pd.DataFrame(index=nw_df.index)
    top_nw, top_li = nw_df[list(TOP10)].sum(axis=1), li_df[list(TOP10)].sum(axis=1)
    out["b50_nw_share"] = nw_df["BOTTOM50"] / tot_nw * 100
    out["top10_nw_share"] = top_nw / tot_nw * 100
    out["b50_liab_share"] = li_df["BOTTOM50"] / tot_li * 100
    out["top10_liab_share"] = top_li / tot_li * 100
    out["b50_debt_to_assets"] = li_df["BOTTOM50"] / (nw_df["BOTTOM50"] + li_df["BOTTOM50"]) * 100
    out["top10_debt_to_assets"] = top_li / (top_nw + top_li) * 100
    if not price.empty:
        out["b50_nw_real_yoy"] = T.yoy(nw_df["BOTTOM50"] / price, 4)
        out["top10_nw_real_yoy"] = T.yoy(top_nw / price, 4)
        out["b50_liab_real_yoy"] = T.yoy(li_df["BOTTOM50"] / price, 4)
        out["top10_liab_real_yoy"] = T.yoy(top_li / price, 4)
    return out


# ---------------------------------------------------------------- analysis pieces
def _group_stats(x: pd.DataFrame) -> dict:
    return {
        "n": len(x),
        "pce_yoy": x["pce_yoy"].mean(),
        "next4q_pce_yoy_change": x["fwd4_pce_chg"].mean(),
        "next4q_saving_change": x["fwd4_saving_chg"].mean(),
        "recession_within_8q_share": x["recession_within_8q"].mean() if len(x) else np.nan,
    }


def conditioning_table(d: pd.DataFrame, mask: pd.Series, terc: dict[str, pd.Series]) -> pd.DataFrame:
    """Episode vs matched control vs other quarters within each tercile of each conditioner."""
    rows = []
    for cond, t in terc.items():
        t = t.reindex(d.index)
        for lev in TERCILES:
            inq = d[mask & (t == lev)]
            outq = d[~mask & (t == lev)]
            ctrl = outq[outq["pce_yoy"] >= inq["pce_yoy"].median()] if len(inq) else outq.iloc[0:0]
            e, cst, o = _group_stats(inq), _group_stats(ctrl), _group_stats(outq)
            rows.append(
                {
                    "conditioner": cond,
                    "tercile": lev,
                    "n_episode_q": e["n"],
                    "episode_next4q_pce_chg": e["next4q_pce_yoy_change"],
                    "n_control_q": cst["n"],
                    "control_next4q_pce_chg": cst["next4q_pce_yoy_change"],
                    "episode_minus_control": e["next4q_pce_yoy_change"] - cst["next4q_pce_yoy_change"],
                    "n_other_q": o["n"],
                    "other_next4q_pce_chg": o["next4q_pce_yoy_change"],
                    "episode_next4q_saving_chg": e["next4q_saving_change"],
                    "episode_recession_8q_share": e["recession_within_8q_share"],
                }
            )
    return pd.DataFrame(rows)


def _ols_rows(name: str, y: pd.Series, X: pd.DataFrame) -> list[dict]:
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    if len(df) < len(X.columns) + 10:
        return [{"model": name, "term": "(insufficient data)", "n": len(df)}]
    r = T.ols_hac(df["y"], df[list(X.columns)], lags=HAC_LAGS)
    first = T.fmt_period(df.index[0])
    last = T.fmt_period(df.index[-1])
    return [
        {
            "model": name,
            "term": term,
            "coef": r.params[term],
            "se_hac": r.se_hac[term],
            "p_approx": r.p[term],
            "n": r.n,
            "r2": r.r2,
            "sample": f"{first}..{last}",
        }
        for term in r.params
    ]


def regressions(d: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
    """Next-4q change in real PCE growth on the episode dummy, controlling for current growth (mean reversion),
    then adding wealth and debt service. Each pair of models shares one sample so coefficients are comparable."""
    X = pd.DataFrame(
        {
            "episode": mask.astype(float),
            "pce_yoy": d["pce_yoy"],
            "nw_dpi_rank": d["nw_dpi_rank"] / 100,
            "nw_dpi_chg4": d["nw_dpi_chg4"],
            "episode_x_high_nw": mask.astype(float) * (d["nw_dpi_terc"] == "high"),
            "dsr_legacy_rank": d["dsr_legacy_rank"] / 100,
            "dsr_legacy_chg4": d["dsr_legacy_chg4"],
            "episode_x_high_dsr": mask.astype(float) * (d["dsr_legacy_terc"] == "high"),
        },
        index=d.index,
    )
    y = d["fwd4_pce_chg"]
    rows: list[dict] = []
    base = ["episode", "pce_yoy"]
    nw = base + ["nw_dpi_rank", "nw_dpi_chg4"]
    s1 = X[nw].join(y.rename("y")).dropna().index
    rows += _ols_rows("A (wealth sample): episode + current growth", y.loc[s1], X.loc[s1, base])
    rows += _ols_rows("B: A + net worth/income rank and 4q change", y.loc[s1], X.loc[s1, nw])
    rows += _ols_rows("Bx: B + episode×high-wealth tercile", y.loc[s1], X.loc[s1, nw + ["episode_x_high_nw"]])
    dsr = base + ["dsr_legacy_rank", "dsr_legacy_chg4", "nw_dpi_rank"]
    s2 = X[dsr].join(y.rename("y")).dropna().index
    rows += _ols_rows("A' (DSR sample): episode + current growth", y.loc[s2], X.loc[s2, base])
    rows += _ols_rows("C: A' + DSR rank and 4q change + wealth rank", y.loc[s2], X.loc[s2, dsr])
    rows += _ols_rows("Cx: C + episode×high-DSR tercile", y.loc[s2], X.loc[s2, dsr + ["episode_x_high_dsr"]])
    return pd.DataFrame(rows)


BAL_COLS = {
    "credit_yoy": "consumer credit y/y, nominal (G.19)",
    "credit_real_yoy": "consumer credit y/y, real (PCE-deflated)",
    "revolving_real_yoy": "revolving credit y/y, real",
    "revolving_netflow_dpi": "revolving net flow, 4q sum, % of DPI",
    "cc_netflow_dpi": "consumer credit net flow, 4q, % of DPI (Z.1)",
    "mort_netflow_dpi": "mortgage net flow, 4q, % of DPI (Z.1)",
    "liab_netflow_dpi": "total liabilities net flow, 4q, % of DPI (Z.1)",
    "liab_real_yoy": "total liabilities y/y, real",
    "nw_real_yoy": "net worth y/y, real",
    "house_real_yoy": "owner-occupied real estate y/y, real",
    "equity_real_yoy": "directly held equities y/y, real",
    "nw_dpi": "net worth / DPI (%)",
    "liab_dpi": "liabilities / DPI (%)",
    "dsr_legacy": "DSR, previous methodology (%)",
    "dsr": "DSR, current methodology (%)",
    "delinq": "bank consumer loan delinquency rate (%)",
}


def balances_table(d: pd.DataFrame, mask: pd.Series, ctrl: pd.Series) -> pd.DataFrame:
    rows = []
    for col, label in BAL_COLS.items():
        s = d[col]
        rows.append(
            {
                "measure": label,
                "episode_mean": s[mask].mean(),
                "n_episode": int(s[mask].notna().sum()),
                "control_mean": s[ctrl].mean(),
                "n_control": int(s[ctrl].notna().sum()),
                "other_mean": s[~mask].mean(),
                "n_other": int(s[~mask].notna().sum()),
                "history_from": T.fmt_period(s.dropna().index[0]) if s.notna().any() else "n/a",
            }
        )
    return pd.DataFrame(rows)


def distribution_table(dfa: pd.DataFrame) -> pd.DataFrame:
    if dfa.empty:
        return pd.DataFrame()
    idx = dfa.index
    picks = {"first": idx[0], "2007-Q4": pd.Timestamp("2007-10-01"), "2019-Q4": pd.Timestamp("2019-10-01")}
    picks |= {
        "latest-12q": idx[max(0, len(idx) - 13)],
        "latest-4q": idx[max(0, len(idx) - 5)],
        "latest": idx[-1],
    }
    rows = []
    for label, ts in picks.items():
        if ts not in idx:
            continue
        r = dfa.loc[ts]
        rows.append({"point": label, "quarter": T.fmt_period(ts)} | {k: r[k] for k in dfa.columns})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- study
def study_household_v2(store: Store) -> StudyResult:
    st = Study(
        STUDY_ID,
        "Study B v2: Household spending sustainability — wealth, debt service, credit flows and distribution",
        "Does the relationship between spending, income and saving change once wealth (net worth relative to "
        "income) and debt service are considered?",
        ("1947-Q1", "latest"),
        "latest",
        METHOD,
        KEYS,
    )
    fp = inputs_fingerprint(store, KEYS, METHOD)
    df = build_frame(store)
    base_lims = [
        "Latest-vintage data throughout. The saving rate is heavily revised: first prints were revised by "
        f"+{SAVING_FIRST_PRINT_REVISION_PP}pp on average (revision study, 2004+), so recent low readings may be "
        "revised up and real-time episode classifications differ from these.",
    ]
    if df.empty or len(df) < RANK_MIN + 8:
        return StudyResult(
            st,
            summary="Insufficient data: quarterly real PCE, real DPI and saving rate are required.",
            limitations=base_lims,
            inputs_sha256=fp,
        )
    d = _excl_pandemic(df)
    mask = episode_mask(d)
    eps = T.episodes(mask)
    inq, outq = d[mask], d[~mask]
    ctrl_mask = ~mask & (d["pce_yoy"] >= inq["pce_yoy"].median())

    terc = {c: d[f"{c}_terc"] for c in CONDITIONERS}
    cond = conditioning_table(d, mask, terc)
    reg = regressions(d, mask)
    bal = balances_table(d, mask, ctrl_mask)
    price = T.to_quarterly(_frame_col(store, "PCE_PRICE", "value"))
    dfa = dfa_frame(store, price)
    dist = distribution_table(dfa)

    # Episode table: v1 rows plus the conditioning state at the episode.
    ep_rows = []
    for start, end, n in eps:
        w, after = d.loc[start:end], d.loc[end]
        ep_rows.append(
            {
                "start": T.fmt_period(start),
                "end": T.fmt_period(end),
                "quarters": n,
                "pce_yoy": w["pce_yoy"].mean(),
                "dpi_yoy": w["dpi_yoy"].mean(),
                "saving_rate": w["saving"].mean(),
                "nw_dpi": w["nw_dpi"].mean(),
                "nw_dpi_terc": w["nw_dpi_terc"].iloc[-1],
                "dsr_legacy": w["dsr_legacy"].mean(),
                "dsr_legacy_terc": w["dsr_legacy_terc"].iloc[-1],
                "credit_real_yoy": w["credit_real_yoy"].mean(),
                "nw_real_yoy": w["nw_real_yoy"].mean(),
                "next4q_pce_chg": after["fwd4_pce_chg"],
            }
        )
    ep = pd.DataFrame(ep_rows)

    # Sensitivity grid.
    sens = []

    def _diff(dd, m, t, lev):
        i = dd[m & (t == lev)]
        o = dd[~m & (t == lev)]
        c = o[o["pce_yoy"] >= i["pce_yoy"].median()] if len(i) else o.iloc[0:0]
        return i["fwd4_pce_chg"].mean() - c["fwd4_pce_chg"].mean(), len(i), len(c)

    for gm in (0.0, 0.5, 1.0):
        for rk in (20, 25, 33):
            for ex in (True, False):
                dd = _excl_pandemic(df) if ex else df
                m = episode_mask(dd, gm, rk)
                parts = []
                for c in ("nw_dpi", "dsr_legacy"):
                    lo, nlo, _ = _diff(dd, m, dd[f"{c}_terc"], "low")
                    hi, nhi, _ = _diff(dd, m, dd[f"{c}_terc"], "high")
                    parts.append(
                        f"{c} low {_f(lo, unit='pp')} (n={nlo}) / high {_f(hi, unit='pp')} (n={nhi})"
                    )
                sens.append(
                    f"gap > {gm}pp, saving ≤ p{rk}, pandemic {'excl.' if ex else 'incl.'}: {int(m.sum())} episode "
                    f"quarters; episode minus matched control, next-4q change in PCE growth: "
                    + "; ".join(parts)
                )
    for method, fn in (
        ("full-sample terciles (uses future data)", full_sample_tercile),
        ("expanding-window", None),
    ):
        parts = []
        for c in ("nw_dpi", "dsr_legacy", "dsr"):
            s = d[c].dropna()
            t = fn(s) if fn else tercile(expanding_rank(s))
            t = t.reindex(d.index)
            vals = [_diff(d, mask, t, lev) for lev in TERCILES]
            parts.append(
                c
                + " "
                + ", ".join(
                    f"{lev} {_f(v[0], unit='pp')} (n={v[1]})" for lev, v in zip(TERCILES, vals, strict=True)
                )
            )
        sens.append(f"Tercile method {method}, central definition: " + "; ".join(parts))

    # Revision bias check on the most recent quarters.
    recent = df.index[-4:]
    adj = df["saving"].copy()
    adj.loc[recent] = adj.loc[recent] + SAVING_FIRST_PRINT_REVISION_PP
    adj_rank = adj.rolling(40, min_periods=20).apply(lambda w: (w <= w[-1]).mean() * 100, raw=True)
    adj_mask = (df["gap"] > GAP_MIN) & (adj_rank <= SAVING_RANK_MAX)
    cur_mask = episode_mask(df)
    sens.append(
        f"Saving-rate revision check: adding the mean first-print revision (+{SAVING_FIRST_PRINT_REVISION_PP}pp) to "
        f"the last 4 quarters ({T.fmt_period(recent[0])}..{T.fmt_period(recent[-1])}) moves the latest saving "
        f"percentile from {_f(df['saving_pct_rank_10y'].iloc[-1], 0)} to {_f(adj_rank.iloc[-1], 0)}; episode "
        f"quarters among them: {int(cur_mask.loc[recent].sum())} → {int(adj_mask.loc[recent].sum())}; latest quarter "
        f"{'still meets' if bool(adj_mask.iloc[-1]) else 'no longer meets'} the definition. (Upper bound: these "
        "quarters have already absorbed part of their revisions.)"
    )

    # ---- findings
    comp_e, comp_c, comp_o = _group_stats(inq), _group_stats(d[ctrl_mask]), _group_stats(outq)
    cur = df.iloc[-1]
    cur_q = T.fmt_period(df.index[-1])

    def _cond_line(c: str) -> str:
        sub = cond[cond["conditioner"] == c].set_index("tercile")
        if sub["n_episode_q"].sum() == 0:
            return f"{CONDITIONERS[c]}: not available"
        bits = [
            f"{lev} {_f(sub.at[lev, 'episode_minus_control'], unit='pp')} (episodes n={int(sub.at[lev, 'n_episode_q'])}, "
            f"controls n={int(sub.at[lev, 'n_control_q'])})"
            for lev in TERCILES
        ]
        return f"{CONDITIONERS[c]}: " + "; ".join(bits)

    def _share_line(c: str) -> str:
        sub = cond[cond["conditioner"] == c].set_index("tercile")
        ne, no = sub["n_episode_q"].sum(), sub["n_other_q"].sum()
        if ne == 0:
            return f"{c}: not available"
        bits = [
            f"{lev} {_f(sub.at[lev, 'n_episode_q'] / ne * 100, 0)}% vs {_f(sub.at[lev, 'n_other_q'] / no * 100, 0)}%"
            for lev in TERCILES
        ]
        return f"{c} (n={int(ne)} / {int(no)}): " + ", ".join(bits)

    def _coef(model_prefix: str, term: str) -> tuple[float, float, int]:
        r = reg[(reg["model"].str.startswith(model_prefix)) & (reg["term"] == term)]
        if r.empty or "coef" not in r:
            return np.nan, np.nan, 0
        return float(r["coef"].iloc[0]), float(r["p_approx"].iloc[0]), int(r["n"].iloc[0])

    a_ep, a_p, a_n = _coef("A (", "episode")
    b_ep, b_p, _ = _coef("B:", "episode")
    b_hi, b_hip, _ = _coef("Bx:", "episode_x_high_nw")
    b_rank, b_rankp, _ = _coef("B:", "nw_dpi_rank")
    a2_ep, a2_p, a2_n = _coef("A'", "episode")
    c_ep, c_p, _ = _coef("C:", "episode")
    c_hi, c_hip, _ = _coef("Cx:", "episode_x_high_dsr")
    c_rank, c_rankp, _ = _coef("C:", "dsr_legacy_rank")
    a_mr, _, _ = _coef("A (", "pce_yoy")

    findings = [
        Finding(
            f"Episodes (v1 definition unchanged: real PCE y/y exceeds real DPI y/y by >{GAP_MIN}pp with the saving "
            f"rate ≤ p{int(SAVING_RANK_MAX)} of its trailing 10 years; pandemic excluded): {int(mask.sum())} quarters "
            f"in {len(eps)} episodes since {T.fmt_period(d.index[0])}. Real PCE growth changed by "
            f"{_f(comp_e['next4q_pce_yoy_change'], unit='pp')} over the next 4 quarters, vs {_f(comp_c['next4q_pce_yoy_change'], unit='pp')} "
            f"for matched controls (non-episode quarters with spending growth ≥ the episode median, n={comp_c['n']}) "
            f"and {_f(comp_o['next4q_pce_yoy_change'], unit='pp')} for all other quarters — the v1 result.",
            ["table:episodes", "table:conditioning"],
            "statistical",
        ),
        Finding(
            "Where episodes occur (share of quarters in each tercile, episode quarters vs all other quarters with the "
            "conditioner available): " + " | ".join(_share_line(c) for c in CONDITIONERS) + ".",
            ["table:conditioning"],
        ),
        Finding(
            "Within terciles of each conditioner (relative to its own trailing 10 years), episode minus matched "
            "control, next-4q change in real PCE growth: "
            + " | ".join(_cond_line(c) for c in CONDITIONERS)
            + ".",
            ["table:conditioning"],
            "statistical",
        ),
        Finding(
            f"Regression check (HAC s.e., {HAC_LAGS} lags; outcome next-4q change in real PCE growth): controlling "
            f"for current growth (coefficient {_f(a_mr, 2)}, i.e. mean reversion), the episode coefficient is "
            f"{_f(a_ep, 2, unit='pp')} (p≈{_f(a_p, 2)}, n={a_n}); adding net worth/income rank and its 4q change it is "
            f"{_f(b_ep, 2, unit='pp')} (p≈{_f(b_p, 2)}); wealth rank {_f(b_rank, 2)} per 100 percentile points "
            f"(p≈{_f(b_rankp, 2)}); with an interaction, episode×high-wealth {_f(b_hi, 2)} (p≈{_f(b_hip, 2)}). On the debt service sample "
            f"(n={a2_n}) the episode coefficient is {_f(a2_ep, 2)} (p≈{_f(a2_p, 2)}) and {_f(c_ep, 2)} "
            f"(p≈{_f(c_p, 2)}) with DSR and wealth terms; DSR rank {_f(c_rank, 2)} (p≈{_f(c_rankp, 2)}); episode×high-DSR "
            f"{_f(c_hi, 2)} (p≈{_f(c_hip, 2)}).",
            ["table:regressions"],
            "statistical",
        ),
    ]
    bi = bal.set_index("measure")

    def _b(label_key: str, col: str) -> str:
        return _f(bi.at[BAL_COLS[label_key], col])

    findings.append(
        Finding(
            f"Balances vs flows during episodes (episode / matched control / other means): consumer credit y/y "
            f"nominal {_b('credit_yoy', 'episode_mean')}% / {_b('credit_yoy', 'control_mean')}% / "
            f"{_b('credit_yoy', 'other_mean')}%, real {_b('credit_real_yoy', 'episode_mean')}% / "
            f"{_b('credit_real_yoy', 'control_mean')}% / {_b('credit_real_yoy', 'other_mean')}%; net consumer-credit "
            f"flow {_b('cc_netflow_dpi', 'episode_mean')} / {_b('cc_netflow_dpi', 'control_mean')} / "
            f"{_b('cc_netflow_dpi', 'other_mean')}% of DPI and net mortgage flow "
            f"{_b('mort_netflow_dpi', 'episode_mean')} / {_b('mort_netflow_dpi', 'control_mean')} / "
            f"{_b('mort_netflow_dpi', 'other_mean')}% of DPI over 4 quarters; real net worth y/y "
            f"{_b('nw_real_yoy', 'episode_mean')}% / {_b('nw_real_yoy', 'control_mean')}% / "
            f"{_b('nw_real_yoy', 'other_mean')}%. Net flows are changes in balances (new borrowing minus repayments "
            "and charge-offs); gross borrowing and repayment are not observed in Board aggregates.",
            ["table:balances_flows_wealth"],
        )
    )
    if not dist.empty:
        first, last = dist.iloc[0], dist.iloc[-1]
        lag4 = dist[dist["point"] == "latest-4q"]
        lag4 = lag4.iloc[0] if not lag4.empty else last
        findings.append(
            Finding(
                f"Distribution (DFA, wealth groups): bottom 50% net worth share {_f(first['b50_nw_share'])}% in "
                f"{first['quarter']} vs {_f(last['b50_nw_share'])}% in {last['quarter']}; top 10% "
                f"{_f(first['top10_nw_share'])}% vs {_f(last['top10_nw_share'])}%. The bottom 50% hold "
                f"{_f(last['b50_liab_share'])}% of liabilities (top 10%: {_f(last['top10_liab_share'])}%); debt-to-"
                f"assets {_f(last['b50_debt_to_assets'])}% vs {_f(last['top10_debt_to_assets'])}% (a year earlier "
                f"{_f(lag4['b50_debt_to_assets'])}% vs {_f(lag4['top10_debt_to_assets'])}%). Real net worth y/y: "
                f"bottom 50% {_f(last.get('b50_nw_real_yoy'))}%, top 10% {_f(last.get('top10_nw_real_yoy'))}%; real "
                f"liabilities y/y {_f(last.get('b50_liab_real_yoy'))}% vs {_f(last.get('top10_liab_real_yoy'))}%.",
                ["table:distribution"],
            )
        )
    cur_bits = [
        f"real PCE {_f(cur['pce_yoy'])}% vs real DPI {_f(cur['dpi_yoy'])}% y/y, saving rate {_f(cur['saving'])}% "
        f"(p{_f(cur['saving_pct_rank_10y'], 0)}); v1 episode definition "
        f"{'met' if bool(cur_mask.iloc[-1]) else 'not met'}"
    ]
    last_valid = {c: df[c].last_valid_index() for c in ("nw_dpi", "dsr", "dsr_legacy", "credit_real_yoy")}
    if last_valid["nw_dpi"] is not None:
        t = last_valid["nw_dpi"]
        cur_bits.append(
            f"net worth/DPI {_f(df.at[t, 'nw_dpi'], 0)}% in {T.fmt_period(t)} (p{_f(df.at[t, 'nw_dpi_rank'], 0)} of "
            f"trailing 10y, {df.at[t, 'nw_dpi_terc']} tercile; 4q change {_f(df.at[t, 'nw_dpi_chg4'], 0, unit='pp')})"
        )
    if last_valid["dsr"] is not None:
        t = last_valid["dsr"]
        cur_bits.append(
            f"DSR {_f(df.at[t, 'dsr'], 2)}% in {T.fmt_period(t)} (p{_f(df.at[t, 'dsr_rank'], 0)} of trailing 10y, "
            f"{df.at[t, 'dsr_terc']} tercile)"
        )
    if last_valid["credit_real_yoy"] is not None:
        t = last_valid["credit_real_yoy"]
        cur_bits.append(
            f"consumer credit {_f(df.at[t, 'credit_yoy'])}% nominal / {_f(df.at[t, 'credit_real_yoy'])}% real y/y "
            f"({T.fmt_period(t)})"
        )
    rv = df["revolving_netflow_dpi"].last_valid_index()
    if rv is not None:
        cur_bits.append(
            f"revolving net flow {_f(df.at[rv, 'revolving_netflow_dpi'], 2)}% of DPI over 4q to {T.fmt_period(rv)}"
        )
    findings.append(Finding(f"Current ({cur_q}): " + "; ".join(cur_bits) + ".", ["table:current"]))
    findings.append(
        Finding(
            "Aggregate ratios describe the household sector as a whole (Z.1 also includes nonprofits); they do not "
            "describe every income or wealth group, and the DFA group estimates between and after Survey of "
            "Consumer Finances waves are interpolations and model extrapolations.",
            kind="limitation",
        )
    )

    cur_rows = []
    for col, label in (
        [("saving", "saving rate"), ("saving_pct_rank_10y", "saving rate percentile (10y)")]
        + [(c, CONDITIONERS[c]) for c in CONDITIONERS]
        + [(k, v) for k, v in BAL_COLS.items() if k not in CONDITIONERS]
    ):
        t = df[col].last_valid_index()
        if t is None:
            cur_rows.append({"measure": label, "quarter": "n/a"})
            continue
        row = {"measure": label, "quarter": T.fmt_period(t), "value": float(df.at[t, col])}
        if f"{col}_rank" in df:
            row["pct_rank_10y"] = df.at[t, f"{col}_rank"]
            row["tercile"] = df.at[t, f"{col}_terc"]
        cur_rows.append(row)
    current = pd.DataFrame(cur_rows)

    # ---- summary (answer to the question, generated from the numbers above)
    sub_nw = cond[cond["conditioner"] == "nw_dpi"].set_index("tercile")
    sub_dsr = cond[cond["conditioner"] == "dsr_legacy"].set_index("tercile")
    e_chg, c_chg = comp_e["next4q_pce_yoy_change"], comp_c["next4q_pce_yoy_change"]
    rel = "smaller than" if e_chg > c_chg else "larger than" if e_chg < c_chg else "the same as"
    hi_share = sub_nw.at["high", "n_episode_q"] / max(sub_nw["n_episode_q"].sum(), 1) * 100
    hi_share_o = sub_nw.at["high", "n_other_q"] / max(sub_nw["n_other_q"].sum(), 1) * 100

    def _sig_text(pairs: list[tuple[str, float]]) -> str:
        sig = [m for m, p in pairs if not np.isnan(p) and p < 0.05]
        if not sig:
            return "p ≥ 0.05 in every model: not distinguishable from zero"
        return "p < 0.05 in model(s) " + ", ".join(sig)

    summary = (
        f"Using v1's episode definition ({int(mask.sum())} quarters, {len(eps)} episodes), the change in "
        f"consumption growth after episodes ({_f(e_chg, unit='pp')}) is {rel} after equally strong non-episode "
        f"quarters ({_f(c_chg, unit='pp')}), as in v1. Episodes are concentrated in high-wealth states: "
        f"{_f(hi_share, 0)}% of episode quarters vs {_f(hi_share_o, 0)}% of other quarters had net worth/income in "
        f"the top tercile of its trailing 10 years. Conditioning on wealth and "
        f"debt service: episode minus matched control is {_f(sub_nw.at['low', 'episode_minus_control'], unit='pp')} when net "
        f"worth/income is in the low tercile of its trailing 10 years vs {_f(sub_nw.at['high', 'episode_minus_control'], unit='pp')} "
        f"in the high tercile, and {_f(sub_dsr.at['low', 'episode_minus_control'], unit='pp')} vs "
        f"{_f(sub_dsr.at['high', 'episode_minus_control'], unit='pp')} for low vs high (previous-methodology) debt service. "
        f"With current growth as a mean-reversion control, the episode coefficient moves from {_f(a_ep, 2)} to "
        f"{_f(b_ep, 2)} when wealth terms are added and from {_f(a2_ep, 2)} to {_f(c_ep, 2)} with debt service terms "
        f"({_sig_text([('A', a_p), ('B', b_p), (chr(65) + chr(39), a2_p), ('C', c_p)])}). "
        "Cell sizes are small and episodes overlap, so differences between terciles are descriptive, not evidence "
        "of a conditional effect."
    )

    cov = {}
    for c in CONDITIONERS:
        r = d[f"{c}_rank"].dropna()
        cov[f"{c} tercile available from"] = T.fmt_period(r.index[0]) if not r.empty else "n/a"
        cov[f"episode quarters with {c} tercile"] = int((mask & d[f"{c}_terc"].notna()).sum())
    sample = {
        "quarters analysed (pandemic excluded)": len(d),
        "first quarter": T.fmt_period(d.index[0]),
        "last quarter": T.fmt_period(d.index[-1]),
        "episodes": len(eps),
        "episode quarters": int(mask.sum()),
        "matched control quarters": int(ctrl_mask.sum()),
        **cov,
        "DFA quarters": len(dfa) if not dfa.empty else 0,
        "DFA first quarter": T.fmt_period(dfa.index[0]) if not dfa.empty else "n/a",
    }
    limitations = base_lims + [
        "Aggregate data do not describe every income group: Z.1 and the DSR are sector totals (Z.1 includes "
        "nonprofits); the DFA allocates those totals with triennial SCF shares, interpolated between waves and "
        "extrapolated after the latest wave, so recent group movements largely restate aggregates.",
        "Credit is observed as balances. Changes are net borrowing (new borrowing minus repayments and "
        "charge-offs); gross flows, refinancing and the borrowers behind them are not observed.",
        "Z.1 levels are not seasonally adjusted and market-valued assets swing with asset prices; only 4-quarter "
        "changes are used. Net worth/DPI trends up over decades, hence ranks relative to the trailing 10 years.",
        "The two debt service series are different measures (the current one includes mortgage escrow and starts in "
        "2005, giving few episodes); they are analysed separately and never spliced. The previous-methodology "
        "series ends in 2024:Q1 and the FOR in 2023:Q3.",
        "Tercile cells contain few, overlapping episodes (consecutive quarters share outcomes); HAC standard errors "
        "only partly address this, and p-values use a normal approximation.",
        "Wealth and debt service are conditioning states, not causes: high net worth/income, low saving and strong "
        "spending can share drivers (asset-price booms, credit conditions).",
    ]
    return StudyResult(
        st,
        summary=summary,
        findings=findings,
        tables={
            "conditioning": cond,
            "regressions": reg,
            "balances_flows_wealth": bal,
            "distribution": dist,
            "episodes": ep,
            "current": current,
        },
        table_notes={
            "conditioning": "Terciles relative to each conditioner's trailing 40 quarters. Control = non-episode "
            "quarters in the same tercile with real PCE growth ≥ the median episode quarter of that tercile. "
            "Outcome: change in real PCE y/y over the next 4 quarters (pp).",
            "regressions": f"OLS, Newey-West standard errors ({HAC_LAGS} lags), normal-approximation p-values. Pairs "
            "(A,B) and (A',C) share samples. Ranks are scaled 0-1.",
            "balances_flows_wealth": "Means over episode quarters, matched controls and all other quarters "
            "(pandemic excluded). Net flows: 4-quarter change in the balance as % of disposable income at an annual "
            "rate; real: deflated by the PCE price index.",
            "distribution": "Board DFA wealth percentile groups; top 10% = 90th-99th + 99th-99.9th + top 0.1%. "
            "Debt-to-assets = liabilities / (net worth + liabilities).",
        },
        sample=sample,
        sensitivity=sens,
        limitations=limitations,
        next_steps=[
            "Repeat with first-published saving rates (BEA archive) to classify episodes in real time.",
            "Add income-group DFA measures (bottom 40% by income) and the NY Fed household debt report if its "
            "Equifax-sourced terms are clarified.",
        ],
        inputs_sha256=fp,
    )
