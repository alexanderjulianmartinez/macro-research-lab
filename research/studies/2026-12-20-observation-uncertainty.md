# Observation uncertainty: historical revision ranges by release stage

> **Question:** How large and how biased are revisions to GDP growth, PCE inflation, spending, income and the saving rate by release stage, how fat are the tails, do they differ near turning points, and how well do historical ranges cover later revisions out of sample?
>
> Study `observation-uncertainty` · methodology `revision-uncertainty-v1` · framework `research-framework-v1` · window BEA archive (2003-) to mature estimates (≥3y) · vintage mode `mixed` · data as of 2026-12-20 03:35:48 UTC · inputs sha256 `12a9b73ac3fb9424…`
>
> **Point-in-time study** (data as originally published). Historical relationships described here are not evidence of predictive power.

## Summary

Calibration check: 80% ranges built from periods first published before 2015 covered later revisions in 25%–81% of cases; 5 of 7 indicators fell well short of 80% (Real GDP growth, y/y, PCE inflation (headline), y/y, Core PCE inflation, y/y, Real consumer spending (PCE), y/y, Personal saving rate (level, % of DPI)). Historical revision ranges understate later revisions for most indicators, so they are shown as a minimum indication of uncertainty, never as confidence intervals. Real GDP growth, q/q SAAR (as published): first print → mature estimate (n = 80): mean revision +0.13pp, mean absolute 1.15pp, 80% between -1.81 and +1.80pp, largest +4.90pp; out-of-sample coverage of the 80% range 81% (n = 36).

## Findings

1. Calibration check: 80% ranges built from periods first published before 2015 covered later revisions in 25%–81% of cases; 5 of 7 indicators fell well short of 80% (Real GDP growth, y/y, PCE inflation (headline), y/y, Core PCE inflation, y/y, Real consumer spending (PCE), y/y, Personal saving rate (level, % of DPI)). Historical revision ranges understate later revisions for most indicators, so they are shown as a minimum indication of uncertainty, never as confidence intervals. _(evidence: table:coverage)_
2. Real GDP growth, q/q SAAR (as published): first print → mature estimate (n = 80): mean revision +0.13pp, mean absolute 1.15pp, 80% between -1.81 and +1.80pp, largest +4.90pp; out-of-sample coverage of the 80% range 81% (n = 36). _(evidence: table:revision_distribution, table:coverage)_
3. Real GDP growth, y/y: first print → mature estimate (n = 80): mean revision +0.09pp, mean absolute 0.50pp, 80% between -0.68 and +0.79pp, largest -2.36pp; out-of-sample coverage of the 80% range 25% (n = 36). _(evidence: table:revision_distribution, table:coverage)_
4. PCE inflation (headline), y/y: first print → mature estimate (n = 171): mean revision +0.09pp, mean absolute 0.16pp, 80% between -0.11 and +0.32pp, largest -0.62pp; out-of-sample coverage of the 80% range 63% (n = 106). _(evidence: table:revision_distribution, table:coverage)_
5. Core PCE inflation, y/y: first print → mature estimate (n = 171): mean revision +0.12pp, mean absolute 0.18pp, 80% between -0.08 and +0.36pp, largest -0.75pp; out-of-sample coverage of the 80% range 58% (n = 106). _(evidence: table:revision_distribution, table:coverage)_
6. Real consumer spending (PCE), y/y: first print → mature estimate (n = 171): mean revision +0.06pp, mean absolute 0.62pp, 80% between -0.84 and +1.17pp, largest +2.66pp; out-of-sample coverage of the 80% range 62% (n = 106). _(evidence: table:revision_distribution, table:coverage)_
7. Real disposable personal income, y/y: first print → mature estimate (n = 237): mean revision +0.29pp, mean absolute 1.15pp, 80% between -1.53 and +1.94pp, largest -3.10pp; out-of-sample coverage of the 80% range 74% (n = 106). _(evidence: table:revision_distribution, table:coverage)_
8. Personal saving rate (level, % of DPI): first print → mature estimate (n = 237): mean revision +1.32pp, mean absolute 1.74pp, 80% between -0.74 and +3.60pp, largest +5.10pp; out-of-sample coverage of the 80% range 38% (n = 106). _(evidence: table:revision_distribution, table:coverage)_
9. Revisions near NBER turning points were larger than elsewhere for 3 of 7 indicators (Real GDP growth, q/q SAAR (as published), Real GDP growth, y/y, Real consumer spending (PCE), y/y); the turning-point samples are small (one recession plus the 2020 episode in the archive). _(evidence: table:revision_distribution)_

## Sample

- indicators: 7
- archive publications from: 2003-12
- mature threshold: 3 years

## Table: current_observations

Latest observations with the range implied by past revisions from the same release stage to a mature estimate. Not a forecast confidence interval.

| indicator | period | value | stage | range80_low | range80_high | range90_low | range90_high | hist_bias | n | oos_coverage_80 |
|---|---|---|---|---|---|---|---|---|---|---|
| Real GDP growth, q/q SAAR (as published) | 2026-07-01 | 4.28 | 2 | 2.36 | 5.99 | 2.17 | 6.39 | 0.06 | 80 | 0.83 |
| Real GDP growth, y/y | 2026-07-01 | 2.29 | 2 | 1.66 | 3.00 | 1.50 | 3.54 | 0.07 | 80 | 0.19 |
| PCE inflation (headline), y/y | 2026-10-01 | 3.84 | 1 | 3.73 | 4.16 | 3.68 | 4.21 | 0.09 | 171 | 0.63 |
| Core PCE inflation, y/y | 2026-10-01 | 3.26 | 1 | 3.18 | 3.63 | 3.11 | 3.71 | 0.12 | 171 | 0.58 |
| Real consumer spending (PCE), y/y | 2026-10-01 | 2.50 | 1 | 1.67 | 3.68 | 1.51 | 3.95 | 0.06 | 171 | 0.62 |
| Real disposable personal income, y/y | 2026-10-01 | 1.61 | 1 | 0.08 | 3.55 | -0.57 | 3.83 | 0.29 | 237 | 0.74 |
| Personal saving rate (level, % of DPI) | 2026-10-01 | 4.10 | 1 | 3.36 | 7.70 | 2.78 | 8.02 | 1.32 | 237 | 0.38 |

## Table: revision_distribution

Revision = later value − earlier value (pp). Mature = latest archived value at least 3 years after first publication. Turning points: within 2 quarters / 6 months of an NBER peak or trough.

| indicator | stage | target | n | bias_mean | mean_abs | std | share_up | p05 | p10 | p25 | p50 | p75 | p90 | p95 | max_abs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Real GDP growth, q/q SAAR (as published) | 1 | mature (≥3y) | 80 | 0.13 | 1.15 | 1.50 | 0.56 | -2.11 | -1.81 | -0.75 | 0.15 | 1.20 | 1.80 | 2.01 | 4.90 |
| Real GDP growth, q/q SAAR (as published) | 2 | mature (≥3y) | 80 | 0.06 | 1.14 | 1.44 | 0.51 | -2.11 | -1.92 | -1.02 | 0.10 | 1.10 | 1.71 | 2.11 | 4.30 |
| Real GDP growth, q/q SAAR (as published) | 3 | mature (≥3y) | 80 | 0.01 | 1.06 | 1.36 | 0.47 | -2.22 | -1.60 | -0.83 | 0.00 | 0.90 | 1.51 | 2.20 | 3.80 |
| Real GDP growth, q/q SAAR (as published) | 1 | latest archived | 92 | 0.15 | 1.07 | 1.42 | 0.59 | -2.04 | -1.59 | -0.60 | 0.25 | 1.02 | 1.59 | 1.95 | 4.90 |
| Real GDP growth, q/q SAAR (as published) | 1 | mature, near turning points | 17 | 0.19 | 1.75 | 2.25 | 0.59 | -2.78 | -2.18 | -1.30 | 0.50 | 1.60 | 2.30 | 3.30 | 4.90 |
| Real GDP growth, q/q SAAR (as published) | 1 | mature, other periods | 63 | 0.12 | 0.98 | 1.25 | 0.56 | -1.99 | -1.50 | -0.60 | 0.10 | 1.10 | 1.50 | 1.80 | 3.40 |
| Real GDP growth, y/y | 1 | mature (≥3y) | 80 | 0.09 | 0.50 | 0.67 | 0.59 | -0.81 | -0.68 | -0.28 | 0.15 | 0.40 | 0.79 | 1.06 | -2.36 |
| Real GDP growth, y/y | 2 | mature (≥3y) | 80 | 0.07 | 0.47 | 0.63 | 0.56 | -0.79 | -0.63 | -0.35 | 0.08 | 0.37 | 0.71 | 1.25 | 1.74 |
| Real GDP growth, y/y | 3 | mature (≥3y) | 80 | 0.06 | 0.45 | 0.60 | 0.56 | -0.79 | -0.61 | -0.33 | 0.10 | 0.34 | 0.65 | 1.11 | -1.69 |
| Real GDP growth, y/y | 1 | latest archived | 92 | 0.10 | 0.46 | 0.63 | 0.61 | -0.80 | -0.61 | -0.23 | 0.16 | 0.36 | 0.76 | 1.03 | -2.36 |
| Real GDP growth, y/y | 1 | mature, near turning points | 17 | 0.13 | 0.84 | 1.12 | 0.47 | -1.32 | -0.91 | -0.44 | -0.05 | 1.03 | 1.54 | 1.67 | -2.36 |
| Real GDP growth, y/y | 1 | mature, other periods | 63 | 0.07 | 0.40 | 0.50 | 0.62 | -0.74 | -0.54 | -0.25 | 0.18 | 0.37 | 0.58 | 0.76 | 1.52 |
| PCE inflation (headline), y/y | 1 | mature (≥3y) | 171 | 0.09 | 0.16 | 0.19 | 0.71 | -0.16 | -0.11 | -0.02 | 0.08 | 0.23 | 0.32 | 0.37 | -0.62 |
| PCE inflation (headline), y/y | 2 | mature (≥3y) | 171 | 0.08 | 0.16 | 0.18 | 0.71 | -0.17 | -0.11 | -0.01 | 0.08 | 0.21 | 0.30 | 0.35 | -0.62 |
| PCE inflation (headline), y/y | 3 | mature (≥3y) | 171 | 0.08 | 0.15 | 0.17 | 0.70 | -0.16 | -0.11 | -0.01 | 0.08 | 0.20 | 0.27 | 0.33 | -0.62 |
| PCE inflation (headline), y/y | 1 | latest archived | 208 | 0.09 | 0.16 | 0.19 | 0.69 | -0.19 | -0.12 | -0.02 | 0.07 | 0.22 | 0.31 | 0.35 | -0.62 |
| PCE inflation (headline), y/y | 1 | mature, near turning points | 23 | -0.11 | 0.14 | 0.19 | 0.26 | -0.55 | -0.43 | -0.13 | -0.06 | -0.00 | 0.07 | 0.07 | -0.62 |
| PCE inflation (headline), y/y | 1 | mature, other periods | 148 | 0.13 | 0.17 | 0.17 | 0.78 | -0.14 | -0.08 | 0.02 | 0.11 | 0.24 | 0.32 | 0.41 | 0.58 |
| Core PCE inflation, y/y | 1 | mature (≥3y) | 171 | 0.12 | 0.18 | 0.21 | 0.77 | -0.15 | -0.08 | 0.01 | 0.09 | 0.27 | 0.36 | 0.45 | -0.75 |
| Core PCE inflation, y/y | 2 | mature (≥3y) | 171 | 0.11 | 0.17 | 0.20 | 0.72 | -0.15 | -0.08 | -0.01 | 0.09 | 0.24 | 0.35 | 0.42 | -0.75 |
| Core PCE inflation, y/y | 3 | mature (≥3y) | 171 | 0.10 | 0.16 | 0.19 | 0.71 | -0.16 | -0.09 | -0.02 | 0.09 | 0.22 | 0.33 | 0.37 | -0.75 |
| Core PCE inflation, y/y | 1 | latest archived | 208 | 0.11 | 0.17 | 0.20 | 0.74 | -0.19 | -0.10 | -0.01 | 0.09 | 0.25 | 0.35 | 0.40 | -0.75 |
| Core PCE inflation, y/y | 1 | mature, near turning points | 23 | -0.13 | 0.15 | 0.23 | 0.26 | -0.65 | -0.50 | -0.15 | -0.04 | -0.01 | 0.05 | 0.06 | -0.75 |
| Core PCE inflation, y/y | 1 | mature, other periods | 148 | 0.16 | 0.18 | 0.18 | 0.84 | -0.09 | -0.05 | 0.04 | 0.12 | 0.30 | 0.38 | 0.47 | 0.66 |
| Real consumer spending (PCE), y/y | 1 | mature (≥3y) | 171 | 0.06 | 0.62 | 0.80 | 0.50 | -1.00 | -0.84 | -0.51 | 0.01 | 0.48 | 1.17 | 1.44 | 2.66 |
| Real consumer spending (PCE), y/y | 2 | mature (≥3y) | 171 | 0.03 | 0.57 | 0.73 | 0.47 | -1.09 | -0.81 | -0.45 | -0.09 | 0.44 | 0.98 | 1.38 | 2.40 |
| Real consumer spending (PCE), y/y | 3 | mature (≥3y) | 171 | 0.03 | 0.53 | 0.70 | 0.48 | -1.00 | -0.79 | -0.40 | -0.02 | 0.38 | 0.99 | 1.34 | 2.54 |
| Real consumer spending (PCE), y/y | 1 | latest archived | 208 | 0.07 | 0.55 | 0.74 | 0.52 | -0.95 | -0.78 | -0.40 | 0.03 | 0.37 | 1.05 | 1.38 | 2.66 |
| Real consumer spending (PCE), y/y | 1 | mature, near turning points | 23 | 0.37 | 0.98 | 1.16 | 0.65 | -1.09 | -1.02 | -0.62 | 0.19 | 1.30 | 1.85 | 2.28 | 2.66 |
| Real consumer spending (PCE), y/y | 1 | mature, other periods | 148 | 0.01 | 0.56 | 0.72 | 0.48 | -0.93 | -0.79 | -0.49 | -0.07 | 0.37 | 0.99 | 1.30 | 2.36 |
| Real disposable personal income, y/y | 1 | mature (≥3y) | 237 | 0.29 | 1.15 | 1.33 | 0.59 | -2.18 | -1.53 | -0.62 | 0.50 | 1.32 | 1.94 | 2.22 | -3.10 |
| Real disposable personal income, y/y | 2 | mature (≥3y) | 237 | 0.29 | 1.13 | 1.32 | 0.59 | -2.09 | -1.56 | -0.60 | 0.41 | 1.24 | 1.93 | 2.29 | -3.10 |
| Real disposable personal income, y/y | 3 | mature (≥3y) | 237 | 0.31 | 1.08 | 1.27 | 0.59 | -1.80 | -1.31 | -0.61 | 0.38 | 1.28 | 1.93 | 2.28 | 3.63 |
| Real disposable personal income, y/y | 1 | latest archived | 274 | 0.35 | 1.11 | 1.30 | 0.59 | -1.96 | -1.44 | -0.48 | 0.44 | 1.32 | 1.99 | 2.28 | -3.10 |
| Real disposable personal income, y/y | 1 | mature, near turning points | 45 | -0.20 | 0.88 | 1.09 | 0.40 | -1.60 | -1.49 | -0.77 | -0.33 | 0.44 | 1.39 | 1.87 | -2.58 |
| Real disposable personal income, y/y | 1 | mature, other periods | 192 | 0.40 | 1.21 | 1.36 | 0.63 | -2.25 | -1.53 | -0.50 | 0.73 | 1.38 | 1.99 | 2.27 | -3.10 |
| Personal saving rate (level, % of DPI) | 1 | mature (≥3y) | 237 | 1.32 | 1.74 | 1.66 | 0.76 | -1.32 | -0.74 | 0.20 | 1.20 | 2.60 | 3.60 | 3.92 | 5.10 |
| Personal saving rate (level, % of DPI) | 2 | mature (≥3y) | 237 | 1.31 | 1.70 | 1.64 | 0.76 | -1.30 | -0.80 | 0.10 | 1.30 | 2.50 | 3.60 | 4.00 | 4.70 |
| Personal saving rate (level, % of DPI) | 3 | mature (≥3y) | 237 | 1.29 | 1.68 | 1.64 | 0.76 | -1.22 | -0.80 | 0.10 | 1.30 | 2.50 | 3.54 | 3.90 | 5.40 |
| Personal saving rate (level, % of DPI) | 1 | latest archived | 274 | 1.36 | 1.72 | 1.59 | 0.78 | -1.20 | -0.70 | 0.30 | 1.30 | 2.60 | 3.47 | 3.83 | 5.10 |
| Personal saving rate (level, % of DPI) | 1 | mature, near turning points | 45 | 0.89 | 1.53 | 1.56 | 0.64 | -1.20 | -1.06 | -0.70 | 1.20 | 2.10 | 2.70 | 3.10 | 4.30 |
| Personal saving rate (level, % of DPI) | 1 | mature, other periods | 192 | 1.42 | 1.78 | 1.67 | 0.79 | -1.49 | -0.59 | 0.30 | 1.30 | 2.70 | 3.69 | 3.94 | 5.10 |

## Table: coverage

Ranges estimated on periods first published before 2015-01-01; coverage = share of later periods whose mature revision fell inside. Nominal 80% / 90%.

| indicator | stage | n_dev | n_eval | coverage_80 | coverage_90 |
|---|---|---|---|---|---|
| Real GDP growth, q/q SAAR (as published) | 1 | 44 | 36 | 0.81 | 0.81 |
| Real GDP growth, q/q SAAR (as published) | 2 | 44 | 36 | 0.83 | 0.83 |
| Real GDP growth, q/q SAAR (as published) | 3 | 44 | 36 | 0.89 | 0.92 |
| Real GDP growth, y/y | 1 | 44 | 36 | 0.25 | 0.64 |
| Real GDP growth, y/y | 2 | 44 | 36 | 0.19 | 0.58 |
| Real GDP growth, y/y | 3 | 44 | 36 | 0.28 | 0.47 |
| PCE inflation (headline), y/y | 1 | 65 | 106 | 0.63 | 0.81 |
| PCE inflation (headline), y/y | 2 | 65 | 106 | 0.62 | 0.72 |
| PCE inflation (headline), y/y | 3 | 65 | 106 | 0.62 | 0.79 |
| Core PCE inflation, y/y | 1 | 65 | 106 | 0.58 | 0.88 |
| Core PCE inflation, y/y | 2 | 65 | 106 | 0.59 | 0.81 |
| Core PCE inflation, y/y | 3 | 65 | 106 | 0.64 | 0.87 |
| Real consumer spending (PCE), y/y | 1 | 65 | 106 | 0.62 | 0.74 |
| Real consumer spending (PCE), y/y | 2 | 65 | 106 | 0.66 | 0.73 |
| Real consumer spending (PCE), y/y | 3 | 65 | 106 | 0.64 | 0.69 |
| Real disposable personal income, y/y | 1 | 131 | 106 | 0.74 | 0.81 |
| Real disposable personal income, y/y | 2 | 131 | 106 | 0.71 | 0.78 |
| Real disposable personal income, y/y | 3 | 131 | 106 | 0.75 | 0.80 |
| Personal saving rate (level, % of DPI) | 1 | 131 | 106 | 0.38 | 0.47 |
| Personal saving rate (level, % of DPI) | 2 | 131 | 106 | 0.42 | 0.46 |
| Personal saving rate (level, % of DPI) | 3 | 131 | 106 | 0.41 | 0.45 |

## Sensitivity

- Mature threshold 3 years; revisions to the latest archived value (no maturity requirement) are shown for stage 1 as 'latest archived'.

## Limitations

- Ranges come from one archive (2003 onward) containing one full recession and the pandemic; tails are poorly estimated.
- Comprehensive updates add definitional changes; future ones may differ in size and direction.
- Monthly 'stages' count archived publications; an intermediate monthly vintage can be missing.
- The current observation's stage is inferred from the archive plus this lab's forward observations.
- Payroll and CPI revisions are not covered (no BLS vintages; CPI SA factors revise annually).
- Not a confidence interval: no model of the revision process, no claim of calibrated coverage beyond the out-of-sample check reported here.

Indicators: GDP_GROWTH_SAAR_PUBLISHED, GDP, PCE_PRICE, PCE_CORE, PCE_REAL, DPI_REAL, SAVING_RATE. Sources and terms: docs/data-sources.md.
