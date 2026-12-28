# Study A (partially point-in-time): growth/employment divergence with first-published GDP

> **Question:** Do Study A's divergence episodes and their subsequent outcomes survive when real GDP growth is measured as first published rather than as revised today; how often do quarters change classification after revisions; does revised data exaggerate the apparent relationships; how much uncertainty belongs on a first assessment?
>
> Study `growth-employment-divergence-pit` · methodology `historical-studies-pit-v1` · framework `research-framework-v1` · window 2003-Q4 (first quarter first published in the BEA archive) to latest · vintage mode `mixed` · data as of 2026-12-20 03:35:48 UTC · inputs sha256 `fb63b4e602ca8945…`
>
> **Partially point-in-time study**: some inputs are as originally published, others are latest-vintage (revised) data; the study states which. Historical relationships described here are not evidence of predictive power.

## Summary

Classification changes after revision: with Study A's fixed thresholds, 3 of 76 quarters (4%) are classified differently using first-published vs today's GDP growth (1 divergence quarters lost, 2 gained); with real-time thresholds 5 (7%). Comparison group matters more than revisions: Study A compared divergence quarters with all other quarters including recessions (payroll growth next 4 quarters +1.41pp, recession within 8 quarters -13 points). Excluding recession quarters from the comparison group as well (like with like) shrinks this to +0.90pp and -3 points: much of the published contrast came from comparing expansions with recessions. Study A on like-for-like comparison (1971+, latest data): payroll growth over the next 4 quarters +0.90pp and recession-within-8-quarters share -3 points for divergence vs other quarters (n = 36 vs 148). In the 2003-Q4+ archive window: first-published GDP +0.56pp / -24 points (n = 8); today's GDP +0.47pp / -24 points (n = 9); first-published GDP with real-time thresholds +0.50pp / -23 points (n = 7).

## Findings

1. Classification changes after revision: with Study A's fixed thresholds, 3 of 76 quarters (4%) are classified differently using first-published vs today's GDP growth (1 divergence quarters lost, 2 gained); with real-time thresholds 5 (7%). _(evidence: table:classification_agreement)_
2. Comparison group matters more than revisions: Study A compared divergence quarters with all other quarters including recessions (payroll growth next 4 quarters +1.41pp, recession within 8 quarters -13 points). Excluding recession quarters from the comparison group as well (like with like) shrinks this to +0.90pp and -3 points: much of the published contrast came from comparing expansions with recessions. _(evidence: table:outcomes)_
3. Study A on like-for-like comparison (1971+, latest data): payroll growth over the next 4 quarters +0.90pp and recession-within-8-quarters share -3 points for divergence vs other quarters (n = 36 vs 148). In the 2003-Q4+ archive window: first-published GDP +0.56pp / -24 points (n = 8); today's GDP +0.47pp / -24 points (n = 9); first-published GDP with real-time thresholds +0.50pp / -23 points (n = 7). _(evidence: table:outcomes)_
4. Revised vs first-published data, same 71 quarters: correlation of the gap with the next-4-quarter unemployment change -0.03 (first published) vs -0.01 (today's data); with next-4-quarter payroll growth -0.10 vs -0.11. Revised data do not show a stronger relationship here. _(evidence: table:relationship_strength)_
5. Uncertainty of an initial assessment: first-to-latest revisions of GDP y/y in this window had mean +0.06pp and mean absolute 0.35pp (n = 76). 21 of 76 quarters (28%) had a first-published gap within the 80th-percentile absolute revision of the threshold, i.e. close enough that a typical-sized revision could flip them. _(evidence: table:classification_agreement)_
6. Current quarter 2026-Q3: GDP y/y 2.07% as first published, 2.29% today; gap vs payrolls 1.98pp (threshold 2.00pp), GDP growth vs floor 2.91%. A GDP revision of +0.62pp would make it a divergence quarter; 8% of past first-to-latest revisions were at least that large in that direction (a historical frequency, not a probability). _(evidence: table:current)_

## Sample

- quarters (2003-Q4+ archive window, excl. recessions & 2020-21): 76
- fixed gap threshold (pp): 2.0
- fixed GDP floor (%): 2.91
- latest quarter: 2026-Q3

## Table: classification_agreement

Same quarters compared under each GDP measure. Quarters whose 1y/3y horizon is not yet in the archive are excluded from that comparison.

| threshold_rule | first_published_vs | quarters_compared | divergence_first | divergence_compared | changed_classification | share_changed | lost_after_revision | gained_after_revision |
|---|---|---|---|---|---|---|---|---|
| fixed | as published 1 year later | 71 | 8 | 9 | 3 | 0.04 | 1 | 2 |
| fixed | as published 3 years later | 64 | 8 | 4 | 4 | 0.06 | 4 | 0 |
| fixed | latest (today) | 76 | 8 | 9 | 3 | 0.04 | 1 | 2 |
| real_time | as published 1 year later | 71 | 7 | 8 | 1 | 0.01 | 0 | 1 |
| real_time | as published 3 years later | 64 | 7 | 3 | 4 | 0.06 | 4 | 0 |
| real_time | latest (today) | 76 | 7 | 6 | 5 | 0.07 | 3 | 2 |

## Table: outcomes

Outcomes: payroll growth and unemployment change over the next 4 quarters (latest-vintage data) and share followed by an NBER recession within 8 quarters. _diff = divergence minus other quarters. Recession and 2020-21 quarters excluded.

| sample | gdp_measure | threshold_rule | n_divergence | n_other | episodes | next4q_payroll_yoy_div | next4q_payroll_yoy_other | next4q_unrate_chg_div | next4q_unrate_chg_other | recession_8q_div | recession_8q_other | next4q_payroll_yoy_diff | next4q_unrate_chg_diff | recession_8q_diff |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1971+, other quarters incl. recessions (Study A as published) | latest | fixed | 36 | 178 | 16 | 2.59 | 1.17 | -0.52 | 0.17 | 0.25 | 0.38 | 1.41 | -0.69 | -0.13 |
| 1971+ (Study A window) | latest | fixed | 36 | 148 | 16 | 2.59 | 1.68 | -0.52 | -0.11 | 0.25 | 0.28 | 0.90 | -0.41 | -0.03 |
| 2003-Q4+ archive window | first published | fixed | 8 | 68 | 3 | 1.59 | 1.03 | -0.47 | -0.08 | 0.00 | 0.24 | 0.56 | -0.39 | -0.24 |
| 2003-Q4+ archive window | as published 1 year later | fixed | 9 | 62 | 2 | 1.60 | 1.03 | -0.52 | -0.07 | 0.00 | 0.26 | 0.57 | -0.46 | -0.26 |
| 2003-Q4+ archive window | as published 3 years later | fixed | 4 | 60 | 2 | 1.52 | 1.15 | -0.44 | -0.14 | 0.00 | 0.27 | 0.37 | -0.30 | -0.27 |
| 2003-Q4+ archive window | latest (today) | fixed | 9 | 67 | 4 | 1.50 | 1.03 | -0.40 | -0.08 | 0.00 | 0.24 | 0.47 | -0.32 | -0.24 |
| 2003-Q4+ archive window | first published | real_time | 7 | 69 | 2 | 1.54 | 1.04 | -0.47 | -0.09 | 0.00 | 0.23 | 0.50 | -0.38 | -0.23 |
| 2003-Q4+ archive window | as published 1 year later | real_time | 8 | 63 | 2 | 1.54 | 1.04 | -0.52 | -0.07 | 0.00 | 0.25 | 0.49 | -0.44 | -0.25 |
| 2003-Q4+ archive window | as published 3 years later | real_time | 3 | 61 | 1 | 1.57 | 1.15 | -0.43 | -0.14 | 0.00 | 0.26 | 0.42 | -0.29 | -0.26 |
| 2003-Q4+ archive window | latest (today) | real_time | 6 | 70 | 4 | 1.45 | 1.06 | -0.35 | -0.10 | 0.00 | 0.23 | 0.39 | -0.25 | -0.23 |

## Table: relationship_strength

Pearson correlations over identical quarters; overlapping 4-quarter outcomes make effective sample sizes much smaller than n.

| gdp_measure | n | corr_gap_next4q_unrate_chg | corr_gap_next4q_payroll_yoy | gap_mean | gap_std |
|---|---|---|---|---|---|
| first published | 71 | -0.03 | -0.10 | 1.05 | 1.49 |
| latest (today) | 71 | -0.01 | -0.11 | 1.10 | 1.33 |

## Table: current

Fixed thresholds are Study A's (1971+, latest data).

| quarter | gdp_yoy_first | gdp_yoy_latest | payroll_yoy_latest | gap_first | gap_latest | fixed_gap_threshold | fixed_gdp_floor | revision_needed_to_cross | share_past_revisions_that_large |
|---|---|---|---|---|---|---|---|---|---|
| 2026-Q3 | 2.07 | 2.29 | 0.31 | 1.76 | 1.98 | 2.00 | 2.91 | 0.62 | 0.08 |

## Table: divergence_quarters

Quarters classified as divergence under at least one GDP measure (fixed thresholds).

| quarter | first_published | first | after_1y | after_3y | latest | pay_yoy | rt_gap_thr | div_first | div_after_1y | div_after_3y | div_latest |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2003-Q4 | 2004-01-30 00:00:00 | 4.29 | 4.39 | 3.68 | 4.30 | -0.05 | 2.09 | True | True | True | True |
| 2004-Q1 | 2004-04-29 00:00:00 | 4.88 | 5.04 | 4.35 | 4.34 | 0.38 | 2.10 | True | True | True | True |
| 2004-Q2 | 2004-07-30 00:00:00 | 4.77 | 4.63 | 4.13 | 4.23 | 1.11 | 2.10 | True | True | True | True |
| 2004-Q3 | 2004-10-29 00:00:00 | 3.92 | 3.82 | 3.17 | 3.49 | 1.36 | 2.15 | True | True | False | True |
| 2004-Q4 | 2005-01-28 00:00:00 | 3.73 | 3.76 | 3.15 | 3.35 | 1.55 | 2.18 | True | True | False | False |
| 2005-Q1 | 2005-04-28 00:00:00 | 3.56 | 3.64 | 3.18 | 3.91 | 1.59 | 2.20 | False | True | False | True |
| 2005-Q2 | 2005-07-29 00:00:00 | 3.62 | 3.10 | 3.01 | 3.62 | 1.58 | 2.17 | True | False | False | True |
| 2010-Q2 | 2010-07-30 00:00:00 | 3.17 | 3.30 | 2.51 | 2.91 | -0.77 | 2.12 | True | True | False | True |
| 2010-Q3 | 2010-10-29 00:00:00 | 3.11 | 3.51 | 3.03 | 3.34 | -0.05 | 2.13 | True | True | True | True |
| 2010-Q4 | 2011-01-28 00:00:00 | 2.79 | 3.14 | 2.77 | 2.78 | 0.58 | 2.14 | False | True | False | False |
| 2024-Q2 | 2024-07-25 00:00:00 | 3.12 | 3.04 |  | 3.29 | 1.27 | 1.97 | False | False | False | True |

## Sensitivity

- Fixed (Study A) vs real-time thresholds reported side by side; horizons 1y/3y after first publication.

## Limitations

- Partially point-in-time: payroll employment and the unemployment rate are latest-vintage; payroll benchmark revisions (often several hundred thousand jobs) are not reflected. BLS does not offer machine-readable payroll vintages to this lab (bls.gov blocks automated clients; cesvin files are manual downloads).
- The archive starts in 2003; the 2003-Q4+ window contains one recession plus the pandemic, so outcome comparisons rest on few independent episodes.
- NBER recession dates are known only ex post; excluding recession quarters uses information unavailable at the time.
- Overlapping 4-quarter outcomes; no significance tests are claimed.
- Descriptive: no predictive claim is made for the divergence classification.

## Next steps

- Add payroll vintages (manual BLS cesvin import) to make the study fully point-in-time.

Indicators: GDP, PAYROLLS, UNRATE. Sources and terms: docs/data-sources.md.
