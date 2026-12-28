# Module 6: Economic research methodology

Goal: judge a historical macro finding, including this lab's own, before believing it: which data vintage it
used, what was knowable when, what the base rate was, whether mean reversion or a confounder explains it, how many
independent observations stand behind it, and whether it survives out of sample. The worked examples are the lab's
actual results on the author's installation (data as of 2026-12-18; regenerate yours with `uv run macro study all`)
and the BEA archive vintages (`uv run macro vintages --load`). Commands assume the repo root. Answer keys are at the
end; work the numbers first. Numbers not taken from the lab are labelled **hypothetical**.

## 1. Reading

### 1.1 Data revisions
Most macro data are estimates that improve as source data arrive: GDP is estimated three times in three months,
then revised at annual updates and comprehensive revisions (which also change definitions, e.g. the 2013
capitalization of R&D). Payrolls are revised in each of the next two monthly releases and benchmarked annually.
CPI NSA is final when issued. The lab's revision study (BEA Data Archive, 92 quarters first published since
2003-Q4) measures:
- real GDP growth (SAAR): mean absolute revision first → latest archived **1.07pp**, mean +0.15pp, 80% of
  revisions between −1.59 and +1.59pp; second − first only 0.38pp, third − first 0.49pp. Most movement comes at
  annual and comprehensive updates: the mean gap to the latest estimate is 1.20pp at first release, 0.97pp after
  1 year and 0.35pp after 5 years;
- the first estimate put growth in a different band (contraction / below 2% / 2% or more) than the latest in
  **25%** of quarters, and changed the sign of growth in 7;
- revisions were larger near NBER turning points (1.75pp vs 0.92pp; n = 17 vs 75, few turning points);
- monthly PCE inflation is far more reliable (core y/y mean absolute revision 0.17pp over 207 months);
- the **personal saving rate** is the least reliable: first prints were revised by 1.72pp on average, mostly up
  (mean **+1.36pp**, 78% up, 274 months). It is a residual of two large aggregates (Module 1 §1.5).
Revisions can be **news** (the later estimate adds information the first lacked; revisions are unpredictable) or
**noise** (the first estimate is a noisy measure; revisions correlate negatively with it). The study finds a
correlation of −0.19 between first estimates and later revisions: a little noise, mostly not predictable.

### 1.2 Historical vintages
A **vintage** is the whole dataset as published on a date. The lab keeps two kinds of history apart:
- `observations`: **latest vintage** backfill (today's view of the past) plus forward-observed revisions;
- `release_vintages`: true archived releases from the BEA Data Archive (`macro vintages KEY`), from 2003-12.
Each study declares a **vintage mode**: `latest` (what happened by today's measurement), `real_time` (what was
published at the time) or `mixed` (both, compared). Studies A–D are `latest`; the revision study is `mixed`.
Coverage limits: no payroll or unemployment-rate vintages (bls.gov refuses automated clients), and "first" means
first *archived*, which equals first published only for periods with `complete_history` (`docs/vintages.md`).

### 1.3 Look-ahead bias
Look-ahead bias is using information in a historical test that was not available at the decision date. Sources:
1. **Revised data:** latest-vintage values replace what was known (exercise 3).
2. **Publication lags:** Q3 GDP is dated 2026-07-01 (period start) but was first published 2026-10-29. Joining on
   the period date leaks four months of information. Use publication dates (`as_published_on`).
3. **Announcement vs effective dates:** the reverse problem; ECB_DFR is dated by effective date, so a decision
   already public appears later (Module 5 exercise 4).
4. **Hindsight in definitions:** thresholds chosen after seeing the data, percentiles computed over the full
   sample (including the future), NBER dates (announced months or years later). The lab's Studies use full-sample
   percentiles: fine for description, not for a real-time rule.
5. **Survivorship and selection:** studying only series, assets or episodes that still exist or that someone
   noticed.

### 1.4 Base rates
A conditional frequency means nothing without the **unconditional** one. "After accelerations, inflation was still
elevated six months later 53% of the time" is impressive only against the share of *all* months in which that was
true: 47% in Study C. Always ask: compared with what? Report both, and the sample size of each.

### 1.5 Mean reversion
Extreme readings are partly extreme by chance and tend to be followed by less extreme ones (regression to the
mean), and many macro growth rates are cyclically mean-reverting. Any episode defined by an extreme value (strong
spending, a large gap, a fast acceleration) will look like it "reverses" even if the conditioning story is
irrelevant. The fix is a **matched control**: compare with other periods equally extreme on the selection variable
but without the feature of interest. Study B did this: the spending slowdown after low-saving episodes was smaller
than after equally strong spending periods, so it was not distinctive (exercise 5).

### 1.6 Confounding; correlation vs causation
A confounder drives both the "cause" and the "outcome". Study D's real-yield-led rises coincide with hiking cycles
(the policy midpoint rose 0.91pp in the next 12 months, vs 0.11pp on average): weaker payrolls afterwards may
reflect policy, the cycle, or the real-yield rise. Study A's divergence episodes are often early recoveries, where
hiring lags output mechanically. Correlation also arises from reverse causation, common trends, selection and
chance. Descriptive studies show associations; causal claims need identification (natural experiments,
instruments, high-frequency event windows) or at least a mechanism with testable implications and the
confounders measured. The lab's rule: "historical relationships are not evidence of predictive power", let alone
causation.

### 1.7 Sample size and overlapping windows
Monthly data with 12-month outcomes overlap: consecutive observations share 11 of 12 months, so 766 regression
rows are not 766 independent facts. Effective sample size is closer to the number of non-overlapping windows
(roughly n / horizon) and, for episodes, to the number of **independent episodes** (Study A: 36 quarters but 16
episodes). Standard OLS errors are too small under overlap; **HAC** (Newey–West, 1987) errors with lags at least
the overlap length partly correct this, but with few effective observations they are themselves unreliable.
Clustering in time matters too: several events in one cycle (Study D: 2022-02 and 2022-04) are close to one event.

### 1.8 Out-of-sample evaluation
In-sample fit (R², t-statistics on the estimation sample) overstates how well a rule would have worked:
definitions, thresholds and variables were chosen with the whole history in view. Levels of evidence, weakest to
strongest:
1. in-sample description (all of Studies A–D);
2. **split-sample** stability (does the result hold in both halves, or before and after a regime change such as
   anchored expectations around 1995?);
3. **pseudo out-of-sample**: estimate on data up to t, predict t + h, roll forward (walk-forward), using
   **real-time vintages** where they exist;
4. **true forward evaluation**: record the prediction now and score it after the horizon. The lab's
   `signal_evaluations` table does this; no signal has matured yet.
Always compare with a **naive baseline** (no change, the unconditional mean, the last value). Testing many
definitions and reporting the best one (multiple comparisons) inflates false discoveries; the lab reports full
sensitivity grids instead of the best cell.

### 1.9 Research uncertainty
State what kind of claim a finding is (descriptive, predictive, causal), its vintage mode, sample sizes
(observations, episodes, effective n), sensitivity range, known confounders, and what would invalidate it. Prefer
ranges and medians to single means when n is small. Write "consistent with" rather than "shows" when the design
cannot exclude alternatives. Uncertainty has layers: sampling (few episodes), measurement (revisions), model
(definitions, thresholds) and regime (the past may not resemble the future).

## 2. Primary documentation

- BEA, Data Archive (historical release vintages; the lab's source): https://apps.bea.gov/histdata/
- BEA, *Survey of Current Business* (January 2021), *The Revisions to GDP, GDI, and Their Major Components*:
  https://apps.bea.gov/scb/issues/2021/01-january/0121-revisions-to-gdp-gdi.htm
- BEA, What to know about GDP: https://www.bea.gov/resources/learning-center/what-to-know-gdp
- BEA, Gross domestic product (release page): https://www.bea.gov/data/gdp/gross-domestic-product
- BEA, Personal saving rate: https://www.bea.gov/data/income-saving/personal-saving-rate
- BEA, Release schedule: https://www.bea.gov/news/schedule
- BEA, *NIPA Handbook*: https://www.bea.gov/resources/methodologies/nipa-handbook
- BLS, CES net birth-death, revisions and benchmark articles: https://www.bls.gov/web/empsit/cesbmart.htm and
  CES revisions between estimates: https://www.bls.gov/web/empsit/cesnaicsrev.htm. These two bls.gov links were
  not checked automatically because bls.gov blocks automated clients.
- NY Fed, Measuring the natural rate of interest (model estimates that are revised and uncertain):
  https://www.newyorkfed.org/research/policy/rstar
- Federal Reserve Board, Finance and Economics Discussion Series (staff research, incl. real-time data work):
  https://www.federalreserve.gov/econres/feds/index.htm
- Lab documents: `docs/research-framework.md` (vintage modes, tools), `docs/vintages.md` (archive coverage and
  caveats), `docs/methodology.md` (assessment rules) and the study files in `research/studies/`.

## 3. Exercises (real data)

Run `uv run macro vintages GDP_GROWTH_SAAR_PUBLISHED --n 12`, `uv run macro vintages SAVING_RATE --n 8`, and read
`research/studies/2026-12-18-gdp-pce-revisions.md`, `-growth-employment-divergence.md`,
`-household-spending-sustainability-2.md`, `-inflation-persistence.md` and `-real-yield-driven-rises.md`.

1. **Revisions in the latest 12 quarters.** First and latest archived real GDP growth (SAAR, %): 2023-Q4 3.3 → 3.6;
   2024-Q1 1.6 → 1.4; Q2 2.8 → 3.6; Q3 2.8 → 3.2; Q4 2.3 → 2.4; 2025-Q1 −0.3 → 0.1; Q2 3.0 → 4.0; Q3 4.3 → 3.9; Q4
   1.4 → 0.2; 2026-Q1 2.0 → 2.5; Q2 1.5 → 2.2; Q3 3.4 → 4.3. (a) Compute the mean absolute and mean signed revision.
   (b) Count band changes (contraction / below 2% / 2% or more). (c) Compare with the 92-quarter study (1.07pp,
   25%). Why are recent revisions smaller, and does that make recent first estimates more accurate? (d) Which
   quarter changed its sign, and what would a "contraction" rule have said in real time?
2. **Saving rate first prints.** First → latest archived (%): Mar 2026 3.6 → 5.1; Apr 2.6 → 4.4; May 3.0 → 4.3; Jun
   2.7 → 4.2; Jul 3.0 → 4.4; Aug 4.1 → 3.9; Sep 3.8 → 3.6; Oct 4.1 (one release). June's third release (2026-09-30)
   was 4.4 after 2.7 and 2.6. (a) Compute the mean revision for Mar–Jul and compare with the study's +1.36pp. (b) What
   do Mar–Jul share that Aug–Oct do not? (c) Study B says the current quarter meets its episode definition (saving
   rate 3.9%, 10th percentile of its trailing decade). **Hypothetically** add the historical mean revision. What
   would you need to check before saying whether the definition would still be met? (d) Why must you not "correct"
   the stored values by +1.36pp?
3. **Look-ahead in a simple rule.** Rule: flag "weak growth" when the latest known quarterly real GDP growth is below
   2% SAAR. Using the vintage table: (a) What did the rule say on 2026-08-01, and what does a latest-vintage
   back-test say for the same quarter? (b) What was the latest known Q3 2026 growth on 2026-10-15, 2026-11-01 and
   2026-12-01? (c) The latest-vintage store dates Q3 at 2026-07-01. What goes wrong if a back-test joins on that
   date? (d) 2025-Q1 was first published at −0.3%. What does the latest vintage say, and what does that imply for
   a study of "quarters with negative growth"?
4. **Base rates and a sample split (Study C).** 57 accelerations; still above the starting y/y six months later in
   53% vs a 47% base rate; 65% for accelerations above 1pp (23 events). In the accelerations table, 17 of the 28
   events before 1995 persisted and 13 of the 29 from 1995 on. (a) How many of the 57 persisted? (b) **Ignoring
   dependence**, compute the binomial standard error of a 47% share with n = 57 and compare with the 6pp gap. (c)
   Compute the pre- and post-1995 persistence shares. (d) Why can't you compare them with 47%? (e) What does the
   split suggest about pooling regimes?
5. **Mean reversion and the matched control (Study B).** Real PCE y/y: episode quarters 4.05% → 3.20% four quarters
   later, mean change −0.93pp (n = 58); all other quarters 3.07% → 3.19%, +0.12pp (n = 249); control (other quarters
   with spending at least as strong) 5.70% → 3.71%, −1.99pp (n = 65). (a) Compute the episodes' change relative to all
   other quarters and relative to the control. (b) Why does the first comparison suggest a "saving effect" and the
   second not? (c) 4.05 − 3.20 = 0.85, not 0.93. Why can the reported mean change differ from the difference in
   means? (d) The control started at 5.70%, not 4.05%. How would you build a tighter control?
6. **Overlapping windows and HAC (Study C).** The regression of the next-12-month change in core y/y on the
   acceleration gives 0.49 (HAC SE 0.13, t = 3.66, 12 lags), n = 766 months, R² = 0.13. (a) Roughly how many
   non-overlapping 12-month windows are there? (b) Why would ordinary OLS errors overstate significance here, and why
   12 lags? (c) What does R² = 0.13 say about using the acceleration to predict core inflation? (d) The journal calls
   this "a weak association on overlapping data". Is that consistent with t = 3.7?
7. **Small samples and confounding (Study D).** Nine real-led episode starts; the 2026-08 start has no outcomes yet.
   Next-12-month change in payroll growth (pp): 2003-08 +1.70, 2006-03 −0.88, 2007-06 −1.54, 2013-06 +0.19, 2022-02
   −2.38, 2022-04 −2.39, 2023-01 −1.72, 2023-09 −0.89. (a) Verify the reported mean (−0.99pp) and say over how many
   episodes it is computed. (b) Compute the median. (c) Recompute the mean without the two 2022 starts. (d) The
   sensitivity grid ranges from −0.49 to −1.36pp for payrolls. What does that say? (e) The policy midpoint rose
   0.91pp after real-led starts and 0.81pp after compensation-led starts (payrolls +1.62pp). Name the confounder and
   one design that would address it.
8. **Study A, latest vs first-published GDP.** A point-in-time rerun of Study A (episodes defined on first-published
   GDP growth from the BEA archive) is saved as `research/studies/*growth-employment-divergence-pit*.md`. Open it
   next to `2026-12-18-growth-employment-divergence.md`. (a) How many divergence quarters and episodes does each
   version find? (b) Which episodes appear in only one version? (c) Do the outcome comparisons (payroll growth four
   quarters later, recession within eight quarters) keep their direction? (d) Given the revision study (1.07pp mean
   absolute revision, 25% band changes), which version answers "what would a researcher have seen at the time"?

## 4. Research questions

- Do GDP revisions cluster at annual updates in a way that could be anticipated (e.g. by GDI vs GDP gaps)?
- Does Study B's episode definition still select the current quarter with first-published saving rates? (Rerun
  with `real_time` mode.)
- Does Study C's persistence difference survive a split at 1995 with sub-period base rates, and a walk-forward test
  against a naive "no change" baseline?
- How many of the lab's signals beat a naive baseline once forward evaluations mature (`signal_evaluations`)?
- How large are payroll revisions around turning points? (Needs the BLS CES vintage file, imported manually.)

## 5. Knowledge check

1. What is the difference between a latest-vintage and a real-time (point-in-time) dataset, and which does each
   of the lab's Studies A–D and the revision study use?
2. Name four sources of look-ahead bias.
3. A rule is right 60% of the time. What else do you need to know before calling it informative?
4. Why does conditioning on an extreme value produce apparent reversals, and what is the standard fix?
5. Give an example of confounding in the lab's studies and one way to address it.
6. Why do overlapping outcome windows inflate t-statistics, and what do HAC errors do about it?
7. Order these from weakest to strongest evidence: forward evaluation, in-sample fit, split-sample stability,
   pseudo out-of-sample walk-forward on real-time vintages.

## Answer key

1. (a) Revisions: +0.3, −0.2, +0.8, +0.4, +0.1, +0.4, +1.0, −0.4, −1.2, +0.5, +0.7, +0.9. Absolute sum 6.9 / 12 =
   0.575pp; signed sum 3.3 / 12 = +0.275pp. (b) Two of 12 (17%): 2025-Q1 (contraction → below 2%) and 2026-Q2
   (below 2% → 2% or more). (c) Smaller than 1.07pp and 25% because recent quarters have been through fewer annual
   and comprehensive updates (the stabilization table: estimates keep moving for years). They are "less revised so
   far", not more accurate. (d) 2025-Q1 (−0.3 → +0.1). In real time a contraction rule fired; on today's data that
   quarter was not a contraction.
2. (a) (1.5 + 1.8 + 1.3 + 1.5 + 1.4) / 5 = 7.5 / 5 = +1.50pp, close to the study's +1.36pp mean. (b) They were
   published before the 2026-09-30 release, which revised them up (consistent with BEA's annual update; June's
   third release jumped 2.6 → 4.4 there); Aug–Oct were first published after it and have not been through an
   annual update. (c) Hypothetically 3.9 + 1.36 = 5.26%. You would need the trailing-10-year saving distribution in
   the same vintage (its percentiles move with the revision too) and the definition's other condition (spending
   vs income growth, also revised); the right test is to rerun Study B in `real_time` mode. (d) A historical mean
   is not a forecast of this month's revision (and revisions have a wide spread, p10 −0.70 to p90 +3.47pp); storing
   adjusted values would be synthetic data, which the lab forbids.
3. (a) On 2026-08-01 the latest known Q2 was 1.5% (first, 2026-07-30): flag. A latest-vintage back-test sees 2.2%:
   no flag. (b) 2026-10-15: Q3 unknown (latest known quarter Q2, 2.2% from 2026-09-30). 2026-11-01: 3.4%
   (2026-10-29). 2026-12-01: 4.3% (2026-11-25). (c) It uses Q3 growth about four months before it existed (and in
   its revised form). Join on publication date (`as_published_on`). (d) +0.1%: the quarter would drop out of a
   latest-vintage list of negative quarters; a study of "what followed negative prints" must use first releases.
4. (a) 0.53 × 57 ≈ 30 (the table shows 30 True, 27 False). (b) SE = √(0.47 × 0.53 / 57) = √0.00437 = 0.066, i.e.
   6.6pp; the 6pp gap is under one SE, before even accounting for clustered, overlapping events. (c) 17 / 28 = 61%;
   13 / 29 = 45%. (d) The 47% base rate pools all months since 1960; sub-period base rates are not reported, and
   the unconditional persistence of inflation may itself differ by regime. (e) The pooled 53% mixes a period with
   a higher persistence share and one with a lower share; pooled statistics may describe neither (the study's own
   limitation and next step: split at 1995).
5. (a) vs all others: −0.93 − 0.12 = −1.05pp. vs control: −0.93 − (−1.99) = +1.06pp (episodes slowed less). (b) All
   other quarters include many with ordinary spending growth, which do not revert; the control matches on strong
   spending, so it removes mean reversion, and then the low-saving episodes look no worse (even better).
   (c) The mean change is computed only over quarters with an outcome four quarters later (the event study has
   n = 55 at h = 4; the latest episode quarters have no outcome yet), while the 4.05% average includes all 58.
   (d) Match on the starting growth level (e.g. within ±0.5pp of each episode quarter), the cycle phase and the
   decade, or regress the change on the starting level and an episode dummy.
6. (a) 766 / 12 ≈ 64. (b) Consecutive 12-month outcomes share 11 months, so residuals are strongly autocorrelated;
   OLS assumes independence and understates the standard error. Twelve lags cover the overlap length.
   (c) The acceleration explains 13% of the variance of the next-12-month change; 87% is unexplained, so it is a
   weak predictor even if the coefficient is non-zero in sample. (d) Yes: a t-statistic measures whether the
   coefficient differs from zero (with HAC errors that may still be optimistic with ~64 effective windows), not
   whether the relationship is strong or usable; in-sample, latest-vintage, no out-of-sample test.
7. (a) 1.70 − 0.88 − 1.54 + 0.19 − 2.38 − 2.39 − 1.72 − 0.89 = −7.91; −7.91 / 8 = −0.99pp, over 8 episodes (not 9).
   (b) Sorted: −2.39, −2.38, −1.72, −1.54, −0.89, −0.88, +0.19, +1.70; median (−1.54 − 0.89) / 2 = −1.215pp.
   (c) (−7.91 + 2.38 + 2.39) / 6 = −3.14 / 6 = −0.52pp: two overlapping starts from one cycle drive half the mean.
   (d) The sign is robust to the definition, the size is not (a factor of almost three); with 5–18 starts per cell,
   cells share most episodes, so the grid is not independent confirmation. (e) The policy cycle (both groups were
   followed by similar tightening, +0.91 vs +0.81pp); condition on the policy path (compare real-led vs
   compensation-led rises within hiking cycles), use high-frequency event windows around policy announcements,
   or add a term-premium decomposition.
8. See the study's comparison table (and its episodes table and sensitivity section) for (a)–(c). (d) The
   point-in-time version; the latest-vintage version answers "what happened by today's measurement".

Knowledge check: (1) Latest vintage = today's revised values for all past periods; real-time = values as published
on each date. Studies A–D use latest; the revision study uses true archived releases (mixed mode). (2) Revised data,
publication lags (period date vs release date), definitions or thresholds chosen with hindsight (including
full-sample percentiles and NBER dates), survivorship/selection (also: announcement vs effective dates in the other
direction). (3) The base rate (how often the outcome occurs anyway), the sample size and independence of the
events, and whether it holds out of sample against a naive baseline. (4) Extreme values contain a transitory
component, so the next value is on average less extreme; compare with a matched control equally extreme on the
selection variable. (5) Study D: hiking cycles drive both real-yield rises and later labor-market weakness;
condition on the policy cycle or use event windows. (Study A: recoveries widen the output–payroll gap
mechanically; exclude or match on cycle phase.) (6) Overlapping outcomes are autocorrelated, so OLS standard errors
are too small; HAC (Newey–West) errors allow for autocorrelation up to a lag length, but with few effective
observations they remain imprecise. (7) In-sample fit < split-sample stability < pseudo out-of-sample walk-forward on
real-time vintages < forward evaluation.
