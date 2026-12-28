"""Study A, partially point-in-time (methodology `historical-studies-pit-v1`).

Reruns the growth/employment divergence classification of Study A (`historical-studies-v1`) with real GDP growth as
first published, as published one and three years later, and as published today, using archived BEA vintages
(`release_vintages`). Payrolls and unemployment remain latest-vintage data (no payroll vintages are stored), so the
study is **partially** point-in-time. The original Study A artifacts are not modified.

Two threshold rules are reported:
- fixed: the original Study A thresholds (75th percentile of the GDP-minus-payroll gap and median GDP growth, full
  1971+ latest-vintage sample excluding 2020-21). Isolates the effect of data revisions on classification.
- real time: thresholds recomputed each quarter from the GDP vintage available when that quarter was first published
  (history up to the previous quarter). Payroll history in that computation is still latest-vintage.
NBER recession dates (used to exclude recession quarters, as in Study A) were announced with long lags; that
exclusion is ex post in both versions.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta

import numpy as np
import pandas as pd

from macro_lab import vintages as V
from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult
from macro_lab.research.studies import PANDEMIC
from macro_lab.store import Store

METHOD = "historical-studies-pit-v1"
MEASURES = ("first", "after_1y", "after_3y", "latest")
LABEL = {
    "first": "first published",
    "after_1y": "as published 1 year later",
    "after_3y": "as published 3 years later",
    "latest": "latest (today)",
}


def _yoy(v: pd.Series) -> pd.Series:
    v = v.sort_index()
    return (v / v.reindex(v.index - pd.DateOffset(months=12)).to_numpy() - 1) * 100


def gdp_yoy_vintages(store: Store) -> pd.DataFrame:
    """Per quarter first published in the archive: GDP y/y first published, 1y/3y later, latest; first pub date."""
    rel = V.releases(store, "GDP")
    if rel.empty:
        return pd.DataFrame()
    rel["period"] = pd.to_datetime(rel["period"])
    rel["published_date"] = pd.to_datetime(rel["published_date"])
    vint = {pub: _yoy(g.set_index("period")["value"]) for pub, g in rel.groupby("published_date")}
    pubs = sorted(vint)
    first_cover_end = rel.loc[rel["published_date"] == pubs[0], "period"].max()
    rows = []
    for period, g in rel.groupby("period"):
        if period <= first_cover_end:
            continue
        p0 = g["published_date"].min()
        rec = {"period": period, "first_published": p0}
        for name, days in (("first", 0), ("after_1y", 365), ("after_3y", 3 * 365)):
            cands = [p for p in pubs if p0 <= p <= p0 + timedelta(days=days)]
            rec[name] = vint[cands[-1]].get(period, np.nan) if cands else np.nan
            if days and pubs[-1] < p0 + timedelta(days=days):
                rec[name] = np.nan  # horizon not yet reached in the archive
        rows.append(rec)
    out = pd.DataFrame(rows).set_index("period")
    lat = T.frame(store, "GDP")
    out["latest"] = lat["yoy_pct"].reindex(out.index) if not lat.empty else np.nan
    return out


def _realtime_thresholds(store: Store, gv: pd.DataFrame, pay: pd.Series) -> pd.DataFrame:
    rows = []
    for period, r in gv.iterrows():
        vint = V.as_published_on(store, "GDP", r["first_published"].date())
        if vint.empty:
            continue
        v = vint.assign(period=pd.to_datetime(vint["period"])).set_index("period")["value"]
        g = _yoy(v)
        g = g[(g.index < period) & (g.index >= pd.Timestamp("1971-01-01"))]
        g = g[(g.index < PANDEMIC[0]) | (g.index > PANDEMIC[1])]
        gap = (g - pay.reindex(g.index)).dropna()
        rows.append({"period": period, "rt_gap_thr": gap.quantile(0.75), "rt_gdp_floor": g.median()})
    return pd.DataFrame(rows, columns=["period", "rt_gap_thr", "rt_gdp_floor"]).set_index("period")


def _outcomes(d: pd.DataFrame, mask: pd.Series) -> dict:
    a, b = d[mask], d[~mask]
    return {
        "n_divergence": int(mask.sum()),
        "n_other": int((~mask).sum()),
        "episodes": len(T.episodes(mask)),
        "next4q_payroll_yoy_div": a["fwd4_pay_yoy"].mean(),
        "next4q_payroll_yoy_other": b["fwd4_pay_yoy"].mean(),
        "next4q_unrate_chg_div": a["fwd4_unrate_chg"].mean(),
        "next4q_unrate_chg_other": b["fwd4_unrate_chg"].mean(),
        "recession_8q_div": a["recession_within_8q"].mean(),
        "recession_8q_other": b["recession_within_8q"].mean(),
    }


def study_growth_employment_pit(store: Store) -> StudyResult:
    st = Study(
        "growth-employment-divergence-pit",
        "Study A (partially point-in-time): growth/employment divergence with first-published GDP",
        "Do Study A's divergence episodes and their subsequent outcomes survive when real GDP growth is measured as "
        "first published rather than as revised today; how often do quarters change classification after revisions; "
        "does revised data exaggerate the apparent relationships; how much uncertainty belongs on a first assessment?",
        ("2003-Q4 (first quarter first published in the BEA archive)", "latest"),
        "mixed",
        METHOD,
        ("GDP", "PAYROLLS", "UNRATE"),
        analysis_kind="partial_point_in_time",
    )
    gv = gdp_yoy_vintages(store)
    if gv.empty:
        return StudyResult(
            st, summary="No GDP vintages stored.", limitations=["release_vintages has no GDP rows."]
        )
    pay = T.yoy(T.to_quarterly(T.frame(store, "PAYROLLS")["value"]), 4).dropna()
    ur = T.to_quarterly(T.frame(store, "UNRATE")["value"])
    gdp_latest_full = T.frame(store, "GDP")["yoy_pct"].dropna()
    rec = T.recession_quarters()

    # Original Study A thresholds (full sample, latest vintage, pandemic excluded)
    full = pd.concat({"gdp": gdp_latest_full, "pay": pay}, axis=1).dropna()
    full = full[(full.index < PANDEMIC[0]) | (full.index > PANDEMIC[1])]
    gap_thr, gdp_floor = float((full["gdp"] - full["pay"]).quantile(0.75)), float(full["gdp"].median())

    d = gv.join(pd.DataFrame({"pay_yoy": pay, "unrate": ur}), how="inner")
    d = d[(d.index < PANDEMIC[0]) | (d.index > PANDEMIC[1])]
    d = d[~d.index.isin(rec)]
    d = d.dropna(subset=["first", "pay_yoy"])
    pay_all = pd.Series(pay)
    ur_all = pd.Series(ur)
    d["fwd4_pay_yoy"] = pay_all.shift(-4).reindex(d.index)
    d["fwd4_unrate_chg"] = (ur_all.shift(-4) - ur_all).reindex(d.index)
    d["recession_within_8q"] = [bool(any((rec > t) & (rec <= t + pd.DateOffset(months=24)))) for t in d.index]
    rt = _realtime_thresholds(store, gv.loc[d.index], pay_all)
    d = d.join(rt)

    masks = {}
    for m in MEASURES:
        gap = d[m] - d["pay_yoy"]
        d[f"gap_{m}"] = gap
        masks[("fixed", m)] = (gap >= gap_thr) & (d[m] >= gdp_floor) & d[m].notna()
        masks[("real_time", m)] = (gap >= d["rt_gap_thr"]) & (d[m] >= d["rt_gdp_floor"]) & d[m].notna()

    # Classification agreement
    agree_rows = []
    for rule in ("fixed", "real_time"):
        base = masks[(rule, "first")]
        for m in MEASURES[1:]:
            ok = d[m].notna()
            a, b = base[ok], masks[(rule, m)][ok]
            agree_rows.append(
                {
                    "threshold_rule": rule,
                    "first_published_vs": LABEL[m],
                    "quarters_compared": int(ok.sum()),
                    "divergence_first": int(a.sum()),
                    "divergence_compared": int(b.sum()),
                    "changed_classification": int((a != b).sum()),
                    "share_changed": float((a != b).mean()),
                    "lost_after_revision": int((a & ~b).sum()),
                    "gained_after_revision": int((~a & b).sum()),
                }
            )
    agree = pd.DataFrame(agree_rows)

    # Outcomes by measure (outcomes use latest-vintage payrolls/unemployment and ex post NBER dates)
    out_rows = []
    full_d = pd.concat({"gdp": gdp_latest_full, "pay_yoy": pay, "unrate": ur}, axis=1).dropna()
    full_d = full_d[(full_d.index < PANDEMIC[0]) | (full_d.index > PANDEMIC[1])]
    in_rec = full_d.index.isin(rec)
    full_d["fwd4_pay_yoy"] = pay_all.shift(-4).reindex(full_d.index)
    full_d["fwd4_unrate_chg"] = (ur_all.shift(-4) - ur_all).reindex(full_d.index)
    full_d["recession_within_8q"] = [
        bool(any((rec > t) & (rec <= t + pd.DateOffset(months=24)))) for t in full_d.index
    ]
    fm = ((full_d["gdp"] - full_d["pay_yoy"]) >= gap_thr) & (full_d["gdp"] >= gdp_floor) & ~in_rec
    out_rows.append(
        {
            "sample": "1971+, other quarters incl. recessions (Study A as published)",
            "gdp_measure": "latest",
            "threshold_rule": "fixed",
            **_outcomes(full_d, fm),
        }
    )
    nr = full_d[~in_rec]
    out_rows.append(
        {
            "sample": "1971+ (Study A window)",
            "gdp_measure": "latest",
            "threshold_rule": "fixed",
            **_outcomes(nr, fm[~in_rec]),
        }
    )
    for rule in ("fixed", "real_time"):
        for m in MEASURES:
            ok = d[m].notna()
            out_rows.append(
                {
                    "sample": "2003-Q4+ archive window",
                    "gdp_measure": LABEL[m],
                    "threshold_rule": rule,
                    **_outcomes(d[ok], masks[(rule, m)][ok]),
                }
            )
    outc = pd.DataFrame(out_rows)
    for k in ("next4q_payroll_yoy", "next4q_unrate_chg", "recession_8q"):
        outc[f"{k}_diff"] = outc[f"{k}_div"] - outc[f"{k}_other"]

    # Strength of the gap→outcome relationship by measure (same quarters)
    common = d.dropna(subset=["first", "latest", "fwd4_unrate_chg", "fwd4_pay_yoy"])
    rel_rows = []
    for m in ("first", "latest"):
        g = common[m] - common["pay_yoy"]
        rel_rows.append(
            {
                "gdp_measure": LABEL[m],
                "n": len(common),
                "corr_gap_next4q_unrate_chg": g.corr(common["fwd4_unrate_chg"]),
                "corr_gap_next4q_payroll_yoy": g.corr(common["fwd4_pay_yoy"]),
                "gap_mean": g.mean(),
                "gap_std": g.std(),
            }
        )
    relt = pd.DataFrame(rel_rows)

    # Revisions of the gap (first → latest) and current assessment uncertainty
    rev = (d["latest"] - d["first"]).dropna()
    margin = (d["gap_first"] - gap_thr).dropna()
    near = margin.abs() <= rev.abs().quantile(0.8)
    last = d.index.max()
    cur = gv.iloc[-1]
    cur_gap_first = cur["first"] - pay.get(gv.index[-1], np.nan)
    cur_gap_latest = cur["latest"] - pay.get(gv.index[-1], np.nan)
    # both conditions rise with a GDP revision: the quarter qualifies once GDP clears the larger requirement
    need = max(gap_thr - cur_gap_latest, gdp_floor - cur["latest"])
    hist_freq = float((rev >= need).mean()) if need > 0 else float((rev <= need).mean())

    fx = agree[(agree["threshold_rule"] == "fixed") & (agree["first_published_vs"] == LABEL["latest"])].iloc[
        0
    ]
    rtx = agree[
        (agree["threshold_rule"] == "real_time") & (agree["first_published_vs"] == LABEL["latest"])
    ].iloc[0]
    o = outc.set_index(["sample", "gdp_measure", "threshold_rule"])
    of = o.loc[("2003-Q4+ archive window", LABEL["first"], "fixed")]
    ol = o.loc[("2003-Q4+ archive window", LABEL["latest"], "fixed")]
    orf = o.loc[("2003-Q4+ archive window", LABEL["first"], "real_time")]
    o71 = o.loc[("1971+ (Study A window)", "latest", "fixed")]
    o71p = o.loc[("1971+, other quarters incl. recessions (Study A as published)", "latest", "fixed")]
    rf, rl = relt.iloc[0], relt.iloc[1]

    def pp(x: float) -> str:
        return "n/a" if pd.isna(x) else f"{x:+.2f}pp"

    findings = [
        Finding(
            f"Classification changes after revision: with Study A's fixed thresholds, {int(fx['changed_classification'])}"
            f" of {int(fx['quarters_compared'])} quarters ({fx['share_changed'] * 100:.0f}%) are classified differently "
            f"using first-published vs today's GDP growth ({int(fx['lost_after_revision'])} divergence quarters lost, "
            f"{int(fx['gained_after_revision'])} gained); with real-time thresholds "
            f"{int(rtx['changed_classification'])} ({rtx['share_changed'] * 100:.0f}%).",
            ["table:classification_agreement"],
            "descriptive",
        ),
        Finding(
            f"Comparison group matters more than revisions: Study A compared divergence quarters with all other "
            f"quarters including recessions (payroll growth next 4 quarters {pp(o71p['next4q_payroll_yoy_diff'])}, "
            f"recession within 8 quarters {o71p['recession_8q_diff'] * 100:+.0f} points). Excluding recession quarters "
            f"from the comparison group as well (like with like) shrinks this to "
            f"{pp(o71['next4q_payroll_yoy_diff'])} and {o71['recession_8q_diff'] * 100:+.0f} points: much of the "
            "published contrast came from comparing expansions with recessions.",
            ["table:outcomes"],
            "descriptive",
        ),
        Finding(
            f"Study A on like-for-like comparison (1971+, latest data): payroll growth over the next 4 quarters "
            f"{pp(o71['next4q_payroll_yoy_diff'])} and recession-within-8-quarters share "
            f"{o71['recession_8q_diff'] * 100:+.0f} points for divergence vs other quarters (n = "
            f"{int(o71['n_divergence'])} vs {int(o71['n_other'])}). In the 2003-Q4+ archive window: first-published GDP "
            f"{pp(of['next4q_payroll_yoy_diff'])} / {of['recession_8q_diff'] * 100:+.0f} points (n = "
            f"{int(of['n_divergence'])}); today's GDP {pp(ol['next4q_payroll_yoy_diff'])} / "
            f"{ol['recession_8q_diff'] * 100:+.0f} points (n = {int(ol['n_divergence'])}); first-published GDP with "
            f"real-time thresholds {pp(orf['next4q_payroll_yoy_diff'])} / {orf['recession_8q_diff'] * 100:+.0f} points "
            f"(n = {int(orf['n_divergence'])}).",
            ["table:outcomes"],
            "descriptive",
        ),
        Finding(
            f"Revised vs first-published data, same {int(rf['n'])} quarters: correlation of the gap with the next-4-"
            f"quarter unemployment change {rf['corr_gap_next4q_unrate_chg']:+.2f} (first published) vs "
            f"{rl['corr_gap_next4q_unrate_chg']:+.2f} (today's data); with next-4-quarter payroll growth "
            f"{rf['corr_gap_next4q_payroll_yoy']:+.2f} vs {rl['corr_gap_next4q_payroll_yoy']:+.2f}. "
            + (
                "Revised data show the stronger relationship, consistent with revisions exaggerating it."
                if abs(rl["corr_gap_next4q_unrate_chg"]) > abs(rf["corr_gap_next4q_unrate_chg"])
                else "Revised data do not show a stronger relationship here."
            ),
            ["table:relationship_strength"],
            "statistical",
        ),
        Finding(
            f"Uncertainty of an initial assessment: first-to-latest revisions of GDP y/y in this window had mean "
            f"{rev.mean():+.2f}pp and mean absolute {rev.abs().mean():.2f}pp (n = {len(rev)}). {int(near.sum())} of "
            f"{len(margin)} quarters ({near.mean() * 100:.0f}%) had a first-published gap within the 80th-percentile "
            "absolute revision of the threshold, i.e. close enough that a typical-sized revision could flip them.",
            ["table:classification_agreement"],
            "descriptive",
        ),
        Finding(
            f"Current quarter {T.fmt_period(gv.index[-1])}: GDP y/y {cur['first']:.2f}% as first published, "
            f"{cur['latest']:.2f}% today; gap vs payrolls {cur_gap_latest:.2f}pp (threshold {gap_thr:.2f}pp), GDP "
            f"growth vs floor {gdp_floor:.2f}%. A GDP revision of {need:+.2f}pp would make it a divergence quarter; {hist_freq * 100:.0f}% of past first-to-"
            "latest revisions were at least that large in that direction (a historical frequency, not a probability).",
            ["table:current"],
            "descriptive",
        ),
    ]
    cur_tbl = pd.DataFrame(
        [
            {
                "quarter": T.fmt_period(gv.index[-1]),
                "gdp_yoy_first": cur["first"],
                "gdp_yoy_latest": cur["latest"],
                "payroll_yoy_latest": pay.get(gv.index[-1], np.nan),
                "gap_first": cur_gap_first,
                "gap_latest": cur_gap_latest,
                "fixed_gap_threshold": gap_thr,
                "fixed_gdp_floor": gdp_floor,
                "revision_needed_to_cross": need,
                "share_past_revisions_that_large": hist_freq,
            }
        ]
    )
    qtbl = d[["first_published", "first", "after_1y", "after_3y", "latest", "pay_yoy", "rt_gap_thr"]].copy()
    for m in MEASURES:
        qtbl[f"div_{m}"] = masks[("fixed", m)]
    qtbl = qtbl[qtbl[[f"div_{m}" for m in MEASURES]].any(axis=1)]
    qtbl.index = [T.fmt_period(i) for i in qtbl.index]
    return StudyResult(
        st,
        summary=" ".join(f.text for f in findings[:3]),
        findings=findings,
        tables={
            "classification_agreement": agree,
            "outcomes": outc,
            "relationship_strength": relt,
            "current": cur_tbl,
            "divergence_quarters": qtbl.reset_index(names="quarter"),
        },
        table_notes={
            "classification_agreement": "Same quarters compared under each GDP measure. Quarters whose 1y/3y horizon "
            "is not yet in the archive are excluded from that comparison.",
            "outcomes": "Outcomes: payroll growth and unemployment change over the next 4 quarters (latest-vintage "
            "data) and share followed by an NBER recession within 8 quarters. _diff = divergence minus "
            "other quarters. Recession and 2020-21 quarters excluded.",
            "relationship_strength": "Pearson correlations over identical quarters; overlapping 4-quarter outcomes "
            "make effective sample sizes much smaller than n.",
            "current": "Fixed thresholds are Study A's (1971+, latest data).",
            "divergence_quarters": "Quarters classified as divergence under at least one GDP measure (fixed "
            "thresholds).",
        },
        sample={
            "quarters (2003-Q4+ archive window, excl. recessions & 2020-21)": len(d),
            "fixed gap threshold (pp)": round(gap_thr, 2),
            "fixed GDP floor (%)": round(gdp_floor, 2),
            "latest quarter": T.fmt_period(last),
        },
        sensitivity=[
            "Fixed (Study A) vs real-time thresholds reported side by side; horizons 1y/3y after first "
            "publication."
        ],
        limitations=[
            "Partially point-in-time: payroll employment and the unemployment rate are latest-vintage; payroll "
            "benchmark revisions (often several hundred thousand jobs) are not reflected. BLS does not offer "
            "machine-readable payroll vintages to this lab (bls.gov blocks automated clients; cesvin files are "
            "manual downloads).",
            "The archive starts in 2003; the 2003-Q4+ window contains one recession plus the pandemic, so outcome "
            "comparisons rest on few independent episodes.",
            "NBER recession dates are known only ex post; excluding recession quarters uses information unavailable "
            "at the time.",
            "Overlapping 4-quarter outcomes; no significance tests are claimed.",
            "Descriptive: no predictive claim is made for the divergence classification.",
        ],
        next_steps=["Add payroll vintages (manual BLS cesvin import) to make the study fully point-in-time."],
        inputs_sha256=_fingerprint(store),
    )


def _fingerprint(store: Store) -> str:
    h = hashlib.sha256(METHOD.encode())
    r = V.releases(store, "GDP")
    h.update(f"{len(r)}|{r['published_date'].max() if not r.empty else ''}".encode())
    for k in ("PAYROLLS", "UNRATE", "GDP"):
        s = store.series(k)
        h.update(f"{k}|{len(s)}|{s['value'].sum() if not s.empty else 0:.6f}".encode())
    return h.hexdigest()
