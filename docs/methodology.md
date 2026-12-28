# Methodology

## Point-in-time semantics (store)

Observations are append-only in DuckDB (`data/macro.duckdb`).

| change_kind | Meaning | Point-in-time use |
|---|---|---|
| `backfill` | History loaded at first contact, or an older period seen for the first time | **Latest-vintage only.** Not what was known at the time. |
| `new` | A period later than anything we had, first seen in a routine refresh | `observed_at` is an upper bound on publication time |
| `revision` | A changed value for a period we already had; the prior value is kept | Both vintages are queryable |

- `store.series(key, as_of=ts)` returns the series as we knew it at `ts`. `macro report --as-of ts` reproduces
  an assessment from that state; `inputs_sha256` fingerprints the inputs.
- Historical publication timestamps are **unknown** in v0.1 and shown as such. Backtests on this data must be
  labelled *latest-vintage analysis*, not point-in-time.
- Missing values are NULL (with the source footnote) or absent; never zero, never interpolated.

## Transformations (`transforms.py`)

Computed on a full monthly/quarterly calendar so gaps produce missing changes rather than silently bridging
two periods.

| Profile | Indicators | Measures |
|---|---|---|
| price_index | CPI and components, core CPI, PCE and core PCE prices, PPI final demand | m/m %, 3m and 6m annualized (compound), y/y % |
| level_monthly | real PCE (total, goods, services), real DPI, industrial production, retail sales, consumer credit | m/m %, 3m annualized, y/y % |
| level_quarterly | real and nominal GDP, corporate profits, productivity, unit labor costs | q/q SAAR (compound), y/y % (4 quarters) |
| employment_count | payrolls | m/m net change (k), 3-month average change, y/y % |
| activity_count | housing starts, permits, job openings | m/m %, 3-month average level, y/y % of the 3-month average |
| wage | average hourly earnings | m/m %, 3m annualized, y/y % |
| rate | unemployment rate | 1/3/12-month change (pp), 3m average, Sahm indicator |
| ratio | saving rate, participation, prime-age EPOP, weekly hours, quits rate | 1/3/12-month change, 3m average |
| ratio_quarterly | SLOOS net tightening, consumer delinquency | change vs prior quarter and 4 quarters earlier |
| contribution_quarterly | contributions to real GDP growth (BEA) | level (pp) and 4-quarter average |
| yield_daily | Treasury 3m/2y/5y/10y, 10y TIPS, EFFR, SOFR, 30y mortgage (weekly) | change vs last value on/before the same date 1/3/12 months earlier (bp), 30-day average |
| policy_rate | target range limits | step function from effective dates; 3/12-month change (bp) |
| weekly_count | initial and continuing claims | 4-week average (needs 4 consecutive weeks ≤8 days apart), 13-week % change, y/y % |
| weekly_balance | Fed assets, reserves, TGA, reverse repo | change over 4/13/52 weeks (as-of within 3 days), y/y % |

Growth rates are kept distinct: **levels** (e.g. saving rate), **growth rates** (y/y, m/m), and
**acceleration** (3m annualized vs y/y, the momentum rule below). Real GDP is reported both as **q/q annualized**
(one quarter compounded to an annual rate; volatile, sensitive to inventories and trade) and **y/y** (four
quarters; smoother, slower to turn). They answer different questions and are never mixed in one comparison.

Percentiles are the share of the series' own history (shown with its start date) at or below the latest value.

**Sahm indicator** (Sahm 2019): 3-month average unemployment minus its minimum over the prior 12 months;
threshold 0.50pp. Gap tolerance: across missing months the 3-month average uses ≥2 of 3 months and the prior
minimum ≥9 of 12. Series with missing months are flagged in every report.

## Assessment `us-observatory-v0.1` (superseded; reports kept as written)

Descriptive, deterministic, no composite score, no regime label, no forecast, no recommendation.

- **Momentum direction:** 3m annualized vs y/y. Difference > +0.5pp accelerating, < −0.5pp decelerating,
  else steady. (0.5pp is a judgment band, not an estimated threshold; revisit with data on noise.)
- **Relative growth pace:** latest real GDP y/y vs its trailing 10-year median (±0.5pp band).
- **Hiring trend:** payroll 3-month average change vs 12-month average (±25k band; judgment).
- **Real policy rate (ex-post, approximate):** target midpoint − core PCE y/y.
- **2y vs policy midpoint:** reported in bp with the explicit caveat that it includes a term premium and is not a
  market-implied path.
- **Curve:** 10y − 2y level and 3-month change.
- **Contradiction rules:** cross-indicator tensions (e.g. strong GDP vs weak payrolls, CPI vs PCE direction,
  headline vs core sign, Fed hiking vs falling 2y). They are surfaced, not resolved.
- **Unsupported conclusions:** if any input series is missing, the desk section withholds conclusions and says why.
- Mechanisms and asset-class links are hypotheses for research, never conclusions.

Every report states: data as-of, methodology version, inputs hash, freshness, missing periods, latest-vintage
status, known coverage gaps, source attribution and the BLS-required disclaimer.

## Assessment `us-observatory-v0.2` (`assessment.py`)

Seven independent desks: growth, inflation, labor, household finances, monetary policy, credit and financial
conditions, liquidity. Each states its condition, latest observations and recent changes, historical context,
an evidence table with provenance, supporting and contradictory evidence, interpretation, limitations, a
qualitative confidence and research questions. **No composite score** across desks; a desk may be mixed or
inconclusive.

- **Momentum direction** (unchanged): 3m annualized vs y/y; ±0.5pp band.
- **Historical context:** percentile within the series' own history (start date shown) and trailing 10-year median.
- **Inflation:** headline PCE is the FOMC's longer-run objective measure (2%); core PCE is an indicator of
  underlying inflation. Both are always shown separately. Breadth = how many of four CPI aggregates (shelter,
  services less energy, core goods, energy) are accelerating; "broad" if ≥3. Without component data breadth is
  stated as unknown.
- **Real rates:** the backward-looking proxy (target midpoint − headline or core PCE y/y) and the forward-looking
  market real rate (10y TIPS par yield) are reported separately. **Neither alone establishes whether policy is
  restrictive**: the neutral rate is unobservable. The assessment never labels policy restrictive on this basis.
- **Nominal yields vs inflation-protected yields vs inflation compensation:** 10y nominal = 10y TIPS real + 10y
  inflation compensation. Inflation compensation includes expected inflation, an inflation risk premium and a TIPS
  liquidity premium; it is not called an inflation expectation. Twelve-month changes are decomposed the same way.
- **Curve:** 10y−2y and 10y−3m; no market-implied policy path is derived from yields alone.
- **Household:** real spending vs real disposable income; saving-rate change; consumer credit growth less PCE
  inflation (>1pp = borrowing as a funding source); delinquency change (>0.1pp y/y = contradictory).
- **Labor:** payroll 3m vs 12m average, unemployment 12m change, Sahm indicator, initial claims y/y (>10% =
  contradictory), continuing claims y/y (>5% = contradictory), participation and prime-age EPOP when available.
- **Liquidity:** reserves, TGA, reverse repo and Fed assets described component by component; SOFR−EFFR > 3bp is
  read as funding pressure. No composite liquidity formula.
- **Confidence (qualitative):** low if <60% of the desk's indicators are available, or if contradictory ≥2 or
  ≥ supporting observations; medium if one contradiction or <90% completeness; otherwise high. The reason is
  printed with the label. It is not a probability.
- **Missing inputs:** a desk withholds its assessment when its core series are missing; any other missing input is
  listed under limitations and statements depending on it are omitted.

## Hypotheses (`hypotheses.py`)

Hypotheses are frozen as published (statement, expected outcome, invalidation, creation date, horizon, confidence)
and fingerprinted with SHA-256; tests pin the fingerprints. Operational readings of ambiguous wording are recorded
separately as evaluation rules. Evaluations are appended to `hypothesis_evaluations` only when status or evidence
changes. Statuses: open, on_track, at_risk, invalidated, confirmed, not_confirmed, unresolved.

## Research tensions (`tensions.py`)

Each tension lists evidence (with source and period), explanations the data are *consistent with* (not proof),
explanations *not supported*, what *cannot be tested* with current data, and next steps. Status is `partially
addressed` if at least one candidate explanation is measurable, else `unresolved`. No causal estimates; AI or
automation is never assumed.

## Reports and material changes (`briefing.py`)

Daily briefing and weekly report are generated from stored data only. A new reference period is material when
its key measure moves from the prior period by more than: price index y/y 0.2pp; monthly level y/y 0.5pp; GDP q/q
SAAR 1.0pp; payroll change 100k; activity y/y 3pp; wages 0.3pp; unemployment 0.2pp; ratios 0.3; SLOOS 5; GDP
contribution 0.75pp; weekly claims y/y 5pp; H.4.1 balances $100bn over 4 weeks; any policy-rate change. Daily
yields are material at ≥10bp in a day or ≥20bp in a week. Revisions are material at ≥0.25% of the prior level
(or the threshold above for rates/ratios). Thresholds are judgment bands, not estimated significance levels.

## v0.3 additions (assessment rules unchanged: `us-observatory-v0.2`)

v0.3 adds research components with their **own** methodology versions; the deterministic desk assessments,
thresholds and confidence rules above are unchanged, so `METHODOLOGY_VERSION` stays `us-observatory-v0.2`.

| Component | Version | Documentation |
|---|---|---|
| Historical studies A–D | `historical-studies-v1` | docs/research-framework.md |
| Revision study | `revision-study-v1` | docs/research-framework.md, docs/vintages.md |
| Signals | `signals-v1` | docs/research-framework.md |
| Scenarios | `scenarios-v1` | docs/research-framework.md |
| Cross-asset transmission | `cross-asset-v1` | docs/research-framework.md |
| Research framework | `research-framework-v1` | docs/research-framework.md |
| Advisory export | schema `2.0.0` | docs/exports.md |

New transform profile **`FX_DAILY`** (exchange rates): level, % change vs 1, 3 and 12 months earlier (as-of the last
observation on or before that date, like `YIELD_DAILY`), trailing 30-day average. Percent rather than bp because
exchange rates are prices, not yields.

New series (v0.3): PCE price indexes for goods, services, housing & utilities and energy (BEA T2.8.4, `PRICE_INDEX`);
real personal income excluding transfers (W875RX, `LEVEL_M`); quarterly real PCE, real DPI and saving rate
(history from 1947, used by studies); nonfarm business output and hours (BLS, pending quota); euro area slice from
the ECB (G. International desk: HICP, deposit facility rate, AAA and all-issuer 2y/10y spot yields, EUR/USD). The
international series carry no assessment rules yet.

Fed series (EFFR, H.4.1, G.17, G.19, SLOOS, charge-offs) now come from the Board's release XML files (source
`fed_board`) instead of the retiring Data Download Program. Series IDs and values are identical (exact overlap
check, docs/fed-ddp-migration.md); stored history and provenance are unchanged, and earlier H.4.1 weeks
(2002-12-18 to 2021-12-15) were added as backfill.

## Versioning

Changing a rule or threshold means a new methodology version string. Old reports stay as written in
`research/reports/` and in the `assessments` table, so outcomes can be compared across versions.

## v0.4 methodologies (assessment rules unchanged: `us-observatory-v0.2`)

| Component | Version | Module | Summary |
|---|---|---|---|
| Observation uncertainty | `revision-uncertainty-v1` | `uncertainty.py` | Revisions by release stage (1st/2nd/3rd archived estimate) to a *mature* estimate (latest archived value ≥ 3 years after first publication), BEA archive 2003+. Current observations shown with the 10–90th (and 5–95th) percentile of past same-stage revisions. Chronological coverage check: ranges estimated on periods first published before 2015, coverage measured on later periods. Labelled "empirical historical revision range", never a confidence interval; no confidence scores. |
| Study A, partially point-in-time | `historical-studies-pit-v1` | `research/pit.py` | GDP y/y first published / 1y later / 3y later / latest from BEA vintages; payrolls and unemployment latest-vintage (hence *partially* point-in-time). Fixed (original Study A) and real-time (vintage-available) thresholds. Original Study A artifacts untouched. |
| Study C v2 | `inflation-study-v2` | `research/inflation.py` | Pre-specified linear forecasts of core PCE / core CPI y/y 12 months ahead, fitted once on 1960(71)–2007 and evaluated from 2009 against persistence and the development mean; Newey–West (12 lags) loss differences; with and without 2020–22 targets. No thresholds searched; no candidate selected. |
| Signal historical evaluation | `signal-validation-v1` | `research/signal_validation.py` | Five reconstructable triggers vs base rate, persistence and mean reversion on their registered outcomes; dev ≤ 2004, eval ≥ 2005; non-overlapping counts and activation episodes. Never changes `validation_status`. |
| Sensitivities | `sensitivities-v1` | `sensitivities.py` | Deterministic one-input-at-a-time arithmetic: bond price/duration/convexity/horizon return, breakeven split, spread duration; constant-growth equity discount-rate sensitivity; mortgage payment, cap-rate value, DSCR, refinancing; leveraged acquisition coverage and equity value; opportunity and liquidity cost. Observed inputs labelled observed; all others hypothetical. Not forecasts. |
| Scenario shocks | `shocks-v1` | `shocks.py` | Nine hypothetical shocks (policy ±100bp, real yields +100bp, persistent inflation, unemployment +1.5pp, consumption slowdown, credit deterioration, energy spike, productivity acceleration) with mechanisms, exposed asset classes, sensitivities, offsets, limitations and observable supporting/invalidating conditions shown as counts. No probabilities. |
| Study B v2 | `household-study-v2` | `research/household.py` | v1 episode definition unchanged (reproduces v1: 58 quarters, 26 episodes); adds conditioning on net worth/DPI (Z.1), its 4q change and debt service ratios (terciles vs each series' trailing 10 years), matched controls, an HAC regression check, balances vs net flows, and DFA wealth-group distribution. Aggregates are not attributed to every income group. |
| Financial conditions | `financial-conditions-v1` | `financial_conditions.py` | Four separate dimensions: costs, availability, borrower quality, stress. Each line shows value, Δ3m/Δ12m and its percentile in its own stored history; model estimates (term premia, EBP) labelled. No composite index, score or ranking; corporate rating-bucket spreads explicitly missing. |
| Global comparison | `global-comparison-v1` | `global_view.py` | Fixed-order side-by-side table (US, euro area, UK, Japan, Canada, China) of growth, inflation, labour, policy, yields, IP and FX, with a comparability note per concept and the reason for each unavailable cell; divergences vs the US (policy, real policy rate on headline inflation, 2y/10y, FX); descriptive 2-year co-movement of weekly 10y yield changes. No ranking or composite score. |
| Export | schema `3.0.0` | `export.py` | See docs/exports.md. |

New indicators (household, financial conditions, international) do **not** feed the desk assessment rules, so
`METHODOLOGY_VERSION` stays `us-observatory-v0.2`. The index-point transform profile `index_daily` (OFR FSI:
changes in index points, not bp) is a new display transform only.
