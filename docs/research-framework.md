# Research framework, studies, signals, scenarios and cross-asset transmission (v0.3)

A deliberately small framework for reproducible macro research. It is **not** a general quantitative platform:
there is no backtesting, portfolio construction or asset-return modelling here (use dedicated tools for those).
Everything is advisory research.

## Framework (`src/macro_lab/research/`)

| Piece | Where | What it does |
|---|---|---|
| `Study` | `framework.py` | Declares study id, question, window, **vintage mode**, analysis kind and methodology version |
| `StudyResult` | `framework.py` | Summary, findings with evidence references, tables, sample sizes, sensitivity, limitations, next steps, inputs SHA-256 |
| `persist` | `framework.py` | Writes `research/studies/<date>-<id>.md` and `research/studies/data/<UTC>-<id>.json` (never overwritten; `-2`, `-3` suffixes) and appends a row to `research_results` and `reports` |
| Tools | `tools.py` | Aligned transformed frames, complete-quarter aggregation, episodes, forward changes, event studies vs unconditional distribution, lead/lag correlations, OLS with Newey–West (HAC) errors, descriptive stats, NBER recession quarters |
| Studies | `studies.py` | Studies A–D (`ALL`) |
| Revision study | `revisions.py` | First-release vs later estimates from `release_vintages` |

**Vintage modes.** `latest` = today's revised data (descriptive history: what happened by today's measurement, not
what was known then). `real_time` = values as first published (BEA archive vintages). `mixed` = both, compared
explicitly. Every rendered study states which applies, and every study states that historical relationships are not
evidence of predictive power.

**Reproducibility.** Inputs are fingerprinted (`inputs_fingerprint`: SHA-256 of the period/value data of every
input series plus the methodology id). Rerunning a study on the same store reproduces the same numbers; a new run
is a new file and a new `research_results` row.

Commands: `uv run macro study A|B|C|D|revisions|all [--no-save]`. Notebook use: import the same functions
(`from macro_lab.research import studies, tools`), see `notebooks/README.md`.

## Studies (methodology `historical-studies-v1`)

Episode definitions use each series' own historical percentiles or sign rules, and every study reports a
sensitivity grid over those choices (percentile, floor, pandemic inclusion). Outcomes are compared with the
unconditional distribution, and where mean reversion is plausible, with a matched control group.

| Study | Question | Data and window | Key limitation |
|---|---|---|---|
| A `growth-employment-divergence` | Strong output with weak payroll growth: what followed? | GDP, payrolls, unemployment, nonfarm business productivity/output/hours, equipment & IPP contributions; 1971– | Revised data; episodes overlap recoveries |
| B `household-spending-sustainability` | Spending above income with low saving: did consumption slow? | Quarterly real PCE, real DPI, saving rate (1947–), consumer credit, delinquency, payrolls, GDP | No debt-service, gross borrowing, wealth or distribution data |
| C `inflation-persistence` | Do core PCE accelerations persist or reverse? | Core/headline PCE, PCE goods/services/housing prices, AHE, ULC; 1960– | Regime mixing; overlapping outcomes |
| D `real-yield-driven-rises` | Real-yield-led long-yield rises: what followed? | 10y nominal and TIPS, payrolls, core PCE, starts, mortgage rates, policy range; 2003– | Short TIPS history, few episodes, no term premium |
| Revisions `gdp-pce-revisions` | How large are revisions; are they larger near turning points? | BEA archive release vintages | Archive coverage; payroll vintages not available |

Results and their latest runs are listed in `research/studies/`. Findings are summarized in the research journal.

## Signals (methodology `signals-v1`, `src/macro_lab/signals.py`)

Each signal records: id, title, class (`descriptive` or `experimental`), trigger definition, interpretation,
contradictory evidence, horizon, invalidation condition, validation status (`unvalidated`,
`historical_descriptive`, `forward_tracking`), evidence values with periods, data period, observation time and
methodology version.

Trigger rules avoid arbitrary cut-offs: sign rules (3m annualized vs y/y; curve sign; decomposition sign), a
series' own historical percentiles (GDP–payroll gap, saving rate vs trailing 10 years), or rules with a published
author threshold (Sahm rule 0.50pp).

Persistence:
- `signal_observations` (append-only): one row per signal and data period, plus a new row when the state for that
  period changes. Written by `macro signals`, `macro research` and every scheduled run.
- `signal_evaluations` (append-only): after the horizon has elapsed, the outcome of an **active** signal observed
  forward by this lab is recorded once (currently defined for `SIG-INFL-MOMENTUM`: did core PCE 12-month inflation
  rise over 6 months). Forward evaluations are the only route to `forward_tracking` status; no signal is validated
  as predictive.

Signals are not trade, allocation or timing recommendations, and exports label experimental signals as such.

## Scenarios (methodology `scenarios-v1`, `src/macro_lab/scenarios.py`)

Four hypothetical scenarios (expansion with persistent inflation, soft landing, slowdown/recession, stagflation),
each with assumptions, growth, inflation, labor, policy, nominal and real rates, credit/liquidity, transmission,
what would strengthen and weaken it, and six explicit conditions checked against current data. The output is a
**count** of supported/contradicted/unavailable conditions, never a probability (conditions are unweighted,
overlapping and judged on revisable data). Condition reference points (2% growth, 2.5% core PCE, 0.3pp Sahm, +10%
claims) are classification aids, not estimated thresholds. No asset-return forecasts.

## Cross-asset transmission (methodology `cross-asset-v1`, `src/macro_lab/cross_asset.py`)

Six mechanisms (real discount rate, policy rate/cash yield, inflation and real value, credit availability,
system liquidity, growth/labor income) mapped to eleven asset classes (public equities, fixed income, cash, crypto,
residential and commercial real estate, private businesses, collectibles, precious metals, watches/alternatives,
human capital/technology). Each mechanism has theory, empirical evidence (published literature cited by author and
year; no invented effect sizes), limitations, and per-asset considerations, offsetting effects and a qualitative
confidence in the **mechanism**. The current state of each channel comes from stored data only.

Asset prices and returns are **not ingested** (no permitted free source verified), so links are documented
hypotheses, not tested relationships; nothing is fabricated. Asset-level research stays in the asset labs.

## Reports

`macro research` (and the scheduled weekly run) writes `research/reports/{signals,scenarios,cross-asset}/<UTC>-*.md`.
`macro signals`, `macro scenarios`, `macro cross-asset` print the same content without saving (signals still
records new states unless `--no-save`).
