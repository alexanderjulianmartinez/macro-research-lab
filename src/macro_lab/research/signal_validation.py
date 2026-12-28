"""Historical evaluation of signal triggers against simple baselines (methodology `signal-validation-v1`).

For signals whose trigger can be reconstructed on history, the trigger is compared with:
- base rate: always predict the development-sample majority outcome;
- persistence: predict that the outcome over the next window repeats what happened over the last window;
- mean reversion (continuous targets only): predict movement toward the trailing 10-year mean.
Outcomes and horizons are each signal's pre-registered outcome rule (signals.py); nothing is tuned. Development
sample through 2004, evaluation from 2005 (after a gap of one horizon). Overlapping windows are reported with
non-overlapping counts and the number of distinct activation episodes. Latest-vintage data: descriptive, NOT
real-time. Results never change a signal's validation status: promotion requires forward evidence.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult
from macro_lab.store import Store

METHOD = "signal-validation-v1"
DEV_END = pd.Timestamp("2004-12-31")
EVAL_START = pd.Timestamp("2005-01-01")


def _recession_months() -> pd.DatetimeIndex:
    q = T.recession_quarters()
    return pd.DatetimeIndex(sorted({m for t in q for m in pd.date_range(t, periods=3, freq="MS")}))


@dataclass
class Case:
    signal_id: str
    outcome: str
    horizon: int  # periods
    freq: str
    trigger: pd.Series  # bool
    target: pd.Series  # bool outcome aligned at signal date
    persistence: pd.Series | None  # bool prediction
    mean_reversion: pd.Series | None  # bool prediction


def _infl(store: Store) -> Case | None:
    f = T.frame(store, "PCE_CORE")
    if f.empty:
        return None
    y = f["yoy_pct"]
    trig = (f["ann3m_pct"] > y).where(f["ann3m_pct"].notna() & y.notna())
    tgt = (y.shift(-6) > y).where(y.shift(-6).notna())
    pers = (y > y.shift(6)).where(y.shift(6).notna())
    mr = (y < y.rolling(120, min_periods=60).mean()).where(y.rolling(120, min_periods=60).mean().notna())
    return Case("SIG-INFL-MOMENTUM", "core PCE y/y higher 6 months later", 6, "M", trig, tgt, pers, mr)


def _sahm(store: Store) -> Case | None:
    f = T.frame(store, "UNRATE")
    if f.empty:
        return None
    rec = _recession_months()
    idx = f.index
    in_rec = pd.Series(idx.isin(rec), index=idx)
    fut = pd.Series([bool(((rec >= t) & (rec < t + pd.DateOffset(months=12))).any()) for t in idx], index=idx)
    fut = fut.where(idx <= idx.max() - pd.DateOffset(months=12))
    trig = (f["sahm_pp"] >= 0.5).where(f["sahm_pp"].notna())
    return Case(
        "SIG-SAHM",
        "NBER recession month within the next 12 months",
        12,
        "M",
        trig,
        fut,
        in_rec,  # persistence: currently in recession
        None,
    )


def _curve(store: Store) -> Case | None:
    a, b = T.frame(store, "UST10Y"), T.frame(store, "UST3M")
    if a.empty or b.empty:
        return None
    s = (a["value"].resample("MS").mean() - b["value"].resample("MS").mean()).dropna()
    rec = _recession_months()
    starts = pd.DatetimeIndex([m for m in rec if (m - pd.DateOffset(months=1)) not in rec])
    idx = s.index
    in_rec = idx.isin(rec)
    fut = pd.Series(
        [bool(((starts > t) & (starts <= t + pd.DateOffset(months=24))).any()) for t in idx], index=idx
    )
    fut = fut.where((idx <= idx.max() - pd.DateOffset(months=24)) & ~in_rec)
    trig = (s < 0).where(~in_rec)
    # persistence: a recession started within the past 24 months
    pers = pd.Series(
        [bool(((starts <= t) & (starts > t - pd.DateOffset(months=24))).any()) for t in idx], index=idx
    )
    return Case(
        "SIG-CURVE-INVERSION",
        "NBER recession starts within 24 months (expansion months only)",
        24,
        "M",
        trig,
        fut,
        pers,
        None,
    )


def _spend(store: Store) -> Case | None:
    c, y, s = T.frame(store, "PCE_REAL_Q"), T.frame(store, "DPI_REAL_Q"), T.frame(store, "SAVING_RATE_Q")
    if c.empty or y.empty or s.empty:
        return None
    d = pd.DataFrame({"c": c["yoy_pct"], "y": y["yoy_pct"], "s": s["value"]}).dropna()
    p25 = d["s"].shift(1).rolling(40, min_periods=40).quantile(0.25)
    trig = ((d["c"] > d["y"]) & (d["s"] <= p25)).where(p25.notna())
    tgt = (d["c"].shift(-4) < d["c"]).where(d["c"].shift(-4).notna())
    pers = (d["c"] < d["c"].shift(4)).where(d["c"].shift(4).notna())
    mr = (d["c"] > d["c"].rolling(40, min_periods=20).mean()).where(
        d["c"].rolling(40, min_periods=20).mean().notna()
    )
    return Case(
        "SIG-SPEND-ABOVE-INCOME", "real PCE y/y growth lower 4 quarters later", 4, "Q", trig, tgt, pers, mr
    )


def _lend(store: Store) -> Case | None:
    f, u = T.frame(store, "SLOOS_CI"), T.frame(store, "UNRATE")
    if f.empty or u.empty:
        return None
    sl = f["value"].dropna()
    uq = T.to_quarterly(u["value"]).reindex(sl.index)
    trig = sl > 0
    tgt = (uq.shift(-4) > uq).where(uq.shift(-4).notna())
    pers = (uq > uq.shift(4)).where(uq.shift(4).notna())
    return Case(
        "SIG-LENDING-TIGHTENING", "unemployment rate higher 4 quarters later", 4, "Q", trig, tgt, pers, None
    )


BUILDERS = (_infl, _sahm, _curve, _spend, _lend)


def _acc(pred: pd.Series, tgt: pd.Series) -> tuple[float, int]:
    d = pd.DataFrame({"p": pred, "t": tgt}).dropna()
    return (float((d["p"].astype(bool) == d["t"].astype(bool)).mean()) if len(d) else np.nan), len(d)


def evaluate_case(c: Case) -> dict:
    d = pd.DataFrame({"trig": c.trigger, "tgt": c.target}).dropna()
    d["trig"], d["tgt"] = d["trig"].astype(bool), d["tgt"].astype(bool)
    gap = pd.DateOffset(months=c.horizon if c.freq == "M" else 3 * c.horizon)
    dev = d[d.index <= DEV_END - gap]
    ev = d[d.index >= EVAL_START]
    majority = bool(dev["tgt"].mean() >= 0.5) if len(dev) else True
    out = {
        "signal": c.signal_id,
        "outcome": c.outcome,
        "horizon": f"{c.horizon}{c.freq.lower()}",
        "sample": f"{T.fmt_period(d.index.min())}–{T.fmt_period(d.index.max())}" if len(d) else "",
    }
    for name, s in (("full", d), ("eval", ev)):
        on, off = s[s["trig"]], s[~s["trig"]]
        out[f"{name}_n"] = len(s)
        out[f"{name}_n_nonoverlap"] = len(s.iloc[:: c.horizon])
        out[f"{name}_active_n"] = len(on)
        out[f"{name}_episodes"] = len(T.episodes(s["trig"]))
        out[f"{name}_p_outcome_active"] = on["tgt"].mean() if len(on) else np.nan
        out[f"{name}_p_outcome_inactive"] = off["tgt"].mean() if len(off) else np.nan
    out["eval_acc_signal"], _ = _acc(ev["trig"], ev["tgt"])
    out["eval_acc_base_rate"], _ = _acc(pd.Series(majority, index=ev.index), ev["tgt"])
    out["eval_acc_persistence"] = (
        _acc(c.persistence.reindex(ev.index), ev["tgt"])[0] if c.persistence is not None else np.nan
    )
    out["eval_acc_mean_reversion"] = (
        _acc(c.mean_reversion.reindex(ev.index), ev["tgt"])[0] if c.mean_reversion is not None else np.nan
    )
    out["dev_majority_outcome"] = majority
    return out


def study_signal_validation(store: Store) -> StudyResult:
    st = Study(
        "signal-historical-validation",
        "Signals: historical evaluation against baselines",
        "Do signal triggers, reconstructed on history, describe their pre-registered outcomes better than base "
        "rates, persistence or mean reversion, once overlapping windows and small numbers of episodes are "
        "taken into account?",
        (f"development to {DEV_END:%Y}", f"evaluation from {EVAL_START:%Y}"),
        "latest",
        METHOD,
        ("PCE_CORE", "UNRATE", "UST10Y", "UST3M", "PCE_REAL_Q", "DPI_REAL_Q", "SAVING_RATE_Q", "SLOOS_CI"),
    )
    rows = []
    for b in BUILDERS:
        c = b(store)
        if c is not None:
            rows.append(evaluate_case(c))
    tbl = pd.DataFrame(rows)
    findings = []
    for r in rows:
        best_base = np.nanmax(
            [r["eval_acc_base_rate"], r["eval_acc_persistence"], r["eval_acc_mean_reversion"]]
        )
        verdict = (
            "beat every baseline" if r["eval_acc_signal"] > best_base else "did not beat the best baseline"
        )
        findings.append(
            Finding(
                f"{r['signal']} ({r['outcome']}): in the evaluation sample the trigger {verdict} (accuracy "
                f"{r['eval_acc_signal'] * 100:.0f}% vs base rate {r['eval_acc_base_rate'] * 100:.0f}%, persistence "
                f"{_pct(r['eval_acc_persistence'])}, mean reversion {_pct(r['eval_acc_mean_reversion'])}); outcome "
                f"frequency when active {_pct(r['eval_p_outcome_active'])} vs inactive "
                f"{_pct(r['eval_p_outcome_inactive'])}; {r['eval_episodes']} activation episodes, "
                f"{r['eval_n_nonoverlap']} non-overlapping windows of {r['eval_n']} observations.",
                ["table:evaluation"],
                "statistical",
            )
        )
    findings.append(
        Finding(
            "No signal's validation status changes: historical evaluation on revised data is descriptive; promotion "
            "requires accumulated forward outcomes (signal_evaluations). SIG-REAL-LED-RISE (9 episodes since 2003) and "
            "SIG-GROWTH-JOBS-GAP (see the point-in-time Study A) are not re-evaluated here.",
            [],
            "limitation",
        )
    )
    return StudyResult(
        st,
        summary=" ".join(f.text for f in findings[:2]),
        findings=findings,
        tables={"evaluation": tbl},
        table_notes={
            "evaluation": "p_outcome_active/inactive = outcome frequency when the trigger was on/off. "
            "Accuracy compares a yes/no call with the outcome; base rate = always predict the "
            "development-sample majority outcome. n_nonoverlap = every horizon-th observation."
        },
        sample={"signals evaluated": len(rows)},
        sensitivity=["Single pre-specified split; outcomes and horizons are those registered in signals.py."],
        limitations=[
            "Latest-vintage data (unemployment and PCE are revised); triggers in real time could differ.",
            "NBER recession dates are known only ex post.",
            "Recession outcomes rest on 2 evaluation-period recessions (2008-09 and 2020); accuracy is "
            "dominated by the many non-recession months.",
            "Accuracy is a crude score for rare outcomes; conditional frequencies and episode counts are shown "
            "alongside.",
        ],
        inputs_sha256=_fp(store),
    )


def _pct(x) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{x * 100:.0f}%"


def _fp(store: Store) -> str:
    h = hashlib.sha256(METHOD.encode())
    for k in (
        "PCE_CORE",
        "UNRATE",
        "UST10Y",
        "UST3M",
        "PCE_REAL_Q",
        "DPI_REAL_Q",
        "SAVING_RATE_Q",
        "SLOOS_CI",
    ):
        s = store.series(k)
        h.update(f"{k}|{len(s)}|{s['value'].sum() if not s.empty else 0:.6f}".encode())
    return h.hexdigest()
