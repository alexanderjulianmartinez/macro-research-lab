"""Versioned, advisory-only JSON export for downstream tools (schema `capital-lab.macro-research-export` v3).

Records describe evidence and research priorities. The schema forbids unknown fields, so allocation instructions,
trade orders or policy changes cannot be added without a schema version change (tests assert this). Consumers
read these files; this repository never writes into another system. The schema name is a historical identifier
(the first consumer was the author's portfolio-research tool) and is kept for compatibility.

v2 (2.0.0) adds `content_class` (so consumers can separate observed facts, descriptive assessments, experimental
signals, historical research and hypothetical scenarios), `expires_at`/`expiry_basis` on every record and on the
export, and record types observation, signal, scenario, historical_finding, limitation and methodology_status.
v3 (3.0.0, breaking) adds geographies beyond the US, `allocation_use` on every record (context_only | never_direct),
observation `uncertainty` (empirical revision ranges), record types observation_uncertainty, international_assessment,
sensitivity_assumption, shock and financial_conditions_dimension, content classes sensitivity_assumption and
validated_methodology (none exist yet), and an envelope contract (coverage, compatibility, failure behaviour, fields
that must never directly influence allocation). Discovery: append-only exports/capital-lab/index.jsonl.
v1/v2 files remain valid against docs/schemas/capital-lab-export-v{1,2}.schema.json. Integration spec: docs/exports.md.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from macro_lab import config
from macro_lab import release_calendar as cal
from macro_lab.cross_asset import ASSET_CLASSES as CROSS_ASSET_CLASSES
from macro_lab.hypotheses import BY_ID
from macro_lab.report import rel, write_unique
from macro_lab.store import Store, utcnow

SCHEMA_NAME = "capital-lab.macro-research-export"
SCHEMA_VERSION = "3.0.0"
PRODUCER = "macro-research-lab"
DISCLAIMER = (
    "Advisory research context only. Contains no allocation instructions, trade orders or investment-policy "
    "changes. Mechanisms and asset-class links are hypotheses requiring validation."
)
ASSET_CLASSES = list(CROSS_ASSET_CLASSES)
CURRENT_TTL = timedelta(days=8)  # weekly cadence plus a day of slack
RESEARCH_TTL = timedelta(days=92)

RecordType = Literal[
    "observation",
    "assessment",
    "financing_conditions",
    "risk",
    "hypothesis",
    "catalyst",
    "cross_asset_observation",
    "signal",
    "scenario",
    "historical_finding",
    "limitation",
    "methodology_status",
    "observation_uncertainty",
    "international_assessment",
    "sensitivity_assumption",
    "shock",
    "financial_conditions_dimension",
]
ContentClass = Literal[
    "fact",  # an observed value as published (with vintage information)
    "descriptive_assessment",  # deterministic interpretation of current data
    "experimental_signal",  # documented condition under forward test; not validated as predictive
    "historical_research",  # result of a reproducible study on historical data
    "hypothetical_scenario",  # conditional narrative; not a forecast
    "research_hypothesis",  # frozen hypothesis with its current evaluation status
    "scheduled_event",  # agency release calendar entry
    "limitation",  # known gap or caveat that applies to this export
    "methodology",  # methodology versions and validation status
    "sensitivity_assumption",  # deterministic arithmetic under labelled hypothetical inputs; not a forecast
    "validated_methodology",  # reserved: a methodology validated out of sample (none exist in this lab yet)
]
AllocationUse = Literal["context_only", "never_direct"]
Geography = Literal["US", "EA", "GB", "JP", "CA", "CN", "GLOBAL"]
NEVER_DIRECT = {
    "experimental_signal",
    "historical_research",
    "hypothetical_scenario",
    "research_hypothesis",
    "sensitivity_assumption",
    "limitation",
    "methodology",
    "scheduled_event",
}
NEVER_ALLOCATION_INPUTS = [
    "records with allocation_use = never_direct (experimental signals, historical research, hypothetical scenarios "
    "and shocks, sensitivity assumptions, research hypotheses)",
    "qualitative_confidence (a reviewer's label, not a calibrated probability)",
    "scenario/shock condition counts (counts of unweighted, correlated conditions; not probabilities)",
    "uncertainty ranges (historical revision ranges, not forecast confidence intervals)",
    "affected_asset_classes (documented mechanisms, not tested return relationships)",
    "sensitivity results (one-input-at-a-time arithmetic with hypothetical inputs)",
]
FAILURE_BEHAVIOR = (
    "If the newest export is missing, unreadable, fails schema validation, has an unknown major schema_version, or "
    "is past expires_at, treat macro context as unavailable: do not fall back to an older export silently, do not "
    "infer values, and surface the gap to the user. Records past their own expires_at are stale individually."
)
Confidence = Literal["low", "medium", "high", "not_assessed"]
Validation = Literal["unvalidated", "reviewed", "superseded", "historical_descriptive", "forward_tracking"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvidenceRef(Strict):
    indicator: str
    measure: str
    value: float | None
    display: str
    period: str | None
    source: str
    first_seen_at: str | None = Field(
        description="When this lab first stored the value (upper bound on publication)."
    )
    vintage_kind: str | None = Field(description="backfill (latest-vintage history) | new | revision")


class Freshness(Strict):
    data_as_of: str
    stale_or_missing_inputs: list[str]


class Uncertainty(Strict):
    label: str = Field(
        description="Always an empirical historical revision range, never a confidence interval."
    )
    release_stage: int
    range80: list[float]
    range90: list[float]
    historical_bias_mean: float
    n_periods: int
    oos_coverage_80: float | None = Field(
        description="Out-of-sample share of later revisions inside range80."
    )
    methodology_version: str


class Record(Strict):
    schema_version: Literal["3.0.0"] = SCHEMA_VERSION
    producer: Literal["macro-research-lab"] = PRODUCER
    record_id: str
    record_type: RecordType
    content_class: ContentClass
    assessment_timestamp: str
    expires_at: str = Field(description="UTC time after which the record must be treated as stale.")
    expiry_basis: str
    geography: Geography = "US"
    desk: str
    methodology_version: str
    title: str
    summary: str
    evidence_references: list[EvidenceRef]
    contradictory_evidence: list[str]
    freshness: Freshness
    qualitative_confidence: Confidence
    horizon: str
    affected_asset_classes: list[str]
    suggested_research_actions: list[str]
    validation_status: Validation = "unvalidated"
    allocation_use: AllocationUse = Field(description="never_direct: must not directly influence allocation.")
    uncertainty: Uncertainty | None = None

    @model_validator(mode="before")
    @classmethod
    def _default_allocation_use(cls, v):
        if isinstance(v, dict) and "allocation_use" not in v:
            v = {
                **v,
                "allocation_use": "never_direct"
                if v.get("content_class") in NEVER_DIRECT
                else "context_only",
            }
        return v

    @model_validator(mode="after")
    def _never_direct_classes(self):
        if self.content_class in NEVER_DIRECT and self.allocation_use != "never_direct":
            raise ValueError(f"{self.content_class} records must have allocation_use = never_direct")
        return self


class Coverage(Strict):
    geographies: list[str]
    missing: list[str]


class Export(Strict):
    schema_name: Literal["capital-lab.macro-research-export"] = SCHEMA_NAME
    schema_version: Literal["3.0.0"] = SCHEMA_VERSION
    producer: Literal["macro-research-lab"] = PRODUCER
    generated_at: str
    expires_at: str
    methodology_versions: dict[str, str]
    source_assessment_id: str
    inputs_sha256: str
    advisory_only: Literal[True] = True
    disclaimer: str = DISCLAIMER
    compatibility: str = (
        "Readers must check the major version: 3.x readers accept 3.y files; reject other majors."
    )
    failure_behavior: str = FAILURE_BEHAVIOR
    never_allocation_inputs: list[str] = Field(default_factory=lambda: list(NEVER_ALLOCATION_INPUTS))
    coverage: Coverage
    records: list[Record]


ASSET_KEYWORDS = {
    "public_equities": ["equit"],
    "fixed_income": ["fixed income", "duration", "yields"],
    "cash": ["cash"],
    "crypto": ["crypto"],
    "residential_real_estate": ["real estate", "mortgage", "housing"],
    "commercial_real_estate": ["real estate", "commercial"],
    "private_businesses": ["private"],
    "collectibles": ["collectible"],
    "precious_metals": ["gold", "precious metal", "real assets"],
    "watches_alternatives": ["alternative", "watch"],
    "human_capital": ["human capital"],
}


def asset_classes(lines: list[str]) -> list[str]:
    text = " ".join(lines).lower()
    return [a for a, kws in ASSET_KEYWORDS.items() if any(k in text for k in kws)]


def _ev(e: dict) -> EvidenceRef:
    return EvidenceRef(
        indicator=e["indicator"],
        measure=e["measure"],
        value=e["value"],
        display=e["display"],
        period=e["period"],
        source=e["source"],
        first_seen_at=e["first_seen_at"],
        vintage_kind=e["change_kind"],
    )


def _snap_ev(a: dict, key: str, measure: str, display: str) -> EvidenceRef | None:
    s = a["snapshots"].get(key)
    if not s or not s["available"]:
        return None
    v = s["value"] if measure == "value" else s["measures"].get(measure)
    return EvidenceRef(
        indicator=key,
        measure=measure,
        value=v,
        display=display.format(v=v) if v is not None else "n/a",
        period=s["latest_period"],
        source=s["source"],
        first_seen_at=s["first_seen_at"],
        vintage_kind=s["latest_change_kind"],
    )


def risks(a: dict) -> list[tuple[str, str, list[EvidenceRef], str]]:
    """Deterministic risk flags (documented in docs/exports.md). Each: (id, title, evidence, research action)."""
    s, out = a["snapshots"], []

    def m(k: str, name: str) -> float | None:
        return s[k]["measures"].get(name) if s.get(k, {}).get("available") else None

    def v(k: str) -> float | None:
        return s[k]["value"] if s.get(k, {}).get("available") else None

    core, core3 = m("PCE_CORE", "yoy_pct"), m("PCE_CORE", "ann3m_pct")
    if core is not None and core3 is not None and core >= 3.0 and core3 >= core - 0.5:
        out.append(
            (
                "inflation-persistence",
                "Core inflation persistently above 3% without deceleration",
                [
                    _snap_ev(a, "PCE_CORE", "yoy_pct", "{v:.1f}% y/y"),
                    _snap_ev(a, "PCE_CORE", "ann3m_pct", "{v:.1f}% 3m ann."),
                ],
                "Track CPI components and PPI once ingested; evaluate H1.",
            )
        )
    sr, sr12 = v("SAVING_RATE"), m("SAVING_RATE", "chg_12m_pp")
    if sr is not None and sr12 is not None and sr12 <= -0.5:
        out.append(
            (
                "household-saving-drawdown",
                "Household spending funded by a falling saving rate",
                [
                    _snap_ev(a, "SAVING_RATE", "value", "{v:.1f}%"),
                    _snap_ev(a, "SAVING_RATE", "chg_12m_pp", "{v:+.1f}pp over 12m"),
                ],
                "Ingest Z.1 net worth; monitor delinquency and saving-rate revisions.",
            )
        )
    r12 = m("TIPS10Y", "chg_12m_bp")
    if r12 is not None and r12 >= 50:
        out.append(
            (
                "real-rate-repricing",
                "Higher long-term real yields raise discount rates and financing costs",
                [
                    _snap_ev(a, "TIPS10Y", "value", "{v:.2f}%"),
                    _snap_ev(a, "TIPS10Y", "chg_12m_bp", "{v:+.0f}bp over 12m"),
                ],
                "Evaluate term-premium data; separate real growth expectations from premia.",
            )
        )
    hs = m("HOUSING_STARTS", "yoy_pct")
    if hs is not None and hs <= -5:
        out.append(
            (
                "housing-contraction",
                "Residential construction contracting at high mortgage rates",
                [
                    _snap_ev(a, "HOUSING_STARTS", "yoy_pct", "{v:.1f}% y/y (3m avg)"),
                    _snap_ev(a, "MORTGAGE30", "value", "{v:.2f}%"),
                ],
                "Add new home sales and inventories; compare with permits.",
            )
        )
    sahm, claims = m("UNRATE", "sahm_pp"), m("CLAIMS_INITIAL", "yoy_pct")
    if (sahm is not None and sahm >= 0.3) or (claims is not None and claims >= 10):
        out.append(
            (
                "labor-deterioration",
                "Labor-market deterioration signals",
                [
                    _snap_ev(a, "UNRATE", "sahm_pp", "{v:+.2f}pp"),
                    _snap_ev(a, "CLAIMS_INITIAL", "yoy_pct", "{v:+.1f}% y/y"),
                ],
                "Evaluate H2 invalidation; check continuing claims and JOLTS.",
            )
        )
    return [(i, t, [e for e in ev if e is not None], act) for i, t, ev, act in out]


def build(store: Store, a: dict, tensions: list[dict], hyp_rows: list[dict]) -> Export:
    ts = a["created_at"]
    stale = a["data_quality"]["not_current"] + [f"{k}: unavailable" for k in a["data_quality"]["unavailable"]]
    fresh = Freshness(data_as_of=a["data_as_of"], stale_or_missing_inputs=stale)
    gen = utcnow()
    current_exp = _iso(gen + CURRENT_TTL)
    base = {
        "assessment_timestamp": ts,
        "methodology_version": a["methodology_version"],
        "freshness": fresh,
        "expires_at": current_exp,
        "expiry_basis": "current conditions: superseded by the next weekly export",
    }
    stamp = ts.replace("-", "").replace(":", "").replace(" ", "T")[:15]
    recs: list[Record] = []
    for sec in a["sections"]:
        if sec["unsupported"]:
            continue
        recs.append(
            Record(
                **base,
                record_id=f"us-{sec['key']}-{stamp}",
                record_type="assessment",
                content_class="descriptive_assessment",
                desk=sec["desk"],
                title=f"US {sec['title'].lower()} conditions",
                summary=f"{sec['condition']} {sec['interpretation']}",
                evidence_references=[_ev(e) for e in sec["evidence"]],
                contradictory_evidence=sec["contradictory"],
                qualitative_confidence=sec["confidence"],
                horizon="current conditions (latest releases)",
                affected_asset_classes=asset_classes(sec["assets"]),
                suggested_research_actions=sec["research_questions"],
            )
        )
        if sec["assets"]:
            recs.append(
                Record(
                    **base,
                    record_id=f"us-xasset-{sec['key']}-{stamp}",
                    record_type="cross_asset_observation",
                    content_class="descriptive_assessment",
                    desk=sec["desk"],
                    title=f"Cross-asset relevance of US {sec['title'].lower()}",
                    summary=" ".join(sec["assets"]),
                    evidence_references=[_ev(e) for e in sec["evidence"]],
                    contradictory_evidence=sec["contradictory"],
                    qualitative_confidence="low",
                    horizon="research hypothesis; untested",
                    affected_asset_classes=asset_classes(sec["assets"]),
                    suggested_research_actions=[
                        "Test the stated asset-class link against historical data before use."
                    ],
                )
            )
    by = {s["key"]: s for s in a["sections"]}
    if not by["credit"]["unsupported"] and not by["monetary"]["unsupported"]:
        ev = [_ev(e) for e in by["monetary"]["evidence"] + by["credit"]["evidence"]]
        recs.append(
            Record(
                **base,
                record_id=f"us-financing-{stamp}",
                record_type="financing_conditions",
                content_class="descriptive_assessment",
                desk="E. Credit & financial conditions",
                title="US financing conditions",
                summary=f"{by['monetary']['condition']} {by['credit']['condition']} {by['credit']['interpretation']}",
                evidence_references=ev,
                contradictory_evidence=by["credit"]["contradictory"],
                qualitative_confidence=min(
                    by["credit"]["confidence"],
                    by["monetary"]["confidence"],
                    key=["low", "medium", "high"].index,
                ),
                horizon="current conditions",
                affected_asset_classes=[
                    "fixed_income",
                    "cash",
                    "residential_real_estate",
                    "commercial_real_estate",
                    "private_businesses",
                ],
                suggested_research_actions=by["credit"]["research_questions"]
                + by["monetary"]["research_questions"],
            )
        )
    for rid, title, ev, action in risks(a):
        recs.append(
            Record(
                **base,
                record_id=f"us-risk-{rid}-{stamp}",
                record_type="risk",
                content_class="descriptive_assessment",
                desk="cross-desk",
                title=title,
                summary=f"Rule-based risk flag '{rid}' is active (rules: docs/exports.md).",
                evidence_references=ev,
                contradictory_evidence=[],
                qualitative_confidence="low",
                horizon="next 1-2 quarters (monitoring)",
                affected_asset_classes=[],
                suggested_research_actions=[action],
            )
        )
    for r in hyp_rows:
        h = BY_ID[r["hypothesis_id"]]
        recs.append(
            Record(
                **base,
                record_id=f"us-hypothesis-{h.hypothesis_id}-{stamp}",
                record_type="hypothesis",
                content_class="research_hypothesis",
                desk="research journal",
                title=f"{h.hypothesis_id}: {h.title}",
                summary=f"{h.statement} Status: {r['status']}. Invalidation: {h.invalidation} "
                f"(created {h.created_at}; definition sha256 {h.sha256[:12]}).",
                evidence_references=[],
                contradictory_evidence=[],
                qualitative_confidence=h.confidence_at_creation,
                horizon=h.horizon,
                affected_asset_classes=[],
                suggested_research_actions=[f"Re-evaluate on each release of {', '.join(h.indicators)}."],
            )
        )
    up = cal.upcoming(store, 14)
    for _, r in up.iterrows():
        if not r["indicator_keys"]:
            continue
        recs.append(
            Record(
                **(
                    base
                    | {
                        "expires_at": _iso(pd.Timestamp(r["scheduled_at_utc"]).to_pydatetime())
                        if pd.notna(r.get("scheduled_at_utc"))
                        else current_exp,
                        "expiry_basis": "scheduled release time (after it, the release has happened or moved)",
                    }
                ),
                record_id=f"us-catalyst-{r['release_id']}",
                record_type="catalyst",
                content_class="scheduled_event",
                desk="calendar",
                title=r["release_name"],
                summary=f"Scheduled {r['scheduled_local_et']} ({r['schedule_basis'].replace('_', ' ')}); "
                f"reference period {r['reference_period'] if isinstance(r['reference_period'], str) else 'not stated'}. "
                "No consensus expectations available.",
                evidence_references=[],
                contradictory_evidence=[],
                qualitative_confidence="not_assessed",
                horizon=str(r["scheduled_local_et"])[:10],
                affected_asset_classes=[],
                suggested_research_actions=[
                    f"Update assessments for {', '.join(r['indicator_keys'][:6])} after release."
                ],
            )
        )
    for t in tensions:
        if t["status"] == "unresolved":
            recs.append(
                Record(
                    **base,
                    record_id=f"us-tension-{t['key']}-{stamp}",
                    record_type="risk",
                    content_class="descriptive_assessment",
                    desk="research tensions",
                    title=f"Unresolved tension {t['key']}: {t['title']}",
                    summary=t["question"],
                    evidence_references=[],
                    contradictory_evidence=t["not_supported"],
                    qualitative_confidence="low",
                    horizon="open research question",
                    affected_asset_classes=[],
                    suggested_research_actions=t["next_steps"],
                )
            )
    recs += research_records(store, a, base, stamp, gen)
    v3, coverage = v3_records(store, base, stamp, gen)
    recs += v3
    return Export(
        generated_at=str(gen),
        expires_at=current_exp,
        methodology_versions=methodology_versions(a),
        source_assessment_id=a["assessment_id"],
        inputs_sha256=a["inputs_sha256"],
        coverage=coverage,
        records=recs,
    )


def _iso(t) -> str:
    return pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%SZ")


def methodology_versions(a: dict) -> dict[str, str]:
    from macro_lab import cross_asset, scenarios, signals
    from macro_lab.research import framework, revisions, studies

    return {
        "assessment": a["methodology_version"],
        "signals": signals.SIGNALS_VERSION,
        "scenarios": scenarios.SCENARIOS_VERSION,
        "cross_asset": cross_asset.CROSS_ASSET_VERSION,
        "historical_studies": studies.METHOD,
        "revision_study": revisions.METHOD,
        "research_framework": framework.FRAMEWORK_VERSION,
        "export_schema": SCHEMA_VERSION,
    } | _v3_versions()


def _v3_versions() -> dict[str, str]:
    from macro_lab import sensitivities, shocks, uncertainty
    from macro_lab.research import inflation, pit

    out = {
        "observation_uncertainty": uncertainty.METHOD,
        "sensitivities": sensitivities.METHOD,
        "shocks": shocks.METHOD,
        "study_a_pit": pit.METHOD,
        "inflation_study": inflation.METHOD,
    }
    for mod, name in (
        ("macro_lab.financial_conditions", "financial_conditions"),
        ("macro_lab.global_view", "global"),
        ("macro_lab.research.household", "household_study"),
    ):
        try:
            m = __import__(mod, fromlist=["METHOD"])
            out[name] = getattr(m, "METHOD", getattr(m, "METHODOLOGY_VERSION", "unknown"))
        except ImportError:
            pass
    return out


FACT_KEYS = [
    ("GDP", "qoq_saar_pct", "{v:.1f}% SAAR q/q"),
    ("PCE_CORE", "yoy_pct", "{v:.1f}% y/y"),
    ("CPI", "yoy_pct", "{v:.1f}% y/y"),
    ("PAYROLLS", "avg3m_chg", "{v:+.0f}k/month (3m avg)"),
    ("UNRATE", "value", "{v:.1f}%"),
    ("EFFR", "value", "{v:.2f}%"),
    ("UST10Y", "value", "{v:.2f}%"),
    ("TIPS10Y", "value", "{v:.2f}%"),
    ("MORTGAGE30", "value", "{v:.2f}%"),
    ("SAVING_RATE", "value", "{v:.1f}%"),
]


def research_records(store: Store, a: dict, base: dict, stamp: str, gen) -> list[Record]:
    """v2 records: observed facts, signals, scenarios, historical findings, limitations, methodology status."""
    from macro_lab import scenarios, signals
    from macro_lab import uncertainty as U

    try:
        unc = {(r["series_key"], r["measure"]): r for r in U.current_ranges(store)}
    except Exception:  # noqa: BLE001 - no vintages in this store
        unc = {}
    out: list[Record] = []
    for key, measure, disp in FACT_KEYS:
        ev = _snap_ev(a, key, measure, disp)
        if ev is None:
            continue
        u = unc.get((key, measure))
        out.append(
            Record(
                **base,
                record_id=f"us-fact-{key.lower()}-{stamp}",
                record_type="observation",
                content_class="fact",
                desk="observations",
                title=f"{key}: {ev.display}",
                summary=f"Latest stored value for {key} ({measure}), period {ev.period}; vintage kind {ev.vintage_kind}. "
                "Observed data, subject to revision.",
                evidence_references=[ev],
                contradictory_evidence=[],
                qualitative_confidence="not_assessed",
                horizon="as published",
                affected_asset_classes=[],
                suggested_research_actions=[],
                uncertainty=_unc(u) if u and _same_period(u["period"], ev.period) else None,
            )
        )
    for r in signals.evaluate_all(store):
        d = r.definition
        if r.data_period is None:
            continue
        out.append(
            Record(
                **base
                | {
                    "expiry_basis": "signal state: superseded by the next export or the next release of "
                    + ", ".join(d.indicators)
                },
                record_id=f"us-signal-{d.signal_id.lower()}-{stamp}",
                record_type="signal",
                content_class="experimental_signal"
                if d.signal_class == "experimental"
                else "descriptive_assessment",
                desk="signals",
                title=f"{d.title}: {r.state}",
                summary=f"Trigger: {d.trigger} Interpretation: {d.interpretation} Invalidation: {d.invalidation}",
                evidence_references=[
                    EvidenceRef(
                        indicator=e["series_key"],
                        measure=e["field"],
                        value=e["value"],
                        display=str(e["value"]),
                        period=e["period"],
                        source="derived",
                        first_seen_at=None,
                        vintage_kind=None,
                    )
                    for e in r.evidence
                ],
                contradictory_evidence=r.contradictory,
                qualitative_confidence="low",
                horizon=d.horizon,
                affected_asset_classes=[],
                suggested_research_actions=[d.outcome_rule] if d.outcome_rule else [],
                validation_status=d.validation_status,
                allocation_use="never_direct",
            )
        )
    for sc in scenarios.assess(store):
        conds = sc["conditions"]
        out.append(
            Record(
                **base,
                record_id=f"us-scenario-{sc['scenario_id']}-{stamp}",
                record_type="scenario",
                content_class="hypothetical_scenario",
                desk="scenarios",
                title=f"Scenario: {sc['title']}",
                summary=f"{sc['scenario'].assumptions} Conditions currently supported {sc['supports']}, contradicted "
                f"{sc['contradicts']}, unavailable {sc['unavailable']} (a count, not a probability). "
                f"Would strengthen: {sc['scenario'].strengthen} Would weaken: {sc['scenario'].weaken}",
                evidence_references=[],
                contradictory_evidence=[
                    f"{c['condition']}: {c['evidence']}" for c in conds if c["result"] == "contradicts"
                ],
                qualitative_confidence="not_assessed",
                horizon="conditional; no time horizon or probability",
                affected_asset_classes=[],
                suggested_research_actions=[
                    f"Supporting: {c['condition']} ({c['evidence']})"
                    for c in conds
                    if c["result"] == "supports"
                ],
            )
        )
    try:
        rows = store.con.execute(
            "SELECT study_id, title, created_at, methodology_version, path, payload FROM research_results r "
            "WHERE created_at = (SELECT max(created_at) FROM research_results x WHERE x.study_id = r.study_id) "
            "ORDER BY study_id"
        ).fetchall()
    except Exception:  # noqa: BLE001 - table absent in a read-only store that predates v0.3
        rows = []
    for sid, title, created, mv, path, payload in rows:
        p = json.loads(payload)
        findings = [f["text"] for f in p["findings"] if f["kind"] != "limitation"]
        out.append(
            Record(
                **base
                | {
                    "expires_at": _iso(pd.Timestamp(created) + RESEARCH_TTL),
                    "expiry_basis": "historical research: valid until the study is rerun, its methodology changes, "
                    "or 92 days pass",
                    "methodology_version": mv,
                },
                record_id=f"us-study-{sid}-{pd.Timestamp(created):%Y%m%dT%H%M%S}",
                record_type="historical_finding",
                content_class="historical_research",
                desk="historical research",
                title=title,
                summary=p["summary"] + f" Full study: {path}.",
                evidence_references=[],
                contradictory_evidence=p["limitations"][:4],
                qualitative_confidence="low",
                horizon="historical (descriptive); not predictive",
                affected_asset_classes=[],
                suggested_research_actions=p["next_steps"] + findings[:2],
                validation_status="historical_descriptive",
            )
        )
    lims = [
        (
            "asset-prices",
            "Asset prices and returns are not ingested; cross-asset links are documented mechanisms, "
            "not tested relationships.",
        ),
        (
            "consensus",
            "No consensus or market-implied expectations are available; surprises cannot be measured.",
        ),
        (
            "revisions",
            "Current-condition records use latest data, which are revised; first-release vintages are "
            "stored separately for research (release_vintages).",
        ),
        (
            "credit-spreads",
            "Corporate credit spreads, term-premium estimates and household balance sheets are not ingested.",
        ),
    ]
    for lid, text in lims:
        out.append(
            Record(
                **base,
                record_id=f"us-limitation-{lid}-{stamp}",
                record_type="limitation",
                content_class="limitation",
                desk="data coverage",
                title=f"Limitation: {lid}",
                summary=text,
                evidence_references=[],
                contradictory_evidence=[],
                qualitative_confidence="not_assessed",
                horizon="until resolved",
                affected_asset_classes=[],
                suggested_research_actions=[],
            )
        )
    out.append(
        Record(
            **base
            | {"expires_at": _iso(gen + RESEARCH_TTL), "expiry_basis": "until methodology versions change"},
            record_id=f"us-methodology-{stamp}",
            record_type="methodology_status",
            content_class="methodology",
            desk="methodology",
            title="Methodology versions and validation status",
            summary="; ".join(f"{k}={v}" for k, v in methodology_versions(a).items())
            + ". Assessments are deterministic rules (docs/methodology.md). No signal or study is validated as "
            "predictive; experimental signals are under forward evaluation (signal_evaluations).",
            evidence_references=[],
            contradictory_evidence=[],
            qualitative_confidence="not_assessed",
            horizon="n/a",
            affected_asset_classes=[],
            suggested_research_actions=[],
        )
    )
    return out


def _same_period(iso: str, display: str | None) -> bool:
    """'2026-07-01' vs display forms '2026-Q3' / '2026-07' / '2026-07-01'."""
    if not display:
        return False
    t = pd.Timestamp(iso)
    return display in (iso, f"{t:%Y-%m}", f"{t.year}-Q{(t.month - 1) // 3 + 1}")


def _unc(r: dict) -> Uncertainty:
    return Uncertainty(
        label=r["label"],
        release_stage=r["release_stage"],
        range80=list(r["range80"]),
        range90=list(r["range90"]),
        historical_bias_mean=r["historical_bias_mean"],
        n_periods=r["n_periods"],
        oos_coverage_80=r["oos_coverage_80"],
        methodology_version=r["methodology_version"],
    )


def v3_records(store: Store, base: dict, stamp: str, gen) -> tuple[list[Record], Coverage]:
    """v3: observation uncertainty, shocks, sensitivity assumptions, international and financial conditions."""
    from macro_lab import sensitivities as SE
    from macro_lab import shocks as SH
    from macro_lab import uncertainty as U

    out: list[Record] = []
    research = base | {"expires_at": _iso(gen + RESEARCH_TTL)}
    for r in U.current_ranges(store):
        out.append(
            Record(
                **base
                | {
                    "methodology_version": U.METHOD,
                    "expiry_basis": f"superseded by the next release of {r['series_key']} or the next export",
                },
                record_id=f"us-uncertainty-{r['series_key'].lower()}-{r['measure']}-{stamp}",
                record_type="observation_uncertainty",
                content_class="fact",
                desk="observation uncertainty",
                title=f"{r['indicator']}: {r['value']:.2f} with historical revision range",
                summary=f"{r['indicator']} for {r['period']} (release stage {r['release_stage']}): {U.fmt_range(r, 2)}. "
                f"Past stage-{r['release_stage']} estimates were revised by {r['historical_bias_mean']:+.2f}pp on average "
                f"(n = {r['n_periods']}). {r['label']}.",
                evidence_references=[
                    EvidenceRef(
                        indicator=r["series_key"],
                        measure=r["measure"],
                        value=r["value"],
                        display=f"{r['value']:.2f}",
                        period=r["period"],
                        source="bea",
                        first_seen_at=None,
                        vintage_kind=None,
                    )
                ],
                contradictory_evidence=[],
                qualitative_confidence="not_assessed",
                horizon="as published",
                affected_asset_classes=[],
                suggested_research_actions=[],
                uncertainty=_unc(r),
                allocation_use="never_direct",
            )
        )
    for sh in SH.assess(store):
        out.append(
            Record(
                **research
                | {
                    "methodology_version": SH.METHOD,
                    "expiry_basis": "hypothetical; conditions re-tested each export (92-day maximum)",
                },
                record_id=f"us-shock-{sh['shock_id']}-{stamp}",
                record_type="shock",
                content_class="hypothetical_scenario",
                desk="scenarios",
                title=f"Shock: {sh['title']}",
                summary=f"{sh['assumptions']} Mechanisms: {', '.join(sh['mechanisms'])}. Sensitivities (arithmetic, "
                f"not forecasts): {' | '.join(sh['sensitivities'])}. Offsets: {' '.join(sh['offsets'])} Observable "
                f"conditions: {sh['supporting']} supporting, {sh['not_supporting']} not supporting, "
                f"{sh['invalidating']} invalidating, {sh['unavailable']} unavailable (counts, not probabilities).",
                evidence_references=[],
                contradictory_evidence=[
                    f"{c['condition']}: {c['evidence']}"
                    for c in sh["conditions"]
                    if c["result"] == "invalidates"
                ],
                qualitative_confidence="not_assessed",
                horizon="conditional; no time horizon or probability",
                affected_asset_classes=[a for a in sh["assets"] if a in ASSET_CLASSES],
                suggested_research_actions=sh["limitations"],
            )
        )
    for asset, inputs in SE.REQUIRED_INPUTS.items():
        out.append(
            Record(
                **research
                | {
                    "methodology_version": SE.METHOD,
                    "expiry_basis": "until the sensitivity methodology changes",
                },
                record_id=f"us-sensitivity-{asset}-{stamp}",
                record_type="sensitivity_assumption",
                content_class="sensitivity_assumption",
                desk="cross-asset sensitivities",
                title=f"Sensitivity inputs: {asset}",
                summary=f"Deterministic sensitivities for {asset} require: {', '.join(inputs)}. Calculations hold all "
                "other inputs fixed and are not forecasts; Treasury yields do not mechanically determine prices. See "
                "research/reports/sensitivities/ for worked examples on current rates.",
                evidence_references=[],
                contradictory_evidence=[],
                qualitative_confidence="not_assessed",
                horizon="n/a",
                affected_asset_classes=[asset] if asset in ASSET_CLASSES else [],
                suggested_research_actions=[],
            )
        )
    geos, missing = ["US"], []
    try:
        from macro_lab import global_view as G

        for rec in G.export_rows(store):
            geos.append(rec["geography"])
            missing += rec.get("missing", [])
            out.append(
                Record(
                    **base
                    | {
                        "methodology_version": G.METHOD,
                        "geography": rec["geography"],
                        "expiry_basis": "current conditions: superseded by the next export",
                    },
                    record_id=f"{rec['geography'].lower()}-international-{stamp}",
                    record_type="international_assessment",
                    content_class="descriptive_assessment",
                    desk="international",
                    title=rec["title"],
                    summary=rec["summary"],
                    evidence_references=[EvidenceRef(**e) for e in rec["evidence"]],
                    contradictory_evidence=rec.get("caveats", []),
                    qualitative_confidence="not_assessed",
                    horizon="current conditions (latest releases)",
                    affected_asset_classes=[],
                    suggested_research_actions=[],
                )
            )
    except ImportError:
        missing.append("international assessments (module unavailable)")
    try:
        from macro_lab import financial_conditions as FC

        for rec in FC.export_rows(store):
            out.append(
                Record(
                    **base
                    | {
                        "methodology_version": FC.METHOD,
                        "expiry_basis": "current conditions: superseded by the next export",
                    },
                    record_id=f"us-fincond-{rec['dimension']}-{stamp}",
                    record_type="financial_conditions_dimension",
                    content_class="descriptive_assessment",
                    desk="financial conditions",
                    title=rec["title"],
                    summary=rec["summary"],
                    evidence_references=[EvidenceRef(**e) for e in rec["evidence"]],
                    contradictory_evidence=rec.get("unavailable", []),
                    qualitative_confidence="not_assessed",
                    horizon="current conditions (latest releases)",
                    affected_asset_classes=[],
                    suggested_research_actions=[],
                )
            )
    except (ImportError, AttributeError):
        missing.append("financial conditions dimensions (module unavailable)")
    return out, Coverage(geographies=sorted(set(geos)), missing=sorted(set(missing)))


def export_dir() -> Path:
    return config.REPO_ROOT / "exports" / "capital-lab"


def write(
    store: Store, a: dict, tensions: list[dict], hyp_rows: list[dict], directory: Path | None = None
) -> str:
    ex = build(store, a, tensions, hyp_rows)
    content = json.dumps(ex.model_dump(), indent=2, ensure_ascii=False) + "\n"
    stamp = datetime.fromisoformat(ex.generated_at).strftime("%Y-%m-%dT%H%MZ")
    d = directory or export_dir()
    path = write_unique(d, f"{stamp}-macro-export-v3", content, ".json")
    import hashlib

    entry = {
        "path": Path(path).name,
        "sha256": hashlib.sha256(content.encode()).hexdigest(),
        "schema_name": ex.schema_name,
        "schema_version": ex.schema_version,
        "generated_at": ex.generated_at,
        "expires_at": ex.expires_at,
        "records": len(ex.records),
    }
    with open(Path(d) / "index.jsonl", "a", encoding="utf-8") as fh:  # append-only discovery index
        fh.write(json.dumps(entry) + "\n")
    store.record_report(
        f"export-{Path(path).stem}-{ex.source_assessment_id}",
        "export",
        rel(path),
        content,
        a["data_as_of"],
        a["methodology_version"],
    )
    return rel(path)


def json_schema() -> dict:
    return Export.model_json_schema()
