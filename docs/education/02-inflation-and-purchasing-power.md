# Module 2: Inflation and purchasing power

Goal: read a CPI or PCE release, and the wage and market data around it, without the usual mistakes (mixing
measures, mixing horizons, reading breakevens as forecasts). Every exercise uses data stored in this lab (latest
vintage as of 2026-12-18). Commands assume the repo root. Answer keys are at the end; work the numbers first.
Numbers not taken from the lab are labelled **hypothetical**.

## 1. Reading

### 1.1 Price levels vs inflation rates
A price index is a **level** (CPI-U: 1982–84 = 100; PCE: BEA reference year = 100). The level means nothing on
its own; only ratios of levels do. Inflation is the **rate of change** of the level. "Inflation is falling" means
prices are rising more slowly, not that prices are falling (that is deflation). Purchasing power is the inverse
of the level: if the CPI rises 4%, a fixed dollar amount buys 1/1.04 − 1 ≈ 3.8% less (**hypothetical**). A lower
inflation rate does not give back past price increases; the level stays higher.

### 1.2 CPI vs PCE
| | CPI-U (BLS) | PCE price index (BEA) |
|---|---|---|
| Scope | Out-of-pocket spending by urban consumers | Goods and services bought by households and nonprofits serving households, **plus** spending on their behalf (e.g. employer-paid health insurance, Medicare/Medicaid payments to providers) and imputed items (e.g. financial services without explicit charges) |
| Weights | Consumer Expenditure Survey; updated annually, with a lag | NIPA spending estimates (largely business surveys); change every period |
| Formula | Modified Laspeyres at the upper level (fixed basket between weight updates); geometric means within most item strata | Fisher-ideal chain-type index; captures substitution **between** categories each period |
| Revisions | Not revised (NSA); seasonal factors revised for 5 years | Revised with every NIPA update |
| Role | Indexation (Social Security, tax brackets, **TIPS principal**) | FOMC's longer-run 2% objective is stated in headline PCE |

Many PCE prices are CPI components re-weighted; others come from the PPI (e.g. medical services). The gap
between them decomposes into **scope**, **weight**, **formula** and "other" effects. Shelter carries a much
larger weight in CPI than in PCE, so shelter inflation moves CPI more (look the weights up in exercise 5).

### 1.3 Headline vs core
Core excludes food and energy because they are volatile and mostly driven by supply shocks the central bank
cannot offset in the short run. Core is a **gauge of underlying inflation**, not a better measure of the cost of
living: households pay for food and energy. Headline − core is the combined contribution of food and energy
(approximately; weights matter). Core can mislead when energy shocks pass through to core (airfares, freight).

### 1.4 Seasonal adjustment
Raw prices have recurring calendar patterns (apparel seasons, energy, new-model vehicles). Seasonally adjusted
(SA) series remove an estimated pattern so consecutive months are comparable. Factors are estimates: BLS revises
CPI seasonal factors each February for the previous five years, and BEA revises PCE with NIPA updates. Y/y changes
are largely unaffected by seasonality; short-horizon rates (m/m, 3m) depend on it, and "residual seasonality"
(e.g. a run of hot Januaries) is a known risk. TIPS index to **NSA** CPI.

### 1.5 Momentum: m/m, 3m/6m annualized, y/y
- m/m compounded to an annual rate: `((P_t / P_{t−1})^12 − 1) × 100`. A steady 0.3% m/m is 3.66% annualized,
  not 3.6% (**hypothetical**; compounding).
- 3m annualized: `((P_t / P_{t−3})^4 − 1) × 100`; 6m: `((P_t / P_{t−6})^2 − 1) × 100`.
- y/y: `(P_t / P_{t−12} − 1) × 100`. It averages twelve months and turns late; it also changes when an old month
  drops out ("base effects"), not only when the new month is hot or cold.

The lab's momentum rule (`docs/methodology.md`): 3m annualized minus y/y > +0.5pp = accelerating, < −0.5pp =
decelerating, else steady. The 0.5pp band is a judgment call. 3m rates are noisy; one month moves them a lot.

### 1.6 Real wages
Real wage growth = `(1 + nominal wage growth) / (1 + inflation) − 1` ≈ nominal − inflation. Average hourly
earnings (AHE) are affected by **composition**: if low-wage jobs are cut, the average rises with no one getting
a raise. Choice of deflator matters (CPI vs PCE), and so does the horizon. A positive real wage change does not
imply real household income growth (hours, employment, taxes and transfers also matter).

### 1.7 Inflation expectations: surveys vs markets
- **Survey-based:** households (NY Fed Survey of Consumer Expectations, University of Michigan survey) and
  professional forecasters (Philadelphia Fed SPF). Direct, but household answers are dispersed, sensitive to
  recent food and gas prices, and are not about a specific index.
- **Market-based:** prices of inflation-linked instruments (TIPS breakevens, inflation swaps). Continuous and
  forward-looking, but they embed premia (1.8) and are about **CPI-U NSA**, not PCE.
- **Model-based:** term-structure models that combine yields and surveys to split compensation into expected
  inflation and premia (e.g. Fed Board staff work). Estimates, with model uncertainty.

The lab has no survey data loaded. Adding one requires verifying terms first (`docs/data-sources.md`).

### 1.8 Inflation compensation (breakeven)
Breakeven ≈ nominal Treasury yield − TIPS real yield at the same maturity. It is the inflation rate at which a
buy-and-hold investor would earn the same in both. It is **inflation compensation**, not a pure expectation:

`breakeven = expected inflation + inflation risk premium − TIPS liquidity premium` (± technical effects such as
the TIPS deflation floor and indexation lag).

The inflation risk premium (compensation for uncertainty about inflation) can be positive or negative. TIPS are
less liquid than nominal Treasuries, so their yields are pushed up, which pushes breakevens **down**. Liquidity
premia have been large in stress episodes (see the Fed Board paper in section 2). The lab calls this quantity
"inflation compensation" and never "expected inflation".

### 1.9 Measurement limitations
- **Shelter and OER:** owners' equivalent rent imputes what owners would pay to rent their home, inferred from
  rents in the CPI housing survey. It is not house prices or mortgage payments. Rents in the survey reset only
  when leases renew, so CPI shelter lags market rents by many months.
- **Quality adjustment:** when a product changes, BLS separates price change from quality change (hedonic
  models for some items). Errors go both ways and are hard to measure.
- **Substitution:** a fixed-basket index overstates cost-of-living increases when consumers substitute towards
  cheaper items. Geometric means handle substitution within strata, the PCE chain index between categories;
  the chained C-CPI-U (BLS) also does so, but it is revised.
- **New goods, outlets and data gaps:** new products enter late; collection can be disrupted.
- **This lab's gap:** BLS published no CPI for **October 2025** (collection was disrupted during the lapse in
  federal appropriations that autumn). The lab stores the month as missing and never interpolates, so every
  change that needs October 2025 is also missing (exercise 3). PCE has a 2025-10 value; how BEA estimated it is
  a research question below.

## 2. Primary documentation

- BLS Handbook of Methods, Consumer Price Index chapter: https://www.bls.gov/opub/hom/cpi/
- BLS CPI questions and answers: https://www.bls.gov/cpi/questions-and-answers.htm
- BLS CPI quality adjustment: https://www.bls.gov/cpi/quality-adjustment/
- BLS CPI seasonal adjustment: https://www.bls.gov/cpi/seasonal-adjustment/
- BLS factsheet, owners' equivalent rent and rent: https://www.bls.gov/cpi/factsheets/owners-equivalent-rent-and-rent.htm
- BLS CPI relative importance (weights): https://www.bls.gov/cpi/tables/relative-importance/
  The six bls.gov links above were not checked automatically because bls.gov blocks automated clients.
- BEA, PCE price index: https://www.bea.gov/data/personal-consumption-expenditures-price-index
- BEA, PCE excluding food and energy:
  https://www.bea.gov/data/personal-consumption-expenditures-price-index-excluding-food-and-energy
- BEA, What is the core PCE price index? https://www.bea.gov/help/faq/518
- BEA, *NIPA Handbook* (chapter 5, Personal consumption expenditures, including prices):
  https://www.bea.gov/resources/methodologies/nipa-handbook
- Federal Reserve Board, FOMC *Statement on Longer-Run Goals and Monetary Policy Strategy*:
  https://www.federalreserve.gov/monetarypolicy/files/FOMC_LongerRunGoals.pdf
- NY Fed, Survey of Consumer Expectations: https://www.newyorkfed.org/microeconomics/sce
- Treasury (TreasuryDirect), TIPS: https://www.treasurydirect.gov/marketable-securities/tips/
- Treasury, yield curve methodology (nominal and real par curves):
  https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology
- Federal Reserve Board, FEDS 2014-24, D'Amico, Kim and Wei, *Tips from TIPS: the informational content of
  Treasury Inflation-Protected Security prices*: https://www.federalreserve.gov/pubs/feds/2014/201424/201424abs.html

## 3. Exercises (real data)

Run `uv run macro series CPI --n 16`, `CPI_CORE`, `PCE_PRICE`, `PCE_CORE`, `AHE`, `UST10Y`, `TIPS10Y` (use
`--n 270` to reach a year back on daily series) and `uv run macro report --no-save`.

1. **Level vs rate.** CPI-U (SA) was 325.063 in Nov 2025 and 337.196 in Nov 2026. (a) Compute y/y inflation.
   (b) CPI fell 0.083% m/m in Nov 2026. Did the cost of living fall? Did inflation "end"? (c) By how much did the
   purchasing power of a dollar change over the year?
2. **Annualizing and compounding.** Core PCE was 129.395 (Apr 2026), 130.148 (Jul), 130.929 (Sep), 131.312 (Oct)
   and 127.165 (Oct 2025). Compute (a) the m/m change for Oct compounded to an annual rate, (b) 3m annualized,
   (c) 6m annualized, (d) y/y. (e) Compare 3m annualized with 4 × the 3-month change. (f) Apply the lab's momentum
   rule. Why does the label differ from core CPI's (Nov 2026: 3m 3.56%, y/y 2.93%)?
3. **The missing month.** CPI has no observation for 2025-10 (Sep 2025 324.245, Nov 2025 325.063). (a) List
   every CPI statistic in the `macro series CPI` table that is blank because of it. (b) Compute the two-month
   change Sep → Nov 2025 and its annualized rate. (c) Why must you not split it into "0.126% per month"? (d) What
   is the latest same-month comparison of CPI y/y vs PCE y/y that avoids the gap?
4. **Headline vs core.** From the CPI table: Feb 2026 headline 327.460, core 333.512; May 2026 headline 333.979,
   core 336.121; Aug 2026 headline 334.131, core 337.765. (a) Compute the three-month headline and core changes
   for Feb→May and May→Aug. (b) What do they say about food and energy combined? (c) Why can't the lab say whether
   it was food or energy? (d) Headline PCE y/y is 3.8% and core 3.3% (Oct 2026); headline CPI 3.7% and core 2.9%
   (Nov 2026). Which gap is larger, and name one reason it could differ by index.
5. **CPI vs PCE wedge.** For Sep 2026: CPI y/y 3.72%, PCE y/y 3.67%, core CPI 2.57%, core PCE 3.14%. (a) Compute
   the headline and core wedges (CPI − PCE). (b) Look up shelter's relative importance in CPI (BLS link) and its
   share of PCE (BEA Table 2.4.5). Using scope/weight/formula, list two hypotheses for core PCE running above core
   CPI. (c) What lab data would test them? (Run once `CPI_SHELTER` and `CPI_SERV_EX_ENERGY` are loaded: compare
   their 6m annualized rates; do not guess values.)
6. **Real wages.** AHE was $37.00 (Nov 2025) and $38.10 (Nov 2026); $36.85 (Oct 2025) and $38.02 (Oct 2026).
   (a) Compute nominal y/y for Nov and the exact real change deflated by CPI (3.733%). (b) Do the same for Oct
   using headline PCE (3.845%). (c) The report prints "≈ −0.8pp". Why does it differ slightly from (a)? (d) Give
   two reasons AHE growth may misstate the typical worker's raise.
7. **Inflation compensation.** On 2026-12-17 the 10y nominal par yield was 4.99% and the 10y TIPS real par yield
   2.86%; on 2025-12-17 they were 4.16% and 1.92%. (a) Compute compensation on both dates and the 12-month
   change. (b) Decompose the 12-month change in the nominal yield into real and compensation. (c) Compensation is
   below current core PCE (3.3%). Give three reasons this does not mean "markets expect inflation to fall to 2.1%".
8. **Breadth (run once loaded).** After `CPI_SHELTER`, `CPI_SERV_EX_ENERGY`, `CPI_CORE_GOODS` and `CPI_ENERGY`
   are loaded, run `macro report --no-save` and read the breadth line. For each aggregate, record 3m annualized vs
   y/y and the momentum label. Is November's headline decline (−0.08% m/m) energy-led? Is shelter decelerating
   while core services ex-shelter are not? No answer numbers are given: the series are not in the snapshot.

## 4. Research questions

- Why is core PCE running above core CPI in 2026, reversing the usual sign? Scope (health care, financial
  services), weights (shelter) or formula?
- How did BEA estimate October 2025 PCE prices without a regular October CPI, and how large were subsequent
  revisions to that month?
- How much of the spring 2026 headline surge was energy vs food, and did any of it pass through to core?
- Is 10y inflation compensation stable because expectations are anchored or because premia moved against
  rising expected inflation? (Needs a model-based decomposition or survey data.)
- Does real AHE growth turn positive if composition effects are removed (e.g. using the Employment Cost Index,
  not yet loaded)?

## 5. Knowledge check

1. True or false: if y/y inflation falls from 4% to 3%, prices are falling.
2. Name the four sources of the CPI–PCE gap and give one example of each.
3. Why is core inflation used as a policy gauge even though households pay for food and energy?
4. Core PCE rose 0.29% in one month. Why is its annualized rate slightly above 0.29 × 12 = 3.48%, and why read
   a one-month annualized rate with caution?
5. Why can y/y inflation fall in a month when the latest m/m change is high?
6. Write the decomposition of 10y inflation compensation and say which component pushes it down.
7. Why does CPI shelter lag market rents, and why is OER not a house-price measure?

## Answer key

1. (a) 337.196 / 325.063 − 1 = 3.733%. (b) No: the level is still 3.7% above a year earlier; one negative month
   lowers the level slightly but leaves inflation over every horizon from 3m upward positive (3m ann. 3.72%,
   6m ann. 1.94%, y/y 3.73%). (c) 1 / 1.03733 − 1 = −3.60%: a dollar buys about 3.6% less than a year earlier.
2. (a) 131.312 / 130.929 = 1.002925; 1.002925^12 − 1 = 3.57% (the table's m/m column shows 0.293%).
   (b) 131.312 / 130.148 = 1.008944; 1.008944^4 − 1 = 3.63%. (c) 131.312 / 129.395 = 1.014815; 1.014815^2 − 1
   = 2.98%. (d) 131.312 / 127.165 − 1 = 3.26%. (e) 4 × 0.894% = 3.58% vs 3.63% compound; compounding adds ~0.05pp.
   (f) 3.63 − 3.26 = +0.37pp, inside ±0.5pp: **steady**. Core CPI: 3.56 − 2.93 = +0.63pp: **accelerating**. Core
   CPI's y/y is lower (2.93% vs 3.26%), so a similar recent pace sits further above it; the indexes also differ
   in weights and scope, and the months differ (Nov vs Oct).
3. (a) Nov 2025 m/m; Jan 2026 3m annualized (needs Oct 2025); Apr 2026 6m annualized; Oct 2026 y/y (plus the
   2025-10 row is absent entirely). The same pattern appears in `CPI_CORE`. (b) 325.063 / 324.245 − 1 = 0.252%;
   1.00252^6 − 1 = 1.52% annualized. (c) Splitting it is interpolation; the lab never fabricates a month, and the
   true split is unknown (seasonal patterns differ by month). (d) Sep 2026 (CPI 3.72%, PCE 3.67%): Oct 2026 CPI
   y/y is blank, and Nov 2026 PCE is not yet published.
4. (a) Feb→May: headline 333.979 / 327.460 − 1 = 1.99%, core 336.121 / 333.512 − 1 = 0.78%. May→Aug: headline
   334.131 / 333.979 − 1 = 0.05%, core 337.765 / 336.121 − 1 = 0.49%. (b) Food and energy combined added a lot in
   spring and then subtracted (headline far below core in summer), consistent with a price spike that partly
   reversed. (c) `CPI_ENERGY` is not loaded and no food index is in the registry; headline − core mixes both.
   (d) CPI: 3.73 − 2.93 = 0.80pp; PCE: 3.85 − 3.26 = 0.58pp (Oct). CPI's gap is larger here; energy and food weigh
   differently in the two indexes, and the months differ (Nov vs Oct).
5. (a) Headline 3.72 − 3.67 = +0.05pp; core 2.57 − 3.14 = −0.57pp. (b) Hypotheses: (i) weight effect: shelter
   weighs more in CPI, so if shelter inflation is slowing it pulls core CPI down more than core PCE; (ii) scope:
   items only in PCE (employer- and government-paid health care, imputed financial services, often priced with
   PPI or asset prices) may be rising faster; (iii) formula: chain weighting vs fixed basket. (c) CPI shelter and
   services ex-energy (once loaded), PPI health-care and portfolio-management indexes (not in the registry), BEA
   PCE component prices (not loaded).
6. (a) 38.10 / 37.00 − 1 = 2.973%; 1.02973 / 1.03733 − 1 = −0.732%. (b) 38.02 / 36.85 − 1 = 3.175%;
   1.03175 / 1.03845 − 1 = −0.645%. (c) The report uses the approximation 2.973 − 3.733 = −0.76pp ≈ −0.8; the
   exact ratio gives −0.73%. (d) Composition (job losses concentrated in low-wage industries raise the average);
   AHE covers private payrolls only and excludes benefits; it is an average, not a median.
7. (a) 2026-12-17: 4.99 − 2.86 = 2.13%; 2025-12-17: 4.16 − 1.92 = 2.24%; change −11bp. (b) Nominal +83bp
   (4.99 − 4.16) = real +94bp (2.86 − 1.92) + compensation −11bp; the rise was entirely in real yields. (c) It
   covers average inflation over 10 years, not the next year; it is CPI-U, not PCE; it nets an inflation risk
   premium and a TIPS liquidity premium, either of which can move independently (and par yields are not exactly
   zero-coupon rates at the same duration).
8. No key: run once the components are loaded.

Knowledge check: (1) False; prices are rising more slowly (disinflation). (2) Scope (PCE includes employer-paid
health insurance), weights (shelter larger in CPI), formula (Fisher chain vs fixed-basket Laspeyres), other
(seasonal adjustment, price-source differences). (3) Food and energy are volatile and supply-driven, so core
filters noise and better predicts future headline; it is a gauge, not a cost-of-living measure. (4) Monthly
changes compound: 1.0029^12 − 1 = 3.54%; one month is noisy, and annualizing multiplies that noise by ~12.
(5) Base effects: y/y also drops when a high month from a year ago leaves the window. (6) Compensation = expected
inflation + inflation risk premium − TIPS liquidity premium; the liquidity premium pushes it down. (7) Survey rents
reset only at lease renewal and are sampled periodically, so they reflect older leases; OER is an imputed rental
value of owner-occupied housing (consumption of housing services), excluding home prices as investments.
