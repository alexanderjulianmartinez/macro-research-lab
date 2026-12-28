"""Machine-readable registry of research hypotheses and their deterministic evaluation.

Definitions are frozen exactly as published in the journal entry that created them; each carries a SHA-256 of its
canonical JSON so any later edit is detectable (tests pin the hashes). Evaluations are appended to the
`hypothesis_evaluations` table and never update earlier rows. New hypotheses are added as new entries; existing
ones are never rewritten. Where the original text needed an operational reading (e.g. which months count), the
reading is recorded separately in `evaluation_rule` and does not alter the statement.

Statuses: open (no post-creation evidence yet) | on_track | at_risk | invalidated | confirmed | not_confirmed |
unresolved (horizon passed without the data needed to decide).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date, datetime

import pandas as pd

from macro_lab.store import Store, utcnow
from macro_lab.transforms import compute


@dataclass(frozen=True)
class Hypothesis:
    hypothesis_id: str
    title: str
    statement: str
    expected_outcome: str
    invalidation: str
    created_at: str
    horizon: str
    confidence_at_creation: str
    methodology_at_creation: str
    source_document: str
    indicators: tuple[str, ...]

    def canonical(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical().encode()).hexdigest()


_SRC = "research/journal/2026-12-17-first-observatory-hypotheses.md"
HYPOTHESES: tuple[Hypothesis, ...] = (
    Hypothesis(
        "H1",
        "Core inflation is not converging toward 2% on current momentum",
        "Through the Q1 2027 releases, core PCE y/y stays at or above 3.0%.",
        "Core PCE y/y >= 3.0% for the Dec 2026-Feb 2027 reference months.",
        "Two consecutive core PCE m/m prints <= 0.17% (about 2% annualized).",
        "2026-12-17",
        "2027-03-31",
        "low",
        "us-observatory-v0.1",
        _SRC,
        ("PCE_CORE",),
    ),
    Hypothesis(
        "H2",
        "Weak payroll growth reflects slower labor supply more than falling demand",
        "Unemployment stays within +/-0.2pp of 4.0% through March 2027 even with payroll growth below 75k/month.",
        "Unemployment rate between 3.8% and 4.2% in every reference month through 2027-03.",
        "Sahm indicator >= 0.30pp or unemployment >= 4.3%.",
        "2026-12-17",
        "2027-03-31",
        "low",
        "us-observatory-v0.1",
        _SRC,
        ("UNRATE", "PAYROLLS"),
    ),
    Hypothesis(
        "H3",
        "The Fed's 2026 hikes have not yet tightened the long end",
        "The 10y-2y curve stays positively sloped and the 10-year stays within 4.5-5.25% through Q1 2027.",
        "10y-2y > 0 and 4.5% <= 10y <= 5.25% through 2027-03-31.",
        "Curve inversion (10y-2y < 0) on a monthly-average basis.",
        "2026-12-17",
        "2027-03-31",
        "low",
        "us-observatory-v0.1",
        _SRC,
        ("UST10Y", "UST2Y"),
    ),
)
BY_ID = {h.hypothesis_id: h for h in HYPOTHESES}

# Operational readings of the original text (recorded, never substituted for it).
EVALUATION_RULES = {
    "H1": (
        "Invalidation counts core PCE reference months after the latest month known at creation (2026-10), i.e. "
        "from 2026-11. Confirmation needs y/y >= 3.0% in each of 2026-12, 2027-01 and 2027-02."
    ),
    "H2": (
        "Band and invalidation are checked on reference months after the latest month known at creation "
        "(2026-11), i.e. 2026-12 through 2027-03. The payroll premise (<75k/month) is reported as the 3-month "
        "average; if it fails, the outcome is noted as 'premise not met'."
    ),
    "H3": (
        "Daily Treasury par yields after 2026-12-17 through 2027-03-31. Invalidation uses calendar-month "
        "averages of 10y-2y; the 10y range is checked on daily closes and monthly averages and reported."
    ),
}


def _evaluated(store: Store, key: str, as_of: datetime | None) -> pd.DataFrame:
    from macro_lab.registry import BY_KEY

    return compute(BY_KEY[key], store.series(key, as_of=as_of))


def _h1(store: Store, today: date, as_of: datetime | None) -> tuple[str, dict]:
    t = _evaluated(store, "PCE_CORE", as_of)
    if t.empty:
        return ("unresolved" if today > date(2027, 3, 31) else "open"), {"note": "no core PCE data stored"}
    post = t[t.index >= pd.Timestamp("2026-11-01")].dropna(subset=["value"])
    mom = [(f"{i:%Y-%m}", round(float(v), 3)) for i, v in post["mom_pct"].items()]
    refs = {m: t["yoy_pct"].get(pd.Timestamp(f"{m}-01")) for m in ("2026-12", "2027-01", "2027-02")}
    refs = {m: (None if v is None or pd.isna(v) else round(float(v), 2)) for m, v in refs.items()}
    detail = {
        "post_creation_mom_pct": mom,
        "reference_yoy_pct": refs,
        "latest": None
        if t.empty
        else {"period": f"{t.index[-1]:%Y-%m}", "yoy_pct": round(float(t["yoy_pct"].iloc[-1]), 2)},
    }
    vals = [v for _, v in mom]
    if any(a <= 0.17 and b <= 0.17 for a, b in zip(vals, vals[1:], strict=False)):
        return "invalidated", detail
    if all(v is not None for v in refs.values()):
        return ("confirmed" if all(v >= 3.0 for v in refs.values()) else "not_confirmed"), detail
    if today > date(2027, 3, 31):
        return "unresolved", detail
    if not mom:
        return "open", detail
    return ("on_track" if detail["latest"]["yoy_pct"] >= 3.0 else "at_risk"), detail


def _h2(store: Store, today: date, as_of: datetime | None) -> tuple[str, dict]:
    u = _evaluated(store, "UNRATE", as_of)
    p = _evaluated(store, "PAYROLLS", as_of)
    if u.empty or p.empty:
        return ("unresolved" if today > date(2027, 3, 31) else "open"), {
            "note": "unemployment/payroll data missing"
        }
    win = u[(u.index >= pd.Timestamp("2026-12-01")) & (u.index <= pd.Timestamp("2027-03-01"))].dropna(
        subset=["value"]
    )
    months = [
        {
            "period": f"{i:%Y-%m}",
            "unrate": float(r["value"]),
            "sahm_pp": None if pd.isna(r["sahm_pp"]) else round(float(r["sahm_pp"]), 2),
        }
        for i, r in win.iterrows()
    ]
    pay = p[p.index >= pd.Timestamp("2026-12-01")]["avg3m_chg"].dropna()
    detail = {
        "post_creation_months": months,
        "payroll_avg3m_k": [(f"{i:%Y-%m}", round(float(v), 1)) for i, v in pay.items()],
        "premise_payrolls_below_75k": None if pay.empty else bool((pay < 75).all()),
    }
    if any(m["unrate"] >= 4.3 or (m["sahm_pp"] is not None and m["sahm_pp"] >= 0.30) for m in months):
        return "invalidated", detail
    in_band = all(3.8 <= m["unrate"] <= 4.2 for m in months)
    if months and months[-1]["period"] == "2027-03":
        return ("confirmed" if in_band else "not_confirmed"), detail
    if today > date(2027, 3, 31):
        return "unresolved", detail
    if not months:
        return "open", detail
    return ("on_track" if in_band else "at_risk"), detail


def _h3(store: Store, today: date, as_of: datetime | None) -> tuple[str, dict]:
    y10 = store.series("UST10Y", as_of=as_of).set_index("period")["value"]
    y2 = store.series("UST2Y", as_of=as_of).set_index("period")["value"]
    df = pd.DataFrame({"y10": y10, "y2": y2}).dropna()
    df.index = pd.to_datetime(df.index)
    df = df[(df.index > pd.Timestamp("2026-12-17")) & (df.index <= pd.Timestamp("2027-03-31"))]
    df["curve"] = df["y10"] - df["y2"]
    monthly = df.resample("MS").mean()
    detail = {
        "days": len(df),
        "monthly_avg": [
            {"month": f"{i:%Y-%m}", "curve_bp": round(r["curve"] * 100, 1), "y10": round(r["y10"], 3)}
            for i, r in monthly.iterrows()
        ],
        "daily_y10_min": None if df.empty else float(df["y10"].min()),
        "daily_y10_max": None if df.empty else float(df["y10"].max()),
        "daily_curve_min_bp": None if df.empty else round(float(df["curve"].min()) * 100, 1),
    }
    if (monthly["curve"] < 0).any():
        return "invalidated", detail
    in_range = df.empty or bool(((df["y10"] >= 4.5) & (df["y10"] <= 5.25)).all())
    if today > date(2027, 3, 31) and not df.empty:
        return ("confirmed" if in_range and (df["curve"] > 0).all() else "not_confirmed"), detail
    if df.empty:
        return "open", detail
    return ("on_track" if in_range and (df["curve"] > 0).all() else "at_risk"), detail


EVALUATORS = {"H1": _h1, "H2": _h2, "H3": _h3}


def evaluate(store: Store, today: date | None = None, as_of: datetime | None = None) -> list[dict]:
    today = today or date.today()
    now = utcnow()
    rows = []
    for h in HYPOTHESES:
        status, detail = EVALUATORS[h.hypothesis_id](store, today, as_of)
        rows.append(
            {
                "evaluation_id": f"{h.hypothesis_id}-{now:%Y%m%dT%H%M%S}",
                "hypothesis_id": h.hypothesis_id,
                "definition_sha256": h.sha256,
                "evaluated_at": now,
                "data_as_of": as_of or store.data_as_of(),
                "status": status,
                "detail": detail | {"evaluation_rule": EVALUATION_RULES[h.hypothesis_id]},
            }
        )
    return rows


def evaluate_and_record(store: Store, today: date | None = None) -> list[dict]:
    """Evaluate all hypotheses; append a row only when status or evidence changed since the last evaluation."""
    rows = evaluate(store, today)
    for r in rows:
        prev = store.hypothesis_evaluations(r["hypothesis_id"], limit=1)
        same = (
            not prev.empty
            and prev["status"].iloc[0] == r["status"]
            and json.loads(prev["detail"].iloc[0]) == json.loads(json.dumps(r["detail"], default=str))
        )
        r["recorded"] = not same
        if not same:
            store.record_hypothesis_evaluation(r)
    return rows


def render(rows: list[dict]) -> list[str]:
    out = ["| ID | Hypothesis | Horizon | Status | Evidence since creation |", "|---|---|---|---|---|"]
    for r in rows:
        h, d = BY_ID[r["hypothesis_id"]], r["detail"]
        if "note" in d:
            ev = d["note"]
        elif h.hypothesis_id == "H1":
            ev = (
                f"core PCE m/m since 2026-11: {d['post_creation_mom_pct'] or 'none yet'}; latest y/y "
                f"{d['latest']['yoy_pct'] if d['latest'] else 'n/a'}% ({d['latest']['period'] if d['latest'] else ''})"
            )
        elif h.hypothesis_id == "H2":
            ev = (
                f"reference months since 2026-12: {[(m['period'], m['unrate']) for m in d['post_creation_months']] or 'none yet'}; "
                f"payroll premise met: {d['premise_payrolls_below_75k']}"
            )
        else:
            ev = (
                f"{d['days']} trading days since creation; monthly avg curve: "
                f"{[(m['month'], m['curve_bp']) for m in d['monthly_avg']] or 'none yet'}"
            )
        out.append(f"| {h.hypothesis_id} | {h.title} | {h.horizon} | **{r['status']}** | {ev} |")
    return out
