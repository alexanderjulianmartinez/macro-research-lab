"""Study C v2: which inflation measures carry information about inflation 12 months later?
(methodology `inflation-study-v2`)

Chronological development/evaluation design. Every candidate is a pre-specified linear forecast of core inflation 12
months ahead, fitted ONCE on the development sample (no thresholds searched, no specification chosen by evaluation
results) and judged on the later evaluation sample against two baselines:
- persistence: inflation 12 months ahead equals today's y/y rate (random walk);
- unconditional: the development-sample mean.
Forecast-loss differences use Newey-West standard errors (12 lags) because consecutive monthly 12-month-ahead
targets overlap; the effective number of independent observations is roughly n/12.

Latest-vintage data (PCE is revised; CPI seasonal factors revise each February): this is a descriptive out-of-sample
comparison, not a real-time forecast evaluation. Inputs dated month t are published in month t+1, so a
"12-month-ahead" forecast is in practice about 11 months ahead.
"""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult
from macro_lab.store import Store

METHOD = "inflation-study-v2"
H = 12
DEV_END = pd.Timestamp("2007-12-01")  # last predictor month in development (targets realised by 2008-12)
EVAL_START = pd.Timestamp(
    "2009-01-01"
)  # first predictor month in evaluation (no target overlap with development)
PANDEMIC = (pd.Timestamp("2020-01-01"), pd.Timestamp("2022-12-01"))
BREADTH_KEYS = (
    "CPI_CORE_GOODS",
    "CPI_SHELTER",
    "CPI_SERV_EX_ENERGY",
    "PCE_GOODS_PRICE",
    "PCE_SERVICES_PRICE",
    "PCE_HOUSING_PRICE",
)
TARGETS = {"PCE_CORE": "core PCE", "CPI_CORE": "core CPI"}


def _col(store: Store, key: str, field: str) -> pd.Series:
    f = T.frame(store, key)
    return f[field] if (not f.empty and field in f) else pd.Series(dtype=float)


def _quarterly_to_monthly_available(store: Store, key: str, field: str = "yoy_pct") -> pd.Series:
    """Quarterly y/y aligned to the months when it was available (published about 5 weeks after quarter end)."""
    q = _col(store, key, field).dropna()
    if q.empty:
        return q
    q.index = q.index + pd.DateOffset(months=5)  # Q1 (Jan) -> available from June
    return q.resample("MS").ffill()


def build_frame(store: Store, target: str) -> pd.DataFrame:
    f = T.frame(store, target)
    if f.empty:
        return pd.DataFrame()
    d = pd.DataFrame(index=f.index)
    d["yoy"] = f["yoy_pct"]
    d["mom_ann"] = ((1 + f["mom_pct"] / 100) ** 12 - 1) * 100
    d["ann3m"] = f["ann3m_pct"]
    d["ann6m"] = f["ann6m_pct"]
    d["target"] = f["yoy_pct"].shift(-H)
    d["accel"] = d["ann3m"] - d["yoy"]
    comps = {}
    for k in BREADTH_KEYS:
        c = T.frame(store, k)
        if not c.empty:
            comps[k] = c["ann3m_pct"] - c["yoy_pct"]
    if comps:
        cdf = pd.DataFrame(comps).reindex(d.index)
        d["breadth"] = (cdf > 0).sum(axis=1).where(cdf.notna().all(axis=1)) / len(comps)
        d["comp_accel_mean"] = cdf.mean(axis=1).where(cdf.notna().all(axis=1))
    d["services_ann3m"] = _col(store, "PCE_SERVICES_PRICE", "ann3m_pct").reindex(d.index)
    d["shelter_yoy"] = _col(store, "CPI_SHELTER", "yoy_pct").reindex(d.index)
    d["ulc_yoy"] = _quarterly_to_monthly_available(store, "ULC").reindex(d.index)
    d["productivity_yoy"] = _quarterly_to_monthly_available(store, "PRODUCTIVITY").reindex(d.index)
    d["wages_yoy"] = _col(store, "AHE", "yoy_pct").reindex(d.index)
    d["ppi_yoy"] = _col(store, "PPI_FD", "yoy_pct").reindex(d.index)
    return d


# Pre-specified candidates: (name, regressors, description). "persistence"/"unconditional" are baselines.
CANDIDATES = [
    ("m/m annualized", ["mom_ann"], "a + b·(m/m annualized)"),
    ("3m annualized", ["ann3m"], "a + b·(3-month annualized)"),
    ("6m annualized", ["ann6m"], "a + b·(6-month annualized)"),
    ("y/y (fitted)", ["yoy"], "a + b·(y/y)"),
    ("y/y + own acceleration", ["yoy", "accel"], "a + b·y/y + c·(3m ann − y/y)"),
    ("y/y + component acceleration", ["yoy", "comp_accel_mean"], "a + b·y/y + c·mean(component 3m − y/y)"),
    ("y/y + breadth", ["yoy", "breadth"], "a + b·y/y + c·(share of 6 aggregates accelerating)"),
    ("y/y + services 3m", ["yoy", "services_ann3m"], "a + b·y/y + c·(PCE services 3m ann)"),
    ("y/y + shelter", ["yoy", "shelter_yoy"], "a + b·y/y + c·(CPI shelter y/y)"),
    ("y/y + unit labor costs", ["yoy", "ulc_yoy"], "a + b·y/y + c·(ULC y/y, as available)"),
    ("y/y + productivity", ["yoy", "productivity_yoy"], "a + b·y/y + c·(productivity y/y, as available)"),
    ("y/y + wages", ["yoy", "wages_yoy"], "a + b·y/y + c·(AHE y/y)"),
    ("y/y + PPI final demand", ["yoy", "ppi_yoy"], "a + b·y/y + c·(PPI final demand y/y)"),
]


def _fit(dev: pd.DataFrame, cols: list[str]) -> np.ndarray | None:
    X = np.column_stack([np.ones(len(dev)), dev[cols].to_numpy(float)])
    if len(dev) < 60:
        return None
    beta, *_ = np.linalg.lstsq(X, dev["target"].to_numpy(float), rcond=None)
    return beta


def _dm(e_model: pd.Series, e_base: pd.Series) -> tuple[float, float]:
    """Diebold-Mariano style: mean squared-loss difference and its Newey-West t-stat (negative = model better)."""
    dl = (e_model**2 - e_base**2).dropna().to_numpy(float)
    n = len(dl)
    if n < 24 or np.allclose(dl, 0):
        return np.nan, np.nan
    u = dl - dl.mean()
    var = u @ u / n
    for L in range(1, H + 1):
        var += 2 * (1 - L / (H + 1)) * (u[L:] @ u[:-L]) / n
    return float(dl.mean()), float(dl.mean() / np.sqrt(var / n)) if var > 0 else np.nan


def evaluate(d: pd.DataFrame, exclude_pandemic: bool = False) -> pd.DataFrame:
    dev_all = d[d.index <= DEV_END]
    ev_all = d[d.index >= EVAL_START]
    if exclude_pandemic:
        ev_all = ev_all[(ev_all.index < PANDEMIC[0] - pd.DateOffset(months=H)) | (ev_all.index > PANDEMIC[1])]
    rows = []
    base = ev_all.dropna(subset=["target", "yoy"])
    for name, cols, desc in [
        ("persistence", [], "today's y/y"),
        ("unconditional", [], "development mean"),
    ] + CANDIDATES:
        need = ["target", *cols] if cols else ["target", "yoy"]
        dev = dev_all.dropna(subset=need)
        ev = base.dropna(subset=need)
        rec = {
            "candidate": name,
            "specification": desc,
            "n_dev": len(dev),
            "n_eval": len(ev),
            "dev_start": T.fmt_period(dev.index.min()) if len(dev) else None,
        }
        if name == "persistence":
            pred = ev["yoy"]
        elif name == "unconditional":
            pred = pd.Series(dev["target"].mean(), index=ev.index)
        else:
            beta = _fit(dev, cols) if len(ev) else None
            if beta is None:
                rec["note"] = "insufficient development history (series starts too late)"
                rows.append(rec)
                continue
            pred = pd.Series(
                np.column_stack([np.ones(len(ev)), ev[cols].to_numpy(float)]) @ beta, index=ev.index
            )
            rec["coefficients"] = ", ".join(
                f"{c}={b:+.2f}" for c, b in zip(["const", *cols], beta, strict=True)
            )
        err = ev["target"] - pred
        e_pers = ev["target"] - ev["yoy"]
        rec["rmse"] = float(np.sqrt((err**2).mean()))
        rec["rmse_persistence_same_months"] = float(np.sqrt((e_pers**2).mean()))
        rec["rmse_ratio_vs_persistence"] = rec["rmse"] / rec["rmse_persistence_same_months"]
        rec["mae"] = float(err.abs().mean())
        dlt, t = _dm(err, e_pers)
        rec["loss_diff_vs_persistence"], rec["hac_t"] = dlt, t
        actual_up = ev["target"] > ev["yoy"]
        pred_up = pred > ev["yoy"]
        rec["direction_hit_rate"] = float((actual_up == pred_up).mean()) if name != "persistence" else np.nan
        rec["effective_n_approx"] = len(ev) // H
        rows.append(rec)
    out = pd.DataFrame(rows)
    # Directional base rate: always predict the development-sample majority direction of the 12-month change
    dev_dir = (dev_all["target"] > dev_all["yoy"]).dropna()
    majority_up = dev_dir.mean() >= 0.5
    ev_dir = base["target"] > base["yoy"]
    out.attrs["direction_base_rate"] = float((ev_dir == majority_up).mean())
    out.attrs["majority_up"] = bool(majority_up)
    return out


def study_inflation_v2(store: Store) -> StudyResult:
    st = Study(
        "inflation-measures-evaluation",
        "Study C v2: inflation measures, persistence and out-of-sample usefulness",
        "Which inflation measures (m/m, 3-month and 6-month annualized, y/y, component acceleration, breadth, "
        "services, shelter, labor costs, producer prices) improve on persistence and unconditional baselines in "
        "describing core inflation 12 months later, in a chronological out-of-sample comparison?",
        (f"development to {T.fmt_period(DEV_END)}", f"evaluation from {T.fmt_period(EVAL_START)}"),
        "latest",
        METHOD,
        tuple(TARGETS) + BREADTH_KEYS + ("ULC", "PRODUCTIVITY", "AHE", "PPI_FD", "CPI_SHELTER"),
    )
    tables, notes, findings = {}, {}, []
    sample = {}
    for tgt, label in TARGETS.items():
        d = build_frame(store, tgt)
        if d.empty:
            findings.append(Finding(f"{label}: not stored; skipped.", [], "limitation"))
            continue
        for excl in (False, True):
            ev = evaluate(d, excl)
            tag = f"{tgt.lower()}_{'ex_pandemic' if excl else 'full'}"
            tables[tag] = ev.drop(columns=[c for c in ("rmse_persistence_same_months",) if c in ev])
            notes[tag] = (
                f"Target: {label} y/y 12 months ahead. Evaluation months from {T.fmt_period(EVAL_START)}"
                + (" excluding forecasts whose target falls in 2020-2022" if excl else "")
                + ". rmse_ratio < 1 = smaller errors than persistence over the same months; loss_diff < 0 with "
                f"|hac_t| > 2 = a consistent improvement. Directional base rate (always predict the development "
                f"majority direction, {'up' if ev.attrs['majority_up'] else 'down'}): "
                f"{ev.attrs['direction_base_rate'] * 100:.0f}%."
            )
            sample[f"{label} evaluation months ({'ex 2020-22' if excl else 'full'})"] = int(
                ev.loc[ev["candidate"] == "persistence", "n_eval"].iloc[0]
            )
            ok = ev.dropna(subset=["rmse_ratio_vs_persistence"])
            ok = ok[~ok["candidate"].isin(["persistence"])]
            better = ok[(ok["rmse_ratio_vs_persistence"] < 1)]
            sig = better[better["hac_t"] < -2]
            unc = ok[ok["candidate"] == "unconditional"].iloc[0]
            best = ok.sort_values("rmse_ratio_vs_persistence").iloc[0]
            skipped = (
                ev[ev.get("note", pd.Series(dtype=object)).notna()]["candidate"].tolist()
                if "note" in ev
                else []
            )
            findings.append(
                Finding(
                    f"{label}, {'excluding 2020-22' if excl else 'full evaluation sample'} (n = "
                    f"{int(ok['n_eval'].max())} months, ≈{int(ok['n_eval'].max()) // H} independent 12-month windows): "
                    f"{len(better)} of {len(ok)} candidates had lower RMSE than persistence; {len(sig)} did so with "
                    f"|HAC t| > 2 ({', '.join(sig['candidate']) or 'none'}). Unconditional mean RMSE ratio "
                    f"{unc['rmse_ratio_vs_persistence']:.2f}. Lowest ratio: {best['candidate']} "
                    f"({best['rmse_ratio_vs_persistence']:.2f}, t = {best['hac_t']:.1f}) — reported for completeness, "
                    "not selected as a model."
                    + (f" Not evaluable (history too short): {', '.join(skipped)}." if skipped else ""),
                    [f"table:{tag}"],
                    "statistical",
                )
            )
        # horizon-shape comparison: m/m vs 3m vs 6m vs y/y (full sample)
        ev = evaluate(d)
        s = ev.set_index("candidate")["rmse_ratio_vs_persistence"]
        findings.append(
            Finding(
                f"{label}, measurement window: RMSE ratios vs persistence — m/m {s.get('m/m annualized', np.nan):.2f}, "
                f"3m {s.get('3m annualized', np.nan):.2f}, 6m {s.get('6m annualized', np.nan):.2f}, fitted y/y "
                f"{s.get('y/y (fitted)', np.nan):.2f}. Noisier short windows "
                + (
                    "did worse"
                    if s.get("m/m annualized", 0) > s.get("6m annualized", 0)
                    else "did not do worse"
                )
                + " than longer ones.",
                [f"table:{tgt.lower()}_full"],
                "statistical",
            )
        )
    return StudyResult(
        st,
        summary=" ".join(f.text for f in findings[:2]),
        findings=findings,
        tables=tables,
        table_notes=notes,
        sample=sample,
        sensitivity=[
            "Evaluation with and without forecasts whose target falls in 2020-2022.",
            "No thresholds were searched; each candidate has one pre-specified linear form fitted once on the "
            "development sample.",
        ],
        limitations=[
            "Latest-vintage data: core PCE is revised (mean absolute first-to-mature revision of core PCE y/y ≈0.18pp "
            "in the revision study), so evaluation errors are smaller than a real-time forecaster would have faced.",
            "Overlapping 12-month targets: about one independent observation per year; HAC t-statistics are "
            "approximate with few effective observations.",
            "Wages (AHE, from 2006) and PPI final demand (from 2009-11) start too late for the development sample and "
            "cannot be evaluated chronologically here.",
            "Breadth uses six published aggregates (overlapping CPI and PCE groupings), not the ~180 components behind "
            "trimmed-mean or median measures.",
            "One development/evaluation split (2007/2009); results could differ with another split. Evaluation spans a "
            "low-inflation decade and the 2021-23 surge.",
            "No candidate is promoted to a validated signal; this is descriptive model comparison.",
        ],
        inputs_sha256=_fingerprint(store),
    )


def _fingerprint(store: Store) -> str:
    h = hashlib.sha256(METHOD.encode())
    for k in (*TARGETS, *BREADTH_KEYS, "ULC", "PRODUCTIVITY", "AHE", "PPI_FD"):
        s = store.series(k)
        h.update(f"{k}|{len(s)}|{s['value'].sum() if not s.empty else 0:.6f}".encode())
    return h.hexdigest()
