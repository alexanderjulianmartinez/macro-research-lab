"""Revision study (methodology `revision-study-v1`): first-published vs later estimates from BEA archive vintages.

Uses `release_vintages` only (true archived releases with the sheet's own "Data published" date). Growth rates for
monthly series are computed WITHIN one vintage (never mixing vintages), so a "first-published y/y rate" is the rate
a reader could have computed on the day that period first appeared. Descriptive only; no predictive claims.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from macro_lab import vintages as V
from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult
from macro_lab.store import Store

METHOD = "revision-study-v1"


def _revisions(tbl: pd.DataFrame) -> pd.DataFrame:
    t = tbl[tbl["complete_history"]].copy()
    for a in ("second", "third", "latest"):
        t[f"{a}_minus_first"] = t[a] - t["first"]
    return t


def _dist(s: pd.Series) -> dict:
    s = s.dropna()
    if s.empty:
        return {"n": 0}
    return {
        "n": len(s),
        "mean": s.mean(),
        "mean_abs": s.abs().mean(),
        "std": s.std(),
        "p10": s.quantile(0.1),
        "p90": s.quantile(0.9),
        "share_up": (s > 0).mean(),
        "share_down": (s < 0).mean(),
    }


def _within_vintage_change(rel: pd.DataFrame, lag: int, freq: str) -> pd.DataFrame:
    """For each period: change vs `lag` periods earlier computed inside the first and the latest archived vintage."""
    if rel.empty:
        return pd.DataFrame()
    by_pub = {pub: g.set_index("period")["value"] for pub, g in rel.groupby("published_date")}
    first_vintage = rel["published_date"].min()
    first_cover_end = rel.loc[rel["published_date"] == first_vintage, "period"].max()
    off = pd.DateOffset(months=lag if freq == "M" else 3 * lag)
    rows = []
    for period, g in rel.groupby("period"):
        if period <= first_cover_end:  # first appearance predates the archive: not a first release
            continue
        g = g.sort_values("published_date")
        prev = (pd.Timestamp(period) - off).date()
        out = {"period": period}
        for name, pub in (("first", g["published_date"].iloc[0]), ("latest", g["published_date"].iloc[-1])):
            v = by_pub[pub]
            out[name] = (v[period] / v[prev] - 1) * 100 if prev in v.index and v[prev] else np.nan
        out["n_releases"] = len(g)
        rows.append(out)
    df = pd.DataFrame(rows)
    df["latest_minus_first"] = df["latest"] - df["first"]
    return df


AGES = [
    ("1st release", None, 0),
    ("2nd release", None, 1),
    ("3rd release", None, 2),
    ("1 year", 365, None),
    ("2 years", 730, None),
    ("3 years", 1095, None),
    ("5 years", 1826, None),
]


def _stabilization(rel: pd.DataFrame, min_maturity_days: int = 1826) -> pd.DataFrame:
    """Mean absolute distance from the latest archived value by age of the estimate.

    Uses only periods whose latest archived estimate is at least `min_maturity_days` after first publication (so
    'latest' is mature). Age by release count, or by elapsed time (value in the latest vintage published within
    that many days of the first publication)."""
    per = []
    for period, g in rel.groupby("period"):
        g = g.sort_values("published_date")
        pubs = pd.to_datetime(g["published_date"]).to_numpy()
        vals = g["value"].to_numpy()
        if (pubs[-1] - pubs[0]) < np.timedelta64(min_maturity_days, "D"):
            continue
        rec = {"period": period}
        for name, days, idx in AGES:
            if idx is not None:
                rec[name] = abs(vals[idx] - vals[-1]) if len(vals) > idx else np.nan
            else:
                k = np.searchsorted(pubs, pubs[0] + np.timedelta64(days, "D"), side="right") - 1
                rec[name] = abs(vals[k] - vals[-1])
        per.append(rec)
    df = pd.DataFrame(per)
    if df.empty:
        return df
    return pd.DataFrame(
        [
            {
                "age_of_estimate": name,
                "periods": int(df[name].notna().sum()),
                "mean_abs_gap_to_latest_pp": df[name].mean(),
                "share_within_0.3pp": (df[name].dropna() <= 0.3).mean(),
            }
            for name, _, _ in AGES
        ]
    )


def _stab_text(t: pd.DataFrame) -> str:
    if t.empty:
        return "Stabilization: too few mature quarters."
    v = t.set_index("age_of_estimate")["mean_abs_gap_to_latest_pp"]
    n = int(t.set_index("age_of_estimate").at["1st release", "periods"])
    return (
        f"Stabilization ({n} mature quarters): mean absolute gap to the latest archived estimate {v['1st release']:.2f}pp "
        f"at first release, {v['3rd release']:.2f}pp at the third, {v['1 year']:.2f}pp after 1 year, "
        f"{v['3 years']:.2f}pp after 3 years and {v['5 years']:.2f}pp after 5 years: annual and comprehensive updates "
        "keep moving estimates long after the third release."
    )


def _band(x: float) -> str:
    return "contraction (<0%)" if x < 0 else "below 2%" if x < 2 else "2% or more"


def study_revisions(store: Store) -> StudyResult:
    keys = ("GDP_GROWTH_SAAR_PUBLISHED", "PCE_CORE", "PCE_PRICE", "PCE_REAL", "DPI_REAL", "SAVING_RATE")
    st = Study(
        "gdp-pce-revisions",
        "Revision study: how much do GDP and PCE estimates change after first release?",
        "How large and in which direction are revisions to real GDP growth and to monthly PCE inflation, "
        "spending, income and saving; are GDP revisions larger near business-cycle turning points; how often "
        "does the first estimate put growth in a different band than the latest; how many releases until "
        "estimates stabilize?",
        ("BEA archive", "latest archived"),
        "mixed",
        METHOD,
        keys,
        analysis_kind="point_in_time",
    )
    summ = V.summary(store)
    if summ.empty:
        return StudyResult(
            st,
            summary="No archived vintages are stored; load them with `macro vintages --load`.",
            limitations=["release_vintages is empty."],
        )
    # ---- GDP growth (published percent change, SAAR): no rebasing needed
    g_tbl = V.release_table(store, V.GROWTH_KEY)
    g = _revisions(g_tbl)
    g["period"] = pd.to_datetime(g["period"])
    dist_rows = [
        {"comparison": f"{a} − first", **_dist(g[f"{a}_minus_first"])} for a in ("second", "third", "latest")
    ]
    dist = pd.DataFrame(dist_rows)
    # turning points: quarters within 2 quarters of an NBER peak or trough
    tp = set()
    for a, b in T.NBER_RECESSIONS_Q:
        for d in (pd.Timestamp(a), pd.Timestamp(b)):
            tp |= {d + pd.DateOffset(months=3 * k) for k in range(-2, 3)}
    rec_q = set(T.recession_quarters())
    g["near_turning_point"] = g["period"].isin(tp)
    g["in_recession"] = g["period"].isin(rec_q)
    tp_tbl = pd.DataFrame(
        [
            {"group": name, **_dist(sub["latest_minus_first"])}
            for name, sub in (
                ("within 2 quarters of an NBER peak/trough", g[g["near_turning_point"]]),
                ("other quarters", g[~g["near_turning_point"]]),
                ("NBER recession quarters", g[g["in_recession"]]),
            )
        ]
    )
    g["first_band"] = g["first"].map(_band)
    g["latest_band"] = g["latest"].map(_band)
    band_change = (g["first_band"] != g["latest_band"]).mean() if len(g) else np.nan
    sign_change = ((np.sign(g["first"]) != np.sign(g["latest"])) & g["latest"].notna()).sum()
    corr = g[["first", "latest_minus_first"]].corr().iloc[0, 1] if len(g) > 3 else np.nan
    rel_g = V.releases(store, V.GROWTH_KEY)
    rel_g = rel_g[rel_g["period"].isin(set(g["period"].dt.date))]
    stab_tbl = _stabilization(rel_g)
    # ---- monthly series: within-vintage growth rates
    rel_rows, rel_notes = [], []
    for key, lag, label, _kind in (
        ("PCE_CORE", 12, "core PCE inflation y/y", "rate"),
        ("PCE_PRICE", 12, "headline PCE inflation y/y", "rate"),
        ("PCE_REAL", 1, "real PCE m/m", "growth"),
        ("DPI_REAL", 1, "real DPI m/m", "growth"),
    ):
        rel = V.releases(store, key)
        if rel.empty:
            rel_notes.append(f"{key}: no archived vintages")
            continue
        ch = _within_vintage_change(rel, lag, "M")
        ch = ch[ch["n_releases"] >= 2]
        d = _dist(ch["latest_minus_first"])
        rel_rows.append(
            {
                "measure": label,
                "series": key,
                "periods": d.get("n", 0),
                "from": str(ch["period"].min()) if len(ch) else "",
                "mean_rev_pp": d.get("mean"),
                "mean_abs_rev_pp": d.get("mean_abs"),
                "p10": d.get("p10"),
                "p90": d.get("p90"),
                "share_up": d.get("share_up"),
                "first_print_sd": ch["first"].std(),
                "noise_to_signal": (d.get("mean_abs") or np.nan) / ch["first"].std()
                if len(ch) > 2 and ch["first"].std()
                else np.nan,
            }
        )
    sr_tbl = V.release_table(store, "SAVING_RATE")
    if not sr_tbl.empty:
        s = _revisions(sr_tbl)
        d = _dist(s["latest_minus_first"])
        rel_rows.append(
            {
                "measure": "personal saving rate (level, pp)",
                "series": "SAVING_RATE",
                "periods": d.get("n", 0),
                "from": str(s["period"].min()) if len(s) else "",
                "mean_rev_pp": d.get("mean"),
                "mean_abs_rev_pp": d.get("mean_abs"),
                "p10": d.get("p10"),
                "p90": d.get("p90"),
                "share_up": d.get("share_up"),
                "first_print_sd": s["first"].std(),
                "noise_to_signal": (d.get("mean_abs") or np.nan) / s["first"].std()
                if s["first"].std()
                else np.nan,
            }
        )
    gd = dist.set_index("comparison")
    rows = [
        {
            "measure": "real GDP growth q/q SAAR (published)",
            "series": V.GROWTH_KEY,
            "periods": int(gd.at["latest − first", "n"]),
            "from": str(g["period"].min().date()) if len(g) else "",
            "mean_rev_pp": gd.at["latest − first", "mean"],
            "mean_abs_rev_pp": gd.at["latest − first", "mean_abs"],
            "p10": gd.at["latest − first", "p10"],
            "p90": gd.at["latest − first", "p90"],
            "share_up": gd.at["latest − first", "share_up"],
            "first_print_sd": g["first"].std(),
            "noise_to_signal": gd.at["latest − first", "mean_abs"] / g["first"].std(),
        }
    ]
    reliability = pd.DataFrame(rows + rel_rows)
    tpv = tp_tbl.set_index("group")
    findings = [
        Finding(
            f"Real GDP growth (SAAR) for {int(gd.at['latest − first', 'n'])} quarters first published since "
            f"{g['period'].min().date() if len(g) else 'n/a'}: the latest archived estimate differs from the first by "
            f"{gd.at['latest − first', 'mean_abs']:.2f}pp on average (absolute), mean {gd.at['latest − first', 'mean']:+.2f}pp; "
            f"80% of revisions lie between {gd.at['latest − first', 'p10']:+.2f} and {gd.at['latest − first', 'p90']:+.2f}pp. "
            f"Second − first: mean absolute {gd.at['second − first', 'mean_abs']:.2f}pp; third − first: "
            f"{gd.at['third − first', 'mean_abs']:.2f}pp.",
            ["table:gdp_revision_distribution"],
            "statistical",
        ),
        Finding(
            f"Near business-cycle turning points (within 2 quarters of an NBER peak or trough, n = "
            f"{int(tpv.at['within 2 quarters of an NBER peak/trough', 'n'])}) the mean absolute revision was "
            f"{tpv.at['within 2 quarters of an NBER peak/trough', 'mean_abs']:.2f}pp vs "
            f"{tpv.at['other quarters', 'mean_abs']:.2f}pp in other quarters (n = {int(tpv.at['other quarters', 'n'])}); "
            f"mean signed revision {tpv.at['within 2 quarters of an NBER peak/trough', 'mean']:+.2f}pp vs "
            f"{tpv.at['other quarters', 'mean']:+.2f}pp. Few turning points are covered, so this is indicative only.",
            ["table:turning_points"],
            "statistical",
        ),
        Finding(
            f"The first estimate put growth in a different band (contraction / below 2% / 2% or more) than the "
            f"latest archived estimate in {band_change * 100:.0f}% of quarters; the sign of growth changed in "
            f"{int(sign_change)} quarter(s). Correlation between the first estimate and its later revision: {corr:+.2f}.",
            ["table:gdp_quarters"],
        ),
        Finding(_stab_text(stab_tbl), ["table:stabilization"]),
    ]
    for r in rel_rows:
        if r["periods"]:
            findings.append(
                Finding(
                    f"{r['measure']}: mean absolute revision first → latest archived "
                    f"{r['mean_abs_rev_pp']:.2f}pp over {r['periods']} months (from {r['from']}); "
                    f"mean {r['mean_rev_pp']:+.2f}pp; revision size relative to the variability of first "
                    f"prints {r['noise_to_signal']:.2f}.",
                    ["table:reliability"],
                    "statistical",
                )
            )
    cov = summ.copy()
    for c in ("first_published", "last_published", "first_period", "last_period"):
        cov[c] = cov[c].astype(str)
    gq = g[
        [
            "period",
            "first",
            "first_published",
            "second",
            "third",
            "latest",
            "latest_published",
            "n_releases",
            "latest_minus_first",
            "first_band",
            "latest_band",
            "near_turning_point",
        ]
    ].copy()
    gq["period"] = gq["period"].map(T.fmt_period)
    return StudyResult(
        st,
        summary=findings[0].text + " " + findings[2].text,
        findings=findings,
        tables={
            "coverage": cov,
            "gdp_revision_distribution": dist,
            "turning_points": tp_tbl,
            "reliability": reliability,
            "stabilization": stab_tbl,
            "gdp_quarters": gq.sort_values("period", ascending=False),
        },
        table_notes={
            "coverage": "Archived publications per series (BEA Data Archive). 'n_publications' counts distinct "
            "'Data published' dates.",
            "reliability": "Monthly growth rates are computed within each vintage. noise_to_signal = mean absolute "
            "revision / standard deviation of first prints (lower = first prints more reliable).",
            "gdp_quarters": "Only quarters whose first release is in the archive ('complete history').",
        },
        sample={
            "GDP quarters with full release history": len(g),
            "archive publications (GDP growth)": int(
                summ.set_index("series_key").at[V.GROWTH_KEY, "n_publications"]
            )
            if V.GROWTH_KEY in set(summ["series_key"])
            else 0,
            "latest archived publication": str(summ["last_published"].max()),
        },
        sensitivity=[
            "Stabilization uses quarters whose latest archived estimate is at least 5 years after first publication; "
            "with a 3-year cut-off: " + _stab_text(_stabilization(rel_g, 1095)),
            "Turning-point window ±2 quarters; NBER dates are themselves chosen with hindsight.",
        ],
        limitations=[
            "'Latest' means latest archived release (the archive lags BEA's current release by about a month), not "
            "necessarily today's estimate.",
            "Archive coverage starts with releases from September 2002; earlier first estimates are not covered, so "
            "most recessions (all before 2001) are outside the sample.",
            "Monthly PIO vintages: the archive appears to snapshot about one release per month; some intermediate "
            "monthly vintages may be missing, so 'second' for monthly series can skip a publication.",
            "Comprehensive updates change definitions (e.g. 2013 R&D capitalization); revisions include such "
            "definitional changes, not only new source data.",
            "BLS payroll vintages are NOT included: bls.gov refuses automated clients and scraping workarounds are "
            "not used; payroll revisions are only observed forward from 2026-12 in this lab.",
            "Descriptive statistics on one archive; no claim that revision patterns predict future revisions.",
            *rel_notes,
        ],
        next_steps=[
            "Add BLS payroll vintages if the user supplies the official cesvin file manually.",
            "Repeat Study A with first-published GDP (real-time episodes).",
        ],
        inputs_sha256=_fingerprint(store, keys),
    )


def _fingerprint(store: Store, keys) -> str:
    import hashlib

    h = hashlib.sha256(METHOD.encode())
    for k in keys:
        r = V.releases(store, k)
        h.update(k.encode())
        h.update(
            r[["period", "published_date", "value"]].to_csv(index=False).encode() if not r.empty else b""
        )
    return h.hexdigest()


def first_release_snapshot(store: Store, key: str, on: date) -> pd.DataFrame:
    """Convenience for notebooks: the series as published on `on` (whole-vintage view)."""
    return V.as_published_on(store, key, on)
