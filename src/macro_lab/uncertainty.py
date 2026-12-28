"""Observation uncertainty from historical revisions (methodology `revision-uncertainty-v1`).

For indicators with archived BEA release vintages, the distribution of later revisions is measured by release stage
(1st, 2nd, 3rd archived estimate) against a *mature* estimate (latest archived value at least three years after
first publication). Current observations are shown with an **empirical historical revision range**: the current
value plus the 10th-90th (and 5th-95th) percentiles of past revisions from the same stage.

These ranges describe how much estimates at this stage have historically moved. They are NOT forecast confidence
intervals: they ignore definitional changes still to come, assume the past revision process is representative, and
their empirical coverage is checked out of sample (chronological split) and reported next to them. No confidence
scores are derived.

Monthly growth rates are computed inside each vintage (never mixing vintages). "Stage" for monthly series counts
archived publications; the archive may skip an intermediate monthly vintage (docs/vintages.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from macro_lab import vintages as V
from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult
from macro_lab.store import Store

METHOD = "revision-uncertainty-v1"
MATURE_DAYS = 1095  # a "mature" estimate is the latest archived value >= 3 years after first publication
SPLIT = date(
    2015, 1, 1
)  # ranges estimated on periods first published before, coverage checked on those after
QUANTS = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)


@dataclass(frozen=True)
class Spec:
    key: str  # release_vintages series key
    label: str
    transform: str  # "level" (as published) | "yoy" (within-vintage % change over `lag` periods)
    lag: int
    freq: str  # Q | M
    obs_key: str  # registry key of the current observation
    obs_field: str  # transformed field of the current observation
    unit: str = "pp"


SPECS = [
    Spec(
        "GDP_GROWTH_SAAR_PUBLISHED",
        "Real GDP growth, q/q SAAR (as published)",
        "level",
        0,
        "Q",
        "GDP",
        "qoq_saar_pct",
    ),
    Spec("GDP", "Real GDP growth, y/y", "yoy", 4, "Q", "GDP", "yoy_pct"),
    Spec("PCE_PRICE", "PCE inflation (headline), y/y", "yoy", 12, "M", "PCE_PRICE", "yoy_pct"),
    Spec("PCE_CORE", "Core PCE inflation, y/y", "yoy", 12, "M", "PCE_CORE", "yoy_pct"),
    Spec("PCE_REAL", "Real consumer spending (PCE), y/y", "yoy", 12, "M", "PCE_REAL", "yoy_pct"),
    Spec("DPI_REAL", "Real disposable personal income, y/y", "yoy", 12, "M", "DPI_REAL", "yoy_pct"),
    Spec("SAVING_RATE", "Personal saving rate (level, % of DPI)", "level", 0, "M", "SAVING_RATE", "value"),
]
BY_KEY = {s.key: s for s in SPECS}


def stage_values(store: Store, spec: Spec) -> pd.DataFrame:
    """period, published_date, stage, value (transformed within each vintage); only periods first seen in the archive."""
    rel = V.releases(store, spec.key)
    if rel.empty:
        return pd.DataFrame(columns=["period", "published_date", "stage", "value"])
    rel["period"] = pd.to_datetime(rel["period"])
    if spec.transform == "yoy":
        off = pd.DateOffset(months=spec.lag if spec.freq == "M" else 3 * spec.lag)
        parts = []
        for pub, g in rel.groupby("published_date"):
            s = g.set_index("period")["value"]
            prev = s.reindex(s.index - off).to_numpy()
            parts.append(
                pd.DataFrame(
                    {"period": s.index, "published_date": pub, "value": (s.to_numpy() / prev - 1) * 100}
                )
            )
        df = pd.concat(parts, ignore_index=True).dropna(subset=["value"])
    else:
        df = rel[["period", "published_date", "value"]].copy()
    first_vintage = rel["published_date"].min()
    cover_end = rel.loc[rel["published_date"] == first_vintage, "period"].max()
    df = df[df["period"] > cover_end].sort_values(["period", "published_date"])
    df["stage"] = df.groupby("period").cumcount() + 1
    return df.reset_index(drop=True)


def revisions_by_stage(sv: pd.DataFrame, max_stage: int = 3) -> pd.DataFrame:
    """Per period: value at stages 1..max_stage, mature value, latest archived value, first publication date."""
    rows = []
    for period, g in sv.groupby("period"):
        pubs = pd.to_datetime(g["published_date"]).to_numpy()
        vals = g["value"].to_numpy()
        rec = {
            "period": period,
            "first_published": pd.Timestamp(pubs[0]).date(),
            "n_stages": len(vals),
            "latest": vals[-1],
        }
        mature_ok = (pubs[-1] - pubs[0]) >= np.timedelta64(MATURE_DAYS, "D")
        rec["mature"] = vals[-1] if mature_ok else np.nan
        for k in range(1, max_stage + 1):
            rec[f"stage{k}"] = vals[k - 1] if len(vals) >= k else np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def _q(s: pd.Series) -> dict:
    s = s.dropna()
    if len(s) < 8:
        return {"n": len(s)}
    out = {
        "n": len(s),
        "bias_mean": s.mean(),
        "mean_abs": s.abs().mean(),
        "std": s.std(),
        "share_up": (s > 0).mean(),
    }
    out |= {f"p{int(q * 100):02d}": s.quantile(q) for q in QUANTS}
    i = s.abs().idxmax()
    out["max_abs"] = float(s.loc[i])
    return out


def _turning(periods: pd.Series, freq: str) -> pd.Series:
    win = 2 if freq == "Q" else 6
    step = 3 if freq == "Q" else 1
    tp = set()
    for a, b in T.NBER_RECESSIONS_Q:
        for d in (pd.Timestamp(a), pd.Timestamp(b)):
            tp |= {d + pd.DateOffset(months=step * k) for k in range(-win, win + 1)}
    return periods.isin(tp)


def stage_stats(spec: Spec, rb: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for k in (1, 2, 3):
        rev = rb["mature"] - rb[f"stage{k}"]
        rows.append({"indicator": spec.label, "stage": k, "target": "mature (≥3y)", **_q(rev)})
    rev_l = rb["latest"] - rb["stage1"]
    rows.append({"indicator": spec.label, "stage": 1, "target": "latest archived", **_q(rev_l)})
    tp = _turning(rb["period"], spec.freq)
    rows.append(
        {
            "indicator": spec.label,
            "stage": 1,
            "target": "mature, near turning points",
            **_q((rb["mature"] - rb["stage1"])[tp]),
        }
    )
    rows.append(
        {
            "indicator": spec.label,
            "stage": 1,
            "target": "mature, other periods",
            **_q((rb["mature"] - rb["stage1"])[~tp]),
        }
    )
    return pd.DataFrame(rows)


def coverage_check(rb: pd.DataFrame, stage: int = 1) -> dict:
    """Estimate p10/p90 and p05/p95 on periods first published before SPLIT; check coverage on later mature periods."""
    rev = rb["mature"] - rb[f"stage{stage}"]
    dev = rev[pd.to_datetime(rb["first_published"]) < pd.Timestamp(SPLIT)].dropna()
    ev = rev[pd.to_datetime(rb["first_published"]) >= pd.Timestamp(SPLIT)].dropna()
    if len(dev) < 12 or len(ev) < 8:
        return {"n_dev": len(dev), "n_eval": len(ev)}
    out = {"n_dev": len(dev), "n_eval": len(ev)}
    for lo, hi, name in ((0.10, 0.90, "80"), (0.05, 0.95, "90")):
        a, b = dev.quantile(lo), dev.quantile(hi)
        out[f"coverage_{name}"] = float(((ev >= a) & (ev <= b)).mean())
    return out


def current_stage(store: Store, spec: Spec, sv: pd.DataFrame, period: pd.Timestamp) -> int:
    """Release stage of the current observation: archived publications of the period, +1 if this lab observed a
    newer value after the latest archived publication (the archive lags BEA by about one release)."""
    arch = sv[sv["period"] == period]
    n = len(arch)
    if n == 0:
        return 1
    last_pub = pd.Timestamp(arch["published_date"].max())
    hist = store.vintages(spec.obs_key)
    if not hist.empty:
        h = hist[pd.to_datetime(hist["period"]) == period]
        if not h.empty and (pd.to_datetime(h["observed_at"]) > last_pub + pd.Timedelta(days=1)).any():
            if h["change_kind"].isin(["new", "revision"]).any():
                return n + 1
    return n


def current_ranges(store: Store) -> list[dict]:
    """Empirical revision ranges around the latest observation of each indicator (for reports, exports, dashboard)."""
    out = []
    for spec in SPECS:
        sv = stage_values(store, spec)
        if sv.empty:
            continue
        rb = revisions_by_stage(sv)
        f = T.frame(store, spec.obs_key)
        if f.empty or spec.obs_field not in f or f[spec.obs_field].dropna().empty:
            continue
        s = f[spec.obs_field].dropna()
        period, value = s.index[-1], float(s.iloc[-1])
        stage = min(current_stage(store, spec, sv, period), 3)
        rev = (rb["mature"] - rb[f"stage{stage}"]).dropna()
        if len(rev) < 12:
            continue
        cov = coverage_check(rb, stage)
        out.append(
            {
                "indicator": spec.label,
                "series_key": spec.obs_key,
                "measure": spec.obs_field,
                "vintage_series": spec.key,
                "period": str(period.date()),
                "value": value,
                "release_stage": stage,
                "range80": [value + rev.quantile(0.10), value + rev.quantile(0.90)],
                "range90": [value + rev.quantile(0.05), value + rev.quantile(0.95)],
                "historical_bias_mean": rev.mean(),
                "historical_mean_abs_revision": rev.abs().mean(),
                "n_periods": int(len(rev)),
                "sample_first_published": str(rb["first_published"].min()),
                "oos_coverage_80": cov.get("coverage_80"),
                "oos_coverage_90": cov.get("coverage_90"),
                "label": "empirical historical revision range (not a forecast confidence interval; out-of-sample coverage "
                "is reported and is below nominal for most indicators, so treat as a minimum)",
                "methodology_version": METHOD,
            }
        )
    return out


def fmt_range(r: dict, d: int = 1) -> str:
    a, b = r["range80"]
    return f"{r['value']:.{d}f} (80% of past stage-{r['release_stage']} revisions → {a:.{d}f} to {b:.{d}f})"


def study_uncertainty(store: Store) -> StudyResult:
    st = Study(
        "observation-uncertainty",
        "Observation uncertainty: historical revision ranges by release stage",
        "How large and how biased are revisions to GDP growth, PCE inflation, spending, income and the saving "
        "rate by release stage, how fat are the tails, do they differ near turning points, and how well do "
        "historical ranges cover later revisions out of sample?",
        ("BEA archive (2003-)", "mature estimates (≥3y)"),
        "mixed",
        METHOD,
        tuple(s.key for s in SPECS),
        analysis_kind="point_in_time",
    )
    stats, covs, findings = [], [], []
    for spec in SPECS:
        sv = stage_values(store, spec)
        if sv.empty:
            continue
        rb = revisions_by_stage(sv)
        stats.append(stage_stats(spec, rb))
        for k in (1, 2, 3):
            c = coverage_check(rb, k)
            covs.append({"indicator": spec.label, "stage": k, **c})
    if not stats:
        return StudyResult(
            st, summary="No archived vintages stored.", limitations=["release_vintages is empty."]
        )
    tbl = pd.concat(stats, ignore_index=True)
    cov = pd.DataFrame(covs)
    s1 = tbl[(tbl["stage"] == 1) & (tbl["target"] == "mature (≥3y)")].set_index("indicator")
    for ind, r in s1.iterrows():
        if r.get("n", 0) < 8:
            continue
        c = cov[(cov["indicator"] == ind) & (cov["stage"] == 1)].iloc[0]
        cov_txt = (
            f"out-of-sample coverage of the 80% range {c['coverage_80'] * 100:.0f}% (n = {int(c['n_eval'])})"
            if pd.notna(c.get("coverage_80"))
            else "too few periods for an out-of-sample coverage check"
        )
        findings.append(
            Finding(
                f"{ind}: first print → mature estimate (n = {int(r['n'])}): mean revision {r['bias_mean']:+.2f}pp, mean "
                f"absolute {r['mean_abs']:.2f}pp, 80% between {r['p10']:+.2f} and {r['p90']:+.2f}pp, largest "
                f"{r['max_abs']:+.2f}pp; {cov_txt}.",
                ["table:revision_distribution", "table:coverage"],
                "statistical",
            )
        )
    tp = tbl[tbl["target"].str.startswith("mature, ")].pivot_table(
        index="indicator", columns="target", values="mean_abs"
    )
    if not tp.empty and tp.shape[1] == 2:
        larger = [i for i, r in tp.iterrows() if r.iloc[0] > r.iloc[1]]
        findings.append(
            Finding(
                f"Revisions near NBER turning points were larger than elsewhere for {len(larger)} of {len(tp)} "
                f"indicators ({', '.join(larger)}); the turning-point samples are small (one recession plus the 2020 "
                "episode in the archive).",
                ["table:revision_distribution"],
                "statistical",
            )
        )
    c1 = cov[(cov["stage"] == 1) & cov.get("coverage_80", pd.Series(dtype=float)).notna()]
    if not c1.empty:
        under = c1[c1["coverage_80"] < 0.7]
        findings.insert(
            0,
            Finding(
                f"Calibration check: 80% ranges built from periods first published before {SPLIT:%Y} covered later "
                f"revisions in {c1['coverage_80'].min() * 100:.0f}%–{c1['coverage_80'].max() * 100:.0f}% of cases; "
                f"{len(under)} of {len(c1)} indicators fell well short of 80% ({', '.join(under['indicator'])}). Historical "
                "revision ranges understate later revisions for most indicators, so they are shown as a minimum "
                "indication of uncertainty, never as confidence intervals.",
                ["table:coverage"],
                "statistical",
            ),
        )
    cur = current_ranges(store)
    cur_tbl = pd.DataFrame(
        [
            {
                "indicator": r["indicator"],
                "period": r["period"],
                "value": r["value"],
                "stage": r["release_stage"],
                "range80_low": r["range80"][0],
                "range80_high": r["range80"][1],
                "range90_low": r["range90"][0],
                "range90_high": r["range90"][1],
                "hist_bias": r["historical_bias_mean"],
                "n": r["n_periods"],
                "oos_coverage_80": r["oos_coverage_80"],
            }
            for r in cur
        ]
    )
    return StudyResult(
        st,
        summary=" ".join(f.text for f in findings[:2]),
        findings=findings,
        tables={"current_observations": cur_tbl, "revision_distribution": tbl, "coverage": cov},
        table_notes={
            "current_observations": "Latest observations with the range implied by past revisions from the same "
            "release stage to a mature estimate. Not a forecast confidence interval.",
            "revision_distribution": "Revision = later value − earlier value (pp). Mature = latest archived value at "
            "least 3 years after first publication. Turning points: within 2 quarters / 6 "
            "months of an NBER peak or trough.",
            "coverage": f"Ranges estimated on periods first published before {SPLIT}; coverage = share of later "
            "periods whose mature revision fell inside. Nominal 80% / 90%.",
        },
        sample={
            "indicators": len(SPECS),
            "archive publications from": "2003-12",
            "mature threshold": "3 years",
        },
        sensitivity=[
            "Mature threshold 3 years; revisions to the latest archived value (no maturity requirement) "
            "are shown for stage 1 as 'latest archived'."
        ],
        limitations=[
            "Ranges come from one archive (2003 onward) containing one full recession and the pandemic; tails are "
            "poorly estimated.",
            "Comprehensive updates add definitional changes; future ones may differ in size and direction.",
            "Monthly 'stages' count archived publications; an intermediate monthly vintage can be missing.",
            "The current observation's stage is inferred from the archive plus this lab's forward observations.",
            "Payroll and CPI revisions are not covered (no BLS vintages; CPI SA factors revise annually).",
            "Not a confidence interval: no model of the revision process, no claim of calibrated coverage beyond the "
            "out-of-sample check reported here.",
        ],
        inputs_sha256=_fp(store),
    )


def _fp(store: Store) -> str:
    import hashlib

    h = hashlib.sha256(METHOD.encode())
    for spec in SPECS:
        r = V.releases(store, spec.key)
        h.update(spec.key.encode())
        h.update(str(len(r)).encode() + (str(r["published_date"].max()).encode() if not r.empty else b""))
    return h.hexdigest()


def render_current(store: Store) -> list[str]:
    rows = current_ranges(store)
    if not rows:
        return ["No revision history available."]
    out = [
        "| Indicator | Period | Latest | Release stage | 80% historical revision range | 90% range | Past bias | "
        "Out-of-sample coverage (80%) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        cov = "n/a" if r["oos_coverage_80"] is None else f"{r['oos_coverage_80'] * 100:.0f}%"
        out.append(
            f"| {r['indicator']} | {r['period']} | {r['value']:.2f} | {r['release_stage']} | "
            f"{r['range80'][0]:.2f} to {r['range80'][1]:.2f} | {r['range90'][0]:.2f} to {r['range90'][1]:.2f} | "
            f"{r['historical_bias_mean']:+.2f} | {cov} |"
        )
    out.append(
        "\nRanges show how much estimates at the same release stage moved historically (BEA archive, to "
        "estimates ≥3 years old). They are not forecast confidence intervals."
    )
    return out
