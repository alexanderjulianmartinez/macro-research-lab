# Revision study: how much do GDP and PCE estimates change after first release?

> **Question:** How large and in which direction are revisions to real GDP growth and to monthly PCE inflation, spending, income and saving; are GDP revisions larger near business-cycle turning points; how often does the first estimate put growth in a different band than the latest; how many releases until estimates stabilize?
>
> Study `gdp-pce-revisions` · methodology `revision-study-v1` · framework `research-framework-v1` · window BEA archive to latest archived · vintage mode `mixed` · data as of 2026-12-18 17:49:44 UTC · inputs sha256 `5447d00444868abf…`
>
> **Point-in-time study** (data as originally published). Historical relationships described here are not evidence of predictive power.

## Summary

Real GDP growth (SAAR) for 92 quarters first published since 2003-10-01: the latest archived estimate differs from the first by 1.07pp on average (absolute), mean +0.15pp; 80% of revisions lie between -1.59 and +1.59pp. Second − first: mean absolute 0.38pp; third − first: 0.49pp. The first estimate put growth in a different band (contraction / below 2% / 2% or more) than the latest archived estimate in 25% of quarters; the sign of growth changed in 7 quarter(s). Correlation between the first estimate and its later revision: -0.19.

## Findings

1. Real GDP growth (SAAR) for 92 quarters first published since 2003-10-01: the latest archived estimate differs from the first by 1.07pp on average (absolute), mean +0.15pp; 80% of revisions lie between -1.59 and +1.59pp. Second − first: mean absolute 0.38pp; third − first: 0.49pp. _(evidence: table:gdp_revision_distribution)_
2. Near business-cycle turning points (within 2 quarters of an NBER peak or trough, n = 17) the mean absolute revision was 1.75pp vs 0.92pp in other quarters (n = 75); mean signed revision +0.19pp vs +0.15pp. Few turning points are covered, so this is indicative only. _(evidence: table:turning_points)_
3. The first estimate put growth in a different band (contraction / below 2% / 2% or more) than the latest archived estimate in 25% of quarters; the sign of growth changed in 7 quarter(s). Correlation between the first estimate and its later revision: -0.19. _(evidence: table:gdp_quarters)_
4. Stabilization (72 mature quarters): mean absolute gap to the latest archived estimate 1.20pp at first release, 1.12pp at the third, 0.97pp after 1 year, 0.66pp after 3 years and 0.35pp after 5 years: annual and comprehensive updates keep moving estimates long after the third release. _(evidence: table:stabilization)_
5. core PCE inflation y/y: mean absolute revision first → latest archived 0.17pp over 207 months (from 2009-07-01); mean +0.11pp; revision size relative to the variability of first prints 0.15. _(evidence: table:reliability)_
6. headline PCE inflation y/y: mean absolute revision first → latest archived 0.16pp over 207 months (from 2009-07-01); mean +0.09pp; revision size relative to the variability of first prints 0.11. _(evidence: table:reliability)_
7. real PCE m/m: mean absolute revision first → latest archived 0.21pp over 207 months (from 2009-07-01); mean +0.04pp; revision size relative to the variability of first prints 0.16. _(evidence: table:reliability)_
8. real DPI m/m: mean absolute revision first → latest archived 0.25pp over 273 months (from 2004-01-01); mean +0.03pp; revision size relative to the variability of first prints 0.11. _(evidence: table:reliability)_
9. personal saving rate (level, pp): mean absolute revision first → latest archived 1.72pp over 274 months (from 2004-01-01); mean +1.36pp; revision size relative to the variability of first prints 0.42. _(evidence: table:reliability)_

## Sample

- GDP quarters with full release history: 92
- archive publications (GDP growth): 274
- latest archived publication: 2026-11-25 00:00:00

## Table: coverage

Archived publications per series (BEA Data Archive). 'n_publications' counts distinct 'Data published' dates.

| series_key | n_rows | n_publications | n_folders | first_published | last_published | first_period | last_period | n_rows_undated | n_flagged_sheets |
|---|---|---|---|---|---|---|---|---|---|
| DPI_REAL | 182895 | 267 | 269 | 2004-02-02 | 2026-11-25 | 1959-01-01 | 2026-10-01 | 0 | 248 |
| GDP | 75471 | 274 | 276 | 2003-12-23 | 2026-11-25 | 1947-01-01 | 2026-07-01 | 0 | 255 |
| GDP_GROWTH_SAAR_PUBLISHED | 75363 | 274 | 276 | 2003-12-23 | 2026-11-25 | 1947-01-01 | 2026-07-01 | 0 | 255 |
| GDP_NOMINAL | 75471 | 274 | 276 | 2003-12-23 | 2026-11-25 | 1947-01-01 | 2026-07-01 | 0 | 255 |
| PCE_CORE | 147288 | 207 | 207 | 2009-08-04 | 2026-11-25 | 1959-01-01 | 2026-10-01 | 0 | 186 |
| PCE_PRICE | 147288 | 207 | 207 | 2009-08-04 | 2026-11-25 | 1959-01-01 | 2026-10-01 | 0 | 186 |
| PCE_REAL | 43968 | 207 | 207 | 2009-08-04 | 2026-11-25 | 1995-01-01 | 2026-10-01 | 0 | 99 |
| SAVING_RATE | 182895 | 267 | 269 | 2004-02-02 | 2026-11-25 | 1959-01-01 | 2026-10-01 | 0 | 248 |

## Table: gdp_revision_distribution

| comparison | n | mean | mean_abs | std | p10 | p90 | share_up | share_down |
|---|---|---|---|---|---|---|---|---|
| second − first | 92 | 0.07 | 0.38 | 0.55 | -0.49 | 0.60 | 0.53 | 0.35 |
| third − first | 91 | 0.12 | 0.49 | 0.69 | -0.60 | 0.80 | 0.59 | 0.34 |
| latest − first | 92 | 0.15 | 1.07 | 1.42 | -1.59 | 1.59 | 0.59 | 0.38 |

## Table: turning_points

| group | n | mean | mean_abs | std | p10 | p90 | share_up | share_down |
|---|---|---|---|---|---|---|---|---|
| within 2 quarters of an NBER peak/trough | 17 | 0.19 | 1.75 | 2.25 | -2.18 | 2.30 | 0.59 | 0.41 |
| other quarters | 75 | 0.15 | 0.92 | 1.17 | -1.46 | 1.50 | 0.59 | 0.37 |
| NBER recession quarters | 10 | 0.07 | 1.91 | 2.62 | -2.54 | 2.20 | 0.60 | 0.40 |

## Table: reliability

Monthly growth rates are computed within each vintage. noise_to_signal = mean absolute revision / standard deviation of first prints (lower = first prints more reliable).

| measure | series | periods | from | mean_rev_pp | mean_abs_rev_pp | p10 | p90 | share_up | first_print_sd | noise_to_signal |
|---|---|---|---|---|---|---|---|---|---|---|
| real GDP growth q/q SAAR (published) | GDP_GROWTH_SAAR_PUBLISHED | 92 | 2003-10-01 | 0.15 | 1.07 | -1.59 | 1.59 | 0.59 | 5.30 | 0.20 |
| core PCE inflation y/y | PCE_CORE | 207 | 2009-07-01 | 0.11 | 0.17 | -0.10 | 0.35 | 0.74 | 1.13 | 0.15 |
| headline PCE inflation y/y | PCE_PRICE | 207 | 2009-07-01 | 0.09 | 0.16 | -0.12 | 0.31 | 0.70 | 1.48 | 0.11 |
| real PCE m/m | PCE_REAL | 207 | 2009-07-01 | 0.04 | 0.21 | -0.26 | 0.32 | 0.56 | 1.32 | 0.16 |
| real DPI m/m | DPI_REAL | 273 | 2004-01-01 | 0.03 | 0.25 | -0.33 | 0.39 | 0.59 | 2.18 | 0.11 |
| personal saving rate (level, pp) | SAVING_RATE | 274 | 2004-01-01 | 1.36 | 1.72 | -0.70 | 3.47 | 0.78 | 4.13 | 0.42 |

## Table: stabilization

| age_of_estimate | periods | mean_abs_gap_to_latest_pp | share_within_0.3pp |
|---|---|---|---|
| 1st release | 72 | 1.20 | 0.17 |
| 2nd release | 72 | 1.20 | 0.14 |
| 3rd release | 72 | 1.12 | 0.19 |
| 1 year | 72 | 0.97 | 0.21 |
| 2 years | 72 | 0.88 | 0.25 |
| 3 years | 72 | 0.66 | 0.25 |
| 5 years | 72 | 0.35 | 0.54 |

## Table: gdp_quarters

Only quarters whose first release is in the archive ('complete history').

| period | first | first_published | second | third | latest | latest_published | n_releases | latest_minus_first | first_band | latest_band | near_turning_point |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-Q3 | 3.40 | 2026-10-29 | 4.30 |  | 4.30 | 2026-11-25 | 2 | 0.90 | 2% or more | 2% or more | False |
| 2026-Q2 | 1.50 | 2026-07-30 | 1.50 | 2.20 | 2.20 | 2026-11-25 | 5 | 0.70 | below 2% | 2% or more | False |
| 2026-Q1 | 2.00 | 2026-04-30 | 1.60 | 2.10 | 2.50 | 2026-11-25 | 8 | 0.50 | 2% or more | 2% or more | False |
| 2025-Q4 | 1.40 | 2026-02-20 | 0.70 | 0.50 | 0.20 | 2026-11-25 | 11 | -1.20 | below 2% | below 2% | False |
| 2025-Q3 | 4.30 | 2025-12-23 | 4.40 | 4.40 | 3.90 | 2026-11-25 | 13 | -0.40 | 2% or more | 2% or more | False |
| 2025-Q2 | 3.00 | 2025-07-30 | 3.30 | 3.80 | 4.00 | 2026-11-25 | 16 | 1.00 | 2% or more | 2% or more | False |
| 2025-Q1 | -0.30 | 2025-04-30 | -0.20 | -0.50 | 0.10 | 2026-11-25 | 19 | 0.40 | contraction (<0%) | below 2% | False |
| 2024-Q4 | 2.30 | 2025-01-30 | 2.30 | 2.40 | 2.40 | 2026-11-25 | 22 | 0.10 | 2% or more | 2% or more | False |
| 2024-Q3 | 2.80 | 2024-10-30 | 2.80 | 3.10 | 3.20 | 2026-11-25 | 25 | 0.40 | 2% or more | 2% or more | False |
| 2024-Q2 | 2.80 | 2024-07-25 | 3.00 | 3.00 | 3.60 | 2026-11-25 | 28 | 0.80 | 2% or more | 2% or more | False |
| 2024-Q1 | 1.60 | 2024-04-25 | 1.30 | 1.40 | 1.40 | 2026-11-25 | 31 | -0.20 | below 2% | below 2% | False |
| 2023-Q4 | 3.30 | 2024-01-25 | 3.20 | 3.40 | 3.60 | 2026-11-25 | 34 | 0.30 | 2% or more | 2% or more | False |
| 2023-Q3 | 4.90 | 2023-10-26 | 5.20 | 4.90 | 4.50 | 2026-11-25 | 37 | -0.40 | 2% or more | 2% or more | False |
| 2023-Q2 | 2.40 | 2023-07-27 | 2.10 | 2.10 | 2.20 | 2026-11-25 | 40 | -0.20 | 2% or more | 2% or more | False |
| 2023-Q1 | 1.10 | 2023-04-27 | 1.30 | 2.00 | 3.40 | 2026-11-25 | 43 | 2.30 | below 2% | 2% or more | False |
| 2022-Q4 | 2.90 | 2023-01-26 | 2.70 | 2.60 | 2.70 | 2026-11-25 | 46 | -0.20 | 2% or more | 2% or more | False |
| 2022-Q3 | 2.60 | 2022-10-27 | 2.90 | 3.20 | 2.70 | 2026-11-25 | 49 | 0.10 | 2% or more | 2% or more | False |
| 2022-Q2 | -0.90 | 2022-07-28 | -0.60 | -0.60 | 0.60 | 2026-11-25 | 52 | 1.50 | contraction (<0%) | below 2% | False |
| 2022-Q1 | -1.40 | 2022-04-28 | -1.50 | -1.60 | -1.00 | 2026-11-25 | 55 | 0.40 | contraction (<0%) | contraction (<0%) | False |
| 2021-Q4 | 6.90 | 2022-01-27 | 7.00 | 6.90 | 6.80 | 2026-11-25 | 58 | -0.10 | 2% or more | 2% or more | False |
| 2021-Q3 | 2.00 | 2021-10-28 | 2.10 | 2.30 | 3.20 | 2026-11-25 | 61 | 1.20 | 2% or more | 2% or more | False |
| 2021-Q2 | 6.50 | 2021-07-29 | 6.60 | 6.70 | 7.10 | 2026-11-25 | 64 | 0.60 | 2% or more | 2% or more | False |
| 2021-Q1 | 6.40 | 2021-04-29 | 6.40 | 6.40 | 6.20 | 2026-11-25 | 67 | -0.20 | 2% or more | 2% or more | False |
| 2020-Q4 | 4.00 | 2021-01-28 | 4.10 | 4.30 | 4.60 | 2026-11-25 | 70 | 0.60 | 2% or more | 2% or more | True |
| 2020-Q3 | 33.10 | 2020-10-29 | 33.10 | 33.40 | 34.90 | 2026-11-25 | 73 | 1.80 | 2% or more | 2% or more | True |
| 2020-Q2 | -32.90 | 2020-07-30 | -31.70 | -31.40 | -28.00 | 2026-11-25 | 76 | 4.90 | contraction (<0%) | contraction (<0%) | True |
| 2020-Q1 | -4.80 | 2020-04-29 | -5.00 | -5.00 | -5.20 | 2026-11-25 | 79 | -0.40 | contraction (<0%) | contraction (<0%) | True |
| 2019-Q4 | 2.10 | 2020-01-30 | 2.10 | 2.10 | 2.80 | 2026-11-25 | 82 | 0.70 | 2% or more | 2% or more | True |
| 2019-Q3 | 1.90 | 2019-10-30 | 2.10 | 2.10 | 4.80 | 2026-11-25 | 85 | 2.90 | below 2% | 2% or more | True |
| 2019-Q2 | 2.10 | 2019-07-26 | 2.00 | 2.00 | 3.40 | 2026-11-25 | 88 | 1.30 | 2% or more | 2% or more | True |
| 2019-Q1 | 3.20 | 2019-04-26 | 3.10 | 3.10 | 2.50 | 2026-11-25 | 91 | -0.70 | 2% or more | 2% or more | False |
| 2018-Q4 | 2.60 | 2019-02-28 | 2.20 | 2.20 | 0.60 | 2026-11-25 | 93 | -2.00 | 2% or more | below 2% | False |
| 2018-Q3 | 3.50 | 2018-10-26 | 3.50 | 3.40 | 2.50 | 2026-11-25 | 96 | -1.00 | 2% or more | 2% or more | False |
| 2018-Q2 | 4.10 | 2018-07-27 | 4.20 | 4.20 | 2.10 | 2026-11-25 | 99 | -2.00 | 2% or more | 2% or more | False |
| 2018-Q1 | 2.30 | 2018-04-27 | 2.20 | 2.00 | 3.30 | 2026-11-25 | 102 | 1.00 | 2% or more | 2% or more | False |
| 2017-Q4 | 2.60 | 2018-01-26 | 2.50 | 2.90 | 4.60 | 2026-11-25 | 105 | 2.00 | 2% or more | 2% or more | False |
| 2017-Q3 | 3.00 | 2017-10-27 | 3.30 | 3.20 | 3.20 | 2026-11-25 | 108 | 0.20 | 2% or more | 2% or more | False |
| 2017-Q2 | 2.60 | 2017-07-28 | 3.00 | 3.10 | 2.30 | 2026-11-25 | 111 | -0.30 | 2% or more | 2% or more | False |
| 2017-Q1 | 0.70 | 2017-04-28 | 1.20 | 1.40 | 2.00 | 2026-11-25 | 114 | 1.30 | below 2% | 2% or more | False |
| 2016-Q4 | 1.90 | 2017-01-27 | 1.90 | 2.10 | 2.20 | 2026-11-25 | 117 | 0.30 | below 2% | 2% or more | False |
| 2016-Q3 | 2.90 | 2016-10-28 | 3.20 | 3.50 | 2.90 | 2026-11-25 | 120 | 0.00 | 2% or more | 2% or more | False |
| 2016-Q2 | 1.20 | 2016-07-29 | 1.10 | 1.40 | 1.30 | 2026-11-25 | 123 | 0.10 | below 2% | below 2% | False |
| 2016-Q1 | 0.50 | 2016-04-28 | 0.80 | 1.10 | 2.30 | 2026-11-25 | 126 | 1.80 | below 2% | 2% or more | False |
| 2015-Q4 | 0.70 | 2016-01-29 | 1.00 | 1.40 | 0.70 | 2026-11-25 | 129 | 0.00 | below 2% | below 2% | False |
| 2015-Q3 | 1.50 | 2015-10-29 | 2.10 | 2.00 | 1.60 | 2026-11-25 | 132 | 0.10 | below 2% | below 2% | False |
| 2015-Q2 | 2.30 | 2015-07-30 | 3.70 | 3.90 | 2.50 | 2026-11-25 | 135 | 0.20 | 2% or more | 2% or more | False |
| 2015-Q1 | 0.20 | 2015-04-29 | -0.70 | -0.20 | 3.60 | 2026-11-25 | 138 | 3.40 | below 2% | 2% or more | False |
| 2014-Q4 | 2.60 | 2015-01-30 | 2.20 | 2.20 | 2.00 | 2026-11-25 | 141 | -0.60 | 2% or more | 2% or more | False |
| 2014-Q3 | 3.50 | 2014-10-30 | 3.90 | 5.00 | 5.00 | 2026-11-25 | 144 | 1.50 | 2% or more | 2% or more | False |
| 2014-Q2 | 4.00 | 2014-07-30 | 4.20 | 4.60 | 5.30 | 2026-11-25 | 147 | 1.30 | 2% or more | 2% or more | False |
| 2014-Q1 | 0.10 | 2014-04-30 | -1.00 | -2.90 | -1.40 | 2026-11-25 | 150 | -1.50 | below 2% | contraction (<0%) | False |
| 2013-Q4 | 3.20 | 2014-01-30 | 2.40 | 2.60 | 3.50 | 2026-11-25 | 153 | 0.30 | 2% or more | 2% or more | False |
| 2013-Q3 | 2.80 | 2013-11-07 | 3.60 | 4.10 | 3.50 | 2026-11-25 | 156 | 0.70 | 2% or more | 2% or more | False |
| 2013-Q2 | 1.70 | 2013-07-31 | 2.50 | 2.50 | 1.10 | 2026-11-25 | 159 | -0.60 | below 2% | below 2% | False |
| 2013-Q1 | 2.50 | 2013-04-26 | 2.40 | 1.80 | 4.00 | 2026-11-25 | 162 | 1.50 | 2% or more | 2% or more | False |
| 2012-Q4 | -0.10 | 2013-01-30 | 0.10 | 0.40 | 0.50 | 2026-11-25 | 165 | 0.60 | contraction (<0%) | below 2% | False |
| 2012-Q3 | 2.00 | 2012-10-26 | 2.70 | 3.10 | 0.60 | 2026-11-25 | 168 | -1.40 | 2% or more | below 2% | False |
| 2012-Q2 | 1.50 | 2012-07-27 | 1.70 | 1.30 | 1.80 | 2026-11-25 | 171 | 0.30 | below 2% | below 2% | False |
| 2012-Q1 | 2.20 | 2012-04-27 | 1.90 | 1.90 | 3.40 | 2026-11-25 | 174 | 1.20 | 2% or more | 2% or more | False |
| 2011-Q4 | 2.80 | 2012-01-27 | 3.00 | 3.00 | 4.60 | 2026-11-25 | 177 | 1.80 | 2% or more | 2% or more | False |

_32 more rows in the JSON payload._

## Sensitivity

- Stabilization uses quarters whose latest archived estimate is at least 5 years after first publication; with a 3-year cut-off: Stabilization (80 mature quarters): mean absolute gap to the latest archived estimate 1.15pp at first release, 1.06pp at the third, 0.91pp after 1 year, 0.62pp after 3 years and 0.32pp after 5 years: annual and comprehensive updates keep moving estimates long after the third release.
- Turning-point window ±2 quarters; NBER dates are themselves chosen with hindsight.

## Limitations

- 'Latest' means latest archived release (the archive lags BEA's current release by about a month), not necessarily today's estimate.
- Archive coverage starts with releases from September 2002; earlier first estimates are not covered, so most recessions (all before 2001) are outside the sample.
- Monthly PIO vintages: the archive appears to snapshot about one release per month; some intermediate monthly vintages may be missing, so 'second' for monthly series can skip a publication.
- Comprehensive updates change definitions (e.g. 2013 R&D capitalization); revisions include such definitional changes, not only new source data.
- BLS payroll vintages are NOT included: bls.gov refuses automated clients and scraping workarounds are not used; payroll revisions are only observed forward from 2026-12 in this lab.
- Descriptive statistics on one archive; no claim that revision patterns predict future revisions.

## Next steps

- Add BLS payroll vintages if the user supplies the official cesvin file manually.
- Repeat Study A with first-published GDP (real-time episodes).

Indicators: GDP_GROWTH_SAAR_PUBLISHED, PCE_CORE, PCE_PRICE, PCE_REAL, DPI_REAL, SAVING_RATE. Sources and terms: docs/data-sources.md.
