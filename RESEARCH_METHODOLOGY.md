# Research methodology

This page summarises the principles. Detailed rules, thresholds and version histories are in:
- [docs/methodology.md](docs/methodology.md): transforms, assessment rules, all methodology versions
- [docs/research-framework.md](docs/research-framework.md): study framework, signals, scenarios, cross-asset
- [docs/vintages.md](docs/vintages.md): vintage sources and their terms
- [docs/exports.md](docs/exports.md): the export contract

## Principles

1. **Separate what happened from interpretation.** Each output gives:
   - the observation and its evidence
   - possible mechanisms
   - contradictory evidence
   - uncertainty
   - what would change the view
2. **Use transforms suited to the series.** Price indexes, levels, counts, rates, yields, balance sheets and FX
   each have their own transformation profile. Nothing is transformed generically.
3. **Point-in-time honesty.** Every study states its vintage mode:
   - *latest-vintage*: today's revised history
   - *real-time*: values as first published (BEA Data Archive)
   - *mixed* / *partially point-in-time*: some inputs real-time, others not, named explicitly
   - *forward-observed*: values this installation saw arrive

   Publication times that are not known are shown as unknown.
4. **Compare against simple baselines.** A signal or forecast is compared with:
   - the base rate
   - persistence (no change)
   - mean reversion

   It counts as informative only if it beats them out of sample, on a chronological split. Thresholds are fixed
   in advance. Searching many thresholds against the same outcomes and reporting the best one is explicitly
   ruled out.
5. **No false precision.**
   - No composite "health" scores or country rankings.
   - No probabilities without a calibrated methodology.
   - Scenario shocks report counts of observable supporting, non-supporting and invalidating conditions.
6. **Uncertainty is empirical and checked.** Revision ranges come from the historical distribution of revisions at
   the same release stage. Their out-of-sample coverage is measured and reported. Coverage fell short of nominal
   for most series, so they are called *empirical historical revision ranges*, never confidence intervals.
7. **Sensitivities are arithmetic, not forecasts.**
   - Examples: bond price and duration, discount-rate sensitivity, mortgage payment.
   - Inputs are labelled as observed or hypothetical.
   - A yield change does not mechanically determine the price of an equity, crypto asset or collectible, and no
     output implies that it does.
8. **Frozen definitions.**
   - Hypotheses are recorded with a SHA-256 of their definition, and tests pin the hashes.
   - Evaluations are appended, never rewritten.
   - Assessment rules carry a methodology version, and changing one means a new version.
9. **Descriptive is not predictive.** Historical relationships are reported as descriptions with:
   - sample sizes
   - effective number of independent episodes
   - known confounders
   - sensitivity checks

   They do not establish causation or predictive power.

## Study anatomy

Every study (`research/framework.py`) produces:
- the question
- the methodology version and vintage mode
- `data_as_of`
- an inputs SHA-256 hash
- numbered findings, each linked to an evidence table
- the sample
- tables
- sensitivity analysis
- limitations

`persist()` writes `research/studies/<date>-<slug>.md` plus a JSON payload and a `research_results` row, without
overwriting anything.

## Example studies in this repository

| Study | Command | Vintage mode | What it shows | Main limitation |
|---|---|---|---|---|
| [GDP and PCE revisions](research/studies/2026-12-18-gdp-pce-revisions.md) | `macro study revisions` | real-time (BEA archive) | 92 quarters since 2003: mean absolute first-to-latest GDP revision 1.07 pp; 1.75 pp near NBER turning points (n = 17) vs 0.92 pp elsewhere | Few turning points; the archive starts in 2003 (2009 for monthly PCE) |
| [Growth/employment divergence, partially PIT](research/studies/2026-12-20-growth-employment-divergence-pit.md) | `macro study A-pit` | partially point-in-time | Revisions flip 3–5 of 76 quarters; a like-for-like control group shrinks the headline contrast | Payroll vintages unavailable (BLS blocks automated access to its vintage file) |
| [Observation uncertainty](research/studies/2026-12-20-observation-uncertainty.md) | `macro study uncertainty` | real-time | Revision ranges by release stage; out-of-sample coverage 25–81%, below nominal for 5 of 7 series | Ranges are historical, not forecasts |

These files are unchanged outputs from the author's installation (data as of 2026-12-18/20). Re-running a study
reproduces its historical tables exactly from the same archive data. Rows describing the *latest* observation
change as new releases arrive.

Sources for the examples: U.S. Bureau of Economic Analysis (NIPA tables and BEA Data Archive) and U.S. Bureau of
Labor Statistics. BLS.gov cannot vouch for the data or analyses derived from these data after the data have been
retrieved from BLS.gov. NBER business-cycle dates are used as published by the NBER.
