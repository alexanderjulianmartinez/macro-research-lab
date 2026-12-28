"""Daily briefing and weekly conditions report.

Both are written under research/reports/{daily,weekly}/ with a UTC timestamp in the filename, never overwritten,
and registered in the `reports` table with a content hash. They only describe stored observations.

Material-change rules (documented in docs/methodology.md):
- A new reference period is listed for every indicator. It is flagged material when its key measure differs from the
  previous period's by at least MATERIAL[profile], or when the policy rate changes.
- Daily yields: material when the 1-day change is >= 10bp or the 1-week change is >= 20bp.
- Revisions: listed with old and new values; material when the change in level is >= REVISION_PCT of the old level
  (or >= the material threshold for rate/ratio series).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from macro_lab import config
from macro_lab import hypotheses as H
from macro_lab import release_calendar as cal
from macro_lab import tensions as T
from macro_lab.assessment import METHODOLOGY_VERSION, Ctx, assess, context, fmt
from macro_lab.registry import ATTRIBUTION, BY_KEY, Frequency, Profile
from macro_lab.report import DISCLAIMER, bullets, rel, render_section, write_unique
from macro_lab.store import Store, utcnow
from macro_lab.transforms import period_label

ET = ZoneInfo("America/New_York")
KEY_MEASURE = {
    Profile.PRICE_INDEX: ("yoy_pct", "%"),
    Profile.LEVEL_M: ("yoy_pct", "%"),
    Profile.LEVEL_Q: ("qoq_saar_pct", "%"),
    Profile.EMPLOYMENT_COUNT: ("mom_chg", "k"),
    Profile.ACTIVITY_COUNT: ("yoy_pct", "%"),
    Profile.WAGE: ("yoy_pct", "%"),
    Profile.RATE: ("value", "%"),
    Profile.RATIO: ("value", ""),
    Profile.RATIO_Q: ("value", ""),
    Profile.CONTRIBUTION_Q: ("value", "pp"),
    Profile.YIELD_DAILY: ("value", "%"),
    Profile.POLICY_RATE: ("value", "%"),
    Profile.WEEKLY_COUNT: ("yoy_pct", "%"),
    Profile.WEEKLY_BALANCE: ("chg_4w", "$bn"),
    Profile.INDEX_DAILY: ("value", ""),
    Profile.FX_DAILY: ("value", ""),
}
MATERIAL = {
    Profile.PRICE_INDEX: 0.2,
    Profile.LEVEL_M: 0.5,
    Profile.LEVEL_Q: 1.0,
    Profile.EMPLOYMENT_COUNT: 100.0,
    Profile.ACTIVITY_COUNT: 3.0,
    Profile.WAGE: 0.3,
    Profile.RATE: 0.2,
    Profile.RATIO: 0.3,
    Profile.RATIO_Q: 5.0,
    Profile.CONTRIBUTION_Q: 0.75,
    Profile.WEEKLY_COUNT: 5.0,
    Profile.WEEKLY_BALANCE: 100_000.0,
    Profile.POLICY_RATE: 0.0,
}
YIELD_1D_BP, YIELD_1W_BP, REVISION_PCT = 10.0, 20.0, 0.25
RATE_KEYS = ["FFR_UPPER", "EFFR", "SOFR", "UST3M", "UST2Y", "UST5Y", "UST10Y", "TIPS10Y", "MORTGAGE30"]


def _fmt_measure(v: float | None, unit: str) -> str:
    if unit == "$bn":
        return fmt(v, "$bn")
    if unit == "":
        return fmt(v, "n", 2)
    return fmt(v, unit, 2 if unit == "%" else 1)


def new_observations(store: Store, c: Ctx, since: datetime) -> tuple[list[str], list[str], list[str]]:
    """(new-period lines, material-change lines, revision lines) for rows first observed since `since`."""
    obs = store.observed_since(since)
    new_lines, material, revisions = [], [], []
    if obs.empty:
        return new_lines, material, revisions
    for key, grp in obs.groupby("series_key", sort=True):
        ind = BY_KEY.get(key)
        if ind is None:
            continue
        t = c.t[key]
        col, unit = KEY_MEASURE.get(ind.profile, ("value", ""))  # a new profile must not break the briefing
        for _, r in grp[grp["change_kind"] == "new"].iterrows():
            ts = pd.Timestamp(r["period"])
            if ts not in t.index:
                continue
            cur = t.at[ts, col] if col in t else None
            pos = t.index.get_loc(ts)
            prev = t[col].iloc[pos - 1] if pos > 0 and col in t else None
            cur = None if cur is None or pd.isna(cur) else float(cur)
            prev = None if prev is None or pd.isna(prev) else float(prev)
            line = f"{ind.name} ({key}) {period_label(ind, ts)}: {col} {_fmt_measure(cur, unit)} (prior {_fmt_measure(prev, unit)})"
            if ind.frequency in (Frequency.DAILY,):
                continue  # daily series are summarized in the rates table, not listed per day
            new_lines.append(line + ".")
            thr = MATERIAL.get(ind.profile)
            if thr is not None and cur is not None and prev is not None and abs(cur - prev) > thr:
                material.append(f"{line}: change {cur - prev:+.2f} exceeds the {thr:g} rule.")
        for _, r in grp[grp["change_kind"] == "revision"].iterrows():
            old, new = r["previous_value"], r["value"]
            ts = pd.Timestamp(r["period"])
            text = f"{key} {period_label(ind, ts)} revised {old if old is not None else 'n/a'} -> {new if new is not None else 'n/a'}"
            revisions.append(text + f" (seen {r['observed_at']:%Y-%m-%d %H:%M} UTC).")
            if old is not None and new is not None and not pd.isna(old) and not pd.isna(new):
                big = (
                    abs(new - old) >= MATERIAL.get(ind.profile, 0.2)
                    if ind.profile in (Profile.RATE, Profile.RATIO)
                    else old != 0 and abs(new / old - 1) * 100 >= REVISION_PCT
                )
                if big:
                    material.append(f"Revision: {text}.")
    return new_lines, material, revisions


def rates_table(c: Ctx) -> tuple[list[str], list[str]]:
    rows = ["| Rate | Latest | Date | 1-day | 1-week | 1-month |", "|---|---|---|---|---|---|"]
    material = []
    for k in RATE_KEYS:
        if not c.ok(k):
            continue
        s = c.t[k]["value"].dropna()
        if k.startswith("FFR"):
            s = s[s.diff() != 0] if len(s) > 1 else s
        last_ts, last = s.index[-1], float(s.iloc[-1])

        def chg(
            days: int, s: pd.Series = s, last_ts: pd.Timestamp = last_ts, last: float = last
        ) -> float | None:
            past = s[s.index <= last_ts - pd.Timedelta(days=days)]
            return None if past.empty else (last - float(past.iloc[-1])) * 100

        d1 = (last - float(s.iloc[-2])) * 100 if len(s) > 1 and not k.startswith("FFR") else None
        w1, m1 = chg(7), chg(30)
        rows.append(
            f"| {BY_KEY[k].name} | {last:.2f}% | {last_ts:%Y-%m-%d} | {fmt(d1, 'bp')} | {fmt(w1, 'bp')} | {fmt(m1, 'bp')} |"
        )
        if (d1 is not None and abs(d1) >= YIELD_1D_BP) or (
            w1 is not None and abs(w1) >= YIELD_1W_BP and not k.startswith("FFR")
        ):
            material.append(f"{BY_KEY[k].name}: 1-day {fmt(d1, 'bp')}, 1-week {fmt(w1, 'bp')}.")
    if c.ok("UST10Y", "UST2Y"):
        rows.append(f"| 10y-2y | {(c.v('UST10Y') - c.v('UST2Y')) * 100:+.0f}bp | {c.p('UST10Y')} | | | |")
    if c.ok("UST10Y", "TIPS10Y"):
        rows.append(
            f"| 10y inflation compensation (nominal - TIPS; includes risk/liquidity premia) | "
            f"{c.v('UST10Y') - c.v('TIPS10Y'):.2f}% | {c.p('TIPS10Y')} | | | |"
        )
    return rows, material


def upcoming_lines(store: Store, days: int) -> list[str]:
    df = cal.upcoming(store, days)
    if df.empty:
        return []
    out = []
    for _, r in df.iterrows():
        ref = f" — reference period {r['reference_period']}" if isinstance(r["reference_period"], str) else ""
        basis = (
            ""
            if r["schedule_basis"] == "official_calendar"
            else " (standing rule; holiday shifts not applied)"
        )
        out.append(f"{r['scheduled_local_et']}: {r['release_name']}{ref} [{r['source_agency']}]{basis}")
    return out


def freshness_lines(c: Ctx) -> list[str]:
    return [
        f"{k}: {s.freshness}"
        for k, s in c.s.items()
        if s.available and s.freshness not in ("current", "event-driven")
    ] + [f"{k}: no data stored yet" for k, s in c.s.items() if not s.available]


def _last_report_time(store: Store, kind: str) -> datetime | None:
    df = store.reports(kind, limit=1)
    return None if df.empty else pd.Timestamp(df["created_at"].iloc[0]).to_pydatetime()


def _header(title: str, now: datetime, store: Store) -> list[str]:
    local = now.replace(tzinfo=UTC).astimezone(ET)
    return [
        f"# {title} — {local:%Y-%m-%d}",
        "",
        f"> Generated {now:%Y-%m-%d %H:%M} UTC ({local:%H:%M %Z}) · data as of {store.data_as_of()} UTC · "
        f"methodology `{METHODOLOGY_VERSION}`",
        ">",
        f"> {DISCLAIMER}",
        "",
    ]


def daily(store: Store, today: date | None = None) -> tuple[str, dict]:
    now = utcnow()
    since = _last_report_time(store, "daily") or now - timedelta(hours=24)
    c = context(store, today=today)
    new, material, revisions = new_observations(store, c, since)
    rates, rate_material = rates_table(c)
    hyp = H.evaluate(store, today or date.today())
    qs = [
        q
        for k in ("GDP", "PCE_CORE", "PAYROLLS", "SAVING_RATE", "TIPS10Y")
        for q in BY_KEY[k].research_questions[:1]
    ]
    out = _header("Daily briefing", now, store)
    out += [
        f"## New observations since {since:%Y-%m-%d %H:%M} UTC",
        "",
        bullets(new, "No new reference periods first observed."),
        "",
        "## Material changes",
        "",
        bullets(material + rate_material, "None met the material-change rules."),
        "",
        "## Upcoming releases (next 7 days, ET)",
        "",
        bullets(upcoming_lines(store, 7), "None in the stored calendar."),
        "",
        "## Yields and policy rates",
        "",
        *rates,
        "",
        "## New revisions",
        "",
        bullets(revisions, "No revisions observed."),
        "",
        "## Freshness issues",
        "",
        bullets(freshness_lines(c), "All series current."),
        "",
        "## Hypotheses",
        "",
        *H.render(hyp),
        "",
        "## Research questions",
        "",
        bullets(qs),
        "",
        "---",
        *[f"_{a}_" for a in sorted(set(ATTRIBUTION.values()))],
        "",
    ]
    meta = {"new": len(new), "material": len(material) + len(rate_material), "revisions": len(revisions)}
    return "\n".join(out), meta


def weekly(store: Store, today: date | None = None) -> tuple[str, dict]:
    now = utcnow()
    c = context(store, today=today)
    a = assess(store, today=today, ctx=c)
    secs = {s["key"]: s for s in a["sections"]}
    tens = T.investigate(c)
    hyp = H.evaluate(store, today or date.today())
    since = now - timedelta(days=7)
    new, material, revisions = new_observations(store, c, since)
    rates, rate_material = rates_table(c)
    out = _header("Weekly US conditions report", now, store)
    out += [
        "## 1. Executive assessment",
        "",
        "Desk conditions (no composite score; each with its own confidence):",
        "",
        bullets(a["summary"]),
        "",
        f"Week's material changes: {len(material) + len(rate_material)}; "
        f"new reference periods: {len(new)}; revisions: {len(revisions)}.",
        "",
    ]
    names = [
        ("growth", "2. Growth"),
        ("inflation", "3. Inflation"),
        ("labor", "4. Labor"),
        ("household", "5. Household finances"),
        ("monetary", "6. Monetary policy"),
        ("credit", "7. Credit and financial conditions"),
        ("liquidity", "8. Liquidity"),
    ]
    for key, title in names:
        sec = dict(secs[key], title=title.split(". ", 1)[1])
        out += [f"## {title}", ""] + render_section(sec, "###")[2:]
        if key == "monetary":
            out += ["#### Rates this week", "", *rates, ""]
    out += [
        "## 9. Contradictions and research tensions",
        "",
        bullets([f"{s['title']}: {x}" for s in a["sections"] for x in s["contradictory"]], "None."),
        "",
        *T.render(tens, "###"),
    ]
    out += [
        "## 10. Upcoming catalysts (next 14 days, ET)",
        "",
        bullets(upcoming_lines(store, 14), "None in the stored calendar."),
        "",
        "Consensus expectations are not available (no licensed source); none are shown or inferred.",
        "",
    ]
    out += ["## 11. Cross-asset implications (hypotheses for research, not recommendations)", ""]
    out += [f"- **{s['title']}:** " + " ".join(s["assets"]) for s in a["sections"] if s["assets"]]
    out += [
        "",
        "## 12. Hypotheses status",
        "",
        *H.render(hyp),
        "",
        "Definitions are frozen (research/journal/2026-12-17-first-observatory-hypotheses.md); see `macro hypotheses`.",
        "",
    ]
    actions = [f"[{t['key']}] {x}" for t in tens for x in t["next_steps"]]
    if a["data_quality"]["unavailable"]:
        actions.append(f"Load unavailable series: {', '.join(a['data_quality']['unavailable'])}.")
    out += [
        "## 13. Next research actions",
        "",
        bullets(actions),
        "",
        "---",
        f"Assessment `{a['assessment_id']}` · inputs sha256 `{a['inputs_sha256'][:16]}…`",
        "",
        *[f"_{x}_" for x in a["attribution"]],
        "",
    ]
    return "\n".join(out), {"assessment": a, "tensions": tens, "hypotheses": hyp}


def save(store: Store, kind: str, content: str, methodology: str = METHODOLOGY_VERSION) -> str:
    now = utcnow()
    path = write_unique(config.reports_dir() / kind, f"{now:%Y-%m-%dT%H%MZ}-{kind}", content)
    store.record_report(
        f"{kind}-{now:%Y%m%dT%H%M%S}", kind, rel(path), content, store.data_as_of(), methodology
    )
    return rel(path)
