# Advisory export (`capital-lab.macro-research-export`, schema v3.0.0)

A versioned JSON hand-off from Macro Research Lab to a downstream tool (a dashboard, notebook or personal
portfolio-research system). **Advisory only.** Nothing in it is an allocation instruction, target weight, trade
order or investment-policy change, and the strict schema (`extra="forbid"`) cannot carry one. This repository
writes under `exports/capital-lab/` and never writes into any other system.

The schema name and directory keep their original identifiers (`capital-lab…`; the first consumer was the
author's private portfolio-research tool) so that existing files stay valid; nothing here depends on that tool.

- Model: `src/macro_lab/export.py`. JSON Schema: `docs/schemas/capital-lab-export-v3.schema.json` (current); v2/v1
  schemas remain for older files.
- Produce: `uv run macro export`, `macro weekly`, and the scheduled weekly run (Fridays 18:00 ET).
- Files: `exports/capital-lab/<UTC timestamp>-macro-export-v3.json`, never overwritten.
- Example composition (author's first v3 export, 95 records): observation 10, historical_finding 10, shock 9,
  assessment 7, cross_asset_observation 7, signal 7, observation_uncertainty 7, catalyst 6, sensitivity_assumption 6,
  international_assessment 5, risk 4, scenario 4, limitation 4, financial_conditions_dimension 4, hypothesis 3,
  financing_conditions 1, methodology_status 1. `allocation_use`: 57 never_direct, 38 context_only.

## v3 integration contract

**Discovery.** Read the last line of `exports/capital-lab/index.jsonl` (append-only; one JSON object per export:
`path`, `sha256`, `schema_name`, `schema_version`, `generated_at`, `expires_at`, `records`). Verify the file's
SHA-256 against the index entry. Fallback when the index is absent: the lexicographically greatest file name matching
`*-macro-export-v*.json` (names start with a sortable UTC timestamp).

**Compatibility.** Accept `schema_name == "capital-lab.macro-research-export"` with major version `3`; reject other
majors (v3 is a breaking change: new geographies, required `allocation_use` and `coverage`). Validate against the
JSON Schema. Minor versions (3.y) only add optional fields or enum values; ignore unknown enum values safely by
treating the record as `never_direct`.

**Timestamp formats.** `generated_at`, `assessment_timestamp` and `index.jsonl` `generated_at` are UTC written as
`YYYY-MM-DD HH:MM:SS` without a zone suffix (format inherited from v2); every `expires_at` is ISO-8601 with `Z`.
Parse both as UTC.

**Freshness and expiry.** The envelope `expires_at` is `generated_at` + 8 days (weekly cadence plus slack). Every
record also carries `expires_at` and `expiry_basis`; historical research, shocks and sensitivity assumptions expire
after 92 days, catalysts at the scheduled release time. A record past its `expires_at` is stale individually.

**Failure behaviour.** If the newest export is missing, unreadable, fails validation, has an unknown major version,
or is past its `expires_at`: macro context is *unavailable*. Do not silently fall back to an older export, do not
infer or interpolate values, and show the gap to the user. (`failure_behavior` in the envelope repeats this.)

**Evidence references.** `evidence_references` give indicator key, measure, value, display text, period, source
and, for facts, `first_seen_at`/`vintage_kind`. Treat them as citations: show them with the record.

**Missing coverage.** `coverage.geographies` lists the economies present; `coverage.missing` lists components that
could not be produced in this export. `limitation` records describe standing gaps (no asset prices, no consensus,
no licensed credit spreads, payroll vintages missing).

**Content classes** (`content_class`) separate:

| Class | Meaning | `allocation_use` |
|---|---|---|
| `fact` | Observed value as published (and `observation_uncertainty` records) | context_only (uncertainty records: never_direct) |
| `descriptive_assessment` | Deterministic interpretation of current data (desks, financing conditions, international assessments, financial-conditions dimensions) | context_only |
| `historical_research` | Reproducible study result on historical data | never_direct |
| `experimental_signal` | Condition under forward test (all `signal` records are never_direct) | never_direct |
| `hypothetical_scenario` | Scenario or shock with condition counts and arithmetic sensitivities | never_direct |
| `sensitivity_assumption` | Inputs and method for deterministic sensitivities | never_direct |
| `research_hypothesis`, `scheduled_event`, `limitation`, `methodology` | as in v2 | never_direct |
| `validated_methodology` | Reserved for methodologies validated out of sample — **none exist**; no record uses it | — |

**`allocation_use`.** `never_direct` records must never directly influence allocation (the schema rejects a
never-direct class marked otherwise). `context_only` records may inform a human's research context but must not be
converted mechanically into weights or orders either. The envelope field `never_allocation_inputs` lists fields and
record kinds that must never directly influence allocation: never-direct records, `qualitative_confidence`,
scenario/shock condition counts, uncertainty ranges, `affected_asset_classes`, and sensitivity results.

**Experimental research.** Signals, shocks, scenarios and studies are research artefacts. Display them labelled with
their class and `validation_status`; never rank, score or aggregate them into a composite.

**New in v3:**
- `geography` ∈ US, EA, GB, JP, CA, CN, GLOBAL; `international_assessment` records (one per economy, descriptive,
  with methodology caveats; no ranking or global score).
- `observation` records carry `uncertainty` where BEA revision history exists: `range80`/`range90` are empirical
  historical revision ranges from the same release stage, with out-of-sample coverage (`oos_coverage_80`). They are
  NOT confidence intervals; coverage was below nominal for most indicators.
- `observation_uncertainty`, `shock`, `sensitivity_assumption`, `financial_conditions_dimension` record types.
- Envelope: `compatibility`, `failure_behavior`, `never_allocation_inputs`, `coverage`.

## Inputs a future portfolio-sensitivity integration would need (not implemented; requires approval)

Sensitivities are computed here only on labelled hypothetical inputs (`src/macro_lab/sensitivities.py`,
`REQUIRED_INPUTS`). A future, approved integration would have the consumer (not this lab) apply the same formulas to
its own holdings data: bond coupon/maturity/frequency/yield/spread duration; equity cash flow, ERP and growth
assumptions; mortgage principal/rate/term/reset dates; CRE NOI, cap rate, loan terms and DSCR covenant; private
business EBITDA, multiple, leverage, rate type, capex, taxes, amortization; alternatives' value, holding and
transaction costs and time to sell. Macro Research Lab would never receive or store holdings.

---

# Previous version: v2.0.0


A versioned JSON hand-off from Macro Research Lab to a downstream consumer. **Advisory only**: records describe evidence,
assessments, research results and hypothetical scenarios. The schema forbids unknown fields (`extra="forbid"`), so
allocation instructions, target weights, trade orders or investment-policy changes cannot be added without a new
schema version; a test asserts no such field exists. This repository writes files under `exports/capital-lab/`
and never writes into any consumer.

- Model: `src/macro_lab/export.py` (pydantic). JSON Schemas: `docs/schemas/capital-lab-export-v2.schema.json`
  (current), `docs/schemas/capital-lab-export-v1.schema.json` (v1 files, still valid against it).
- Produce: `uv run macro export` (also written by `macro weekly` and by the scheduled weekly run).
- Files: `exports/capital-lab/<UTC timestamp>-us-macro-export-v2.json`, never overwritten, each registered in the
  `reports` table with its SHA-256. v1 files keep their `-v1` names.
- Example composition (author's first v2 export, 66 records): 10 facts, 7 assessments, 7 cross-asset, 6 catalysts,
  5 risks, 5 historical findings, 7 signals, 4 scenarios, 4 limitations, 3 hypotheses, 1 financing conditions,
  1 methodology status.

## Integration spec for consumers (v2)

**1. Accept or reject.** Accept only `schema_name == "capital-lab.macro-research-export"` with a known major
version (`2`). Validate against the JSON Schema. Reject if `advisory_only` is not `true`.

**2. Freshness and expiry.** Every record has `expires_at` (UTC) and `expiry_basis`; the export has `expires_at`
too. After `expires_at`, treat the record as stale: display it as historical context only, never as current.

| Record type | Expiry |
|---|---|
| observation, assessment, financing_conditions, risk, cross_asset_observation, signal, scenario, hypothesis, limitation | generated_at + 8 days (superseded by the next weekly export) |
| catalyst | the release's scheduled time |
| historical_finding | study run time + 92 days, or earlier if a newer export carries a newer run of the same study |
| methodology_status | generated_at + 92 days, or when `methodology_versions` changes |

`freshness.data_as_of` is when the newest underlying observation was stored; `freshness.stale_or_missing_inputs`
lists inputs that are not current.

**3. Separate kinds of content with `content_class`.** Consumers must not mix these in one list without labels:

| `content_class` | Meaning | How to treat it |
|---|---|---|
| `fact` | Observed value as published, with `vintage_kind` and `first_seen_at` | Data; subject to revision |
| `descriptive_assessment` | Deterministic interpretation of current data (desk assessments, financing conditions, risk flags, descriptive signals) | Context; qualitative confidence, not a probability |
| `experimental_signal` | Documented condition under forward test | Never as an input to decisions; `validation_status` says how far it is validated (`historical_descriptive`, `forward_tracking`) |
| `historical_research` | Result of a reproducible study on historical (mostly revised) data | Background; not predictive |
| `hypothetical_scenario` | Conditional narrative with condition counts | Not a forecast; counts are not probabilities |
| `research_hypothesis` | Frozen hypothesis and current status | Track over its horizon |
| `scheduled_event` | Agency release calendar entry | Calendar; no consensus available |
| `limitation` | Known coverage gaps for this export | Show alongside any summary |
| `methodology` | Versions of every methodology used | Audit; compare across exports |

**4. Validation status.** `unvalidated` (machine-generated), `historical_descriptive` (described on history only),
`forward_tracking` (forward evaluations accumulating), `reviewed`, `superseded`. Nothing is validated as predictive.

**5. Identity.** `record_id` is unique within a file and stable for the same topic and assessment timestamp;
use (`record_type`, topic part of `record_id`) to follow a topic across exports. `methodology_versions` in the
envelope lists the version of each component.

**6. What a consumer must not do.** Convert records into weights, orders or policy changes automatically; treat
signals or scenario counts as probabilities or forecasts; present revised data as what was known at the time.

## Changes from v1

- Added `content_class`, `expires_at`, `expiry_basis` (records) and `expires_at`, `methodology_versions` (envelope).
- New record types: `observation`, `signal`, `scenario`, `historical_finding`, `limitation`, `methodology_status`.
- Validation status adds `historical_descriptive`, `forward_tracking`.
- Asset classes now follow the cross-asset framework: `public_equities, fixed_income, cash, crypto,
  residential_real_estate, commercial_real_estate, private_businesses, collectibles, precious_metals,
  watches_alternatives, human_capital`.

---

# Reference: v1 field descriptions (still accurate for shared fields)

## Envelope

| Field | Meaning |
|---|---|
| `schema_name`, `schema_version` | `capital-lab.macro-research-export`, `1.0.0` |
| `producer` | `macro-research-lab` |
| `generated_at` | UTC time the file was produced |
| `source_assessment_id`, `inputs_sha256` | The assessment the records come from and the fingerprint of its inputs (reproducible with `macro report --as-of`) |
| `advisory_only` | Always `true` (the schema rejects anything else) |
| `disclaimer` | Advisory-use statement |
| `records` | List of records (below) |

## Record fields (all record types)

| Field | Meaning |
|---|---|
| `schema_version`, `producer` | As above, repeated per record |
| `record_id` | Stable ID: `us-<type>-<topic>-<assessment timestamp>` |
| `record_type` | `assessment` · `financing_conditions` · `risk` · `hypothesis` · `catalyst` · `cross_asset_observation` |
| `assessment_timestamp` | When the source assessment was created (UTC) |
| `geography` | `US` |
| `desk` | Research desk (e.g. `E. Credit & financial conditions`) |
| `methodology_version` | e.g. `us-observatory-v0.2` |
| `title`, `summary` | Plain-language statement |
| `evidence_references` | Indicator, measure, value, display, period, source, `first_seen_at` (when this lab first stored it; an upper bound on publication), `vintage_kind` (`backfill` = latest-vintage history, `new`, `revision`) |
| `contradictory_evidence` | Observations that cut against the summary |
| `freshness` | `data_as_of` and stale or missing inputs |
| `qualitative_confidence` | `low` / `medium` / `high` / `not_assessed`; not a probability |
| `horizon` | Time frame the record refers to |
| `affected_asset_classes` | Subset of `public_equities, fixed_income, cash, real_estate, private_markets, collectibles, crypto, alternatives, human_capital`; links are hypotheses |
| `suggested_research_actions` | Research to do next, never trades |
| `validation_status` | `unvalidated` (machine-generated) · `reviewed` · `superseded` |

## Record types and rules

- **assessment**: one per desk that has enough data (summary = condition + interpretation; confidence as in
  `docs/methodology.md`).
- **cross_asset_observation**: the desk's asset-class notes, always `low` confidence and horizon "research
  hypothesis; untested".
- **financing_conditions**: monetary + credit evidence. Its confidence is the lower of the two desks.
- **risk**: deterministic flags that are active when:
  - `inflation-persistence`: core PCE y/y ≥ 3.0% and 3m annualized ≥ y/y − 0.5pp
  - `household-saving-drawdown`: saving rate down ≥ 0.5pp over 12 months
  - `real-rate-repricing`: 10y TIPS yield up ≥ 50bp over 12 months
  - `housing-contraction`: housing starts (3m avg) y/y ≤ −5%
  - `labor-deterioration`: Sahm indicator ≥ 0.30pp or initial claims (4-week avg) y/y ≥ 10%
  - research tensions with status `unresolved`
- **hypothesis**: H1–H3 with current status, original definition and definition fingerprint.
- **catalyst**: linked releases in the next 14 days (scheduled time and basis; no consensus).

## Example (excerpt of the first real export)

```json
{
  "schema_name": "capital-lab.macro-research-export",
  "schema_version": "1.0.0",
  "producer": "macro-research-lab",
  "generated_at": "2026-12-17 23:35:01",
  "source_assessment_id": "us-observatory-20261217T233500",
  "inputs_sha256": "33c242ebc10d19c146a01d04be3506febd3c9b551ae567e9a1398bf5a3fa924c",
  "advisory_only": true,
  "disclaimer": "Advisory research context only. Contains no allocation instructions, trade orders or investment-policy changes. Mechanisms and asset-class links are hypotheses requiring validation.",
  "records": [
    {
      "schema_version": "1.0.0",
      "producer": "macro-research-lab",
      "record_id": "us-financing-20261217T233500",
      "record_type": "financing_conditions",
      "assessment_timestamp": "2026-12-17 23:35:00",
      "geography": "US",
      "desk": "E. Credit & financial conditions",
      "methodology_version": "us-observatory-v0.2",
      "title": "US financing conditions",
      "summary": "Target range 4.00-4.25%, raised +50bp over 12 months. Financing costs elevated: 10y 4.90%, curve +19bp, mortgages 7.15%. Financial conditions are tight in price terms (real yields, mortgage rates) and banks are tightening standards; corporate credit-spread evidence is missing.",
      "evidence_references": [
        {
          "indicator": "FFR_UPPER",
          "measure": "value",
          "value": 4.25,
          "display": "4.25%",
          "period": "2026-12-10",
          "source": "fed",
          "first_seen_at": "2026-12-17 18:51:23",
          "vintage_kind": "backfill"
        },
        {
          "indicator": "EFFR",
          "measure": "value",
          "value": 4.14,
          "display": "4.14%",
          "period": "2026-12-15",
          "source": "fed_ddp",
          "first_seen_at": "2026-12-17 20:43:21",
          "vintage_kind": "backfill"
        }
      ],
      "contradictory_evidence": [
        "Curve positively sloped (+19bp): no inversion-type stress signal."
      ],
      "freshness": {
        "data_as_of": "2026-12-17 20:43:21",
        "stale_or_missing_inputs": [
          "PRODUCTIVITY: unavailable",
          "ULC: unavailable",
          "…"
        ]
      },
      "qualitative_confidence": "medium",
      "horizon": "current conditions",
      "affected_asset_classes": [
        "fixed_income",
        "cash",
        "real_estate",
        "private_markets"
      ],
      "suggested_research_actions": [
        "Is the long end driven by real growth expectations, term premium or supply?",
        "What path do markets price for policy (needs futures/OIS)?",
        "Is the neutral rate higher than in the 2010s?"
      ],
      "validation_status": "unvalidated"
    }
  ]
}
```

## Compatibility

Additive optional fields are a minor version (1.1.0). Removing or renaming fields, or changing a field's meaning,
is a major version. Consumers should reject files whose `schema_name` or major version it does not know.
