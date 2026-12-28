# Module 3: Interest rates and monetary policy

Goal: read the policy rate, money-market rates, the Treasury curve and financing conditions together, and know
what each can and cannot tell you about the stance of policy. Every exercise uses data stored in this lab (latest
vintage as of 2026-12-18). Commands assume the repo root. Answer keys are at the end; work the numbers first.
Numbers not taken from the lab are labelled **hypothetical**.

## 1. Reading

### 1.1 The target range and the effective rate
The FOMC sets a **target range** for the federal funds rate (25bp wide since December 2008; before that a single
target). The federal funds rate is the rate on overnight unsecured loans of reserve balances between depository
institutions and certain other institutions (in practice mostly Federal Home Loan Banks lending to banks). The
**effective federal funds rate (EFFR)** is the volume-weighted median of those trades, calculated and published by
the NY Fed each morning for the previous business day. The target range is a policy decision; the EFFR is a market
outcome that the Fed steers into the range.

### 1.2 SOFR
The **Secured Overnight Financing Rate** is a broad measure of the cost of borrowing cash overnight against
Treasury collateral in the repo market (volume-weighted median, published by the NY Fed; history from April 2018).
Repo volumes are far larger than fed funds volumes. SOFR spikes around quarter-ends, month-ends and Treasury
settlement dates; persistent SOFR above EFFR can signal tighter funding (the lab flags SOFR − EFFR > 3bp, a
judgment threshold). SOFR is the main reference rate for dollar derivatives and floating-rate loans.

### 1.3 The floor system (ample reserves), conceptually
With abundant reserves, the Fed does not fine-tune the quantity of reserves daily. It controls rates with
**administered rates**:
- **Interest on reserve balances (IORB)**, set by the Board. A bank will not lend reserves for much less than it
  earns by holding them at the Fed, so IORB anchors bank funding rates. Non-banks (e.g. FHLBs) cannot earn IORB,
  so they lend below it; that is why EFFR typically prints a little below IORB.
- **Overnight reverse repo (ON RRP) facility**, operated by the NY Fed at a rate set by the FOMC (typically the
  bottom of the range). Money market funds and other eligible counterparties can lend cash to the Fed there, so
  they have little reason to lend for less elsewhere. It acts as a floor under money-market rates.
- **Standing repo facility** (lending against Treasuries and agency securities) limits upward spikes.

When the FOMC moves the range, it moves these rates by the same amount, and market rates follow almost one for one
(exercise 1). Balance sheet runoff, TGA rebuilds and ON RRP usage change the **quantity** of reserves. When ON RRP
balances are near zero, further drains come out of reserves, and repo pressure is more likely.

### 1.4 Transmission channels
Policy reaches spending and inflation with long and variable lags through overlapping channels:
1. **Interest rates/expectations:** the expected path of short rates feeds bill and note yields, which feed loan,
   mortgage and bond rates. Communication about the path can matter more than the current move.
2. **Credit/bank lending:** funding costs, collateral values and banks' willingness to lend (SLOOS standards).
3. **Asset prices and wealth:** discount rates change equity, real estate and bond values, and with them
   household wealth and firms' cost of capital.
4. **Exchange rate:** higher relative rates tend to strengthen the dollar, lowering import prices and exports.
5. **Inflation expectations:** credibility shapes wage and price setting.
Each link can weaken: fixed-rate mortgages lock in old rates; term premiums can move long yields against policy.

### 1.5 Nominal vs real rates
A real rate is a nominal rate minus inflation. Two very different proxies:
- **Backward-looking real policy rate** = target midpoint − realized inflation (core or headline PCE y/y). Easy to
  compute; uses past inflation, not expected inflation over the life of a loan.
- **Forward-looking market real rate** = the TIPS real par yield (10y here). It reflects expected real rates over
  ten years plus premia (TIPS liquidity, term premium). It is not the policy stance.

**Neither alone shows whether policy is restrictive.** Restrictiveness means the real rate is above the
**neutral rate** (r*, the real rate consistent with full employment and stable inflation), and r* is unobservable.
Model estimates (e.g. NY Fed Laubach–Williams and Holston–Laubach–Williams) are wide-ranging and revised. The
lab reports both proxies and never labels policy restrictive on this basis.

### 1.6 The Treasury yield curve
Treasury publishes **par yields**: the coupon at which a bond of each maturity would price at par, interpolated from
indicative bid-side quotes (~3:30pm ET), bond-equivalent (semiannual). Par yields are not zero-coupon (spot)
rates, though the difference is small at low maturities. Spreads the lab tracks:
- **10y − 2y:** the 2y is sensitive to the expected policy path over two years; the 10y adds longer expectations
  and the term premium.
- **10y − 3m:** the 3m bill closely tracks the current policy rate. Inversions of either spread have historically
  preceded recessions, with variable leads and occasional false signals; it is a regularity, not a law.
Vocabulary: **bear flattening** = yields rise, short end more (typical of a tightening cycle); **bull steepening**
= yields fall, short end more. The 2y minus the policy midpoint mixes expected policy and a term premium; without
futures/OIS it is not a market-implied policy path.

### 1.7 TIPS and inflation compensation
TIPS principal is indexed to non-seasonally adjusted CPI-U (with a lag); coupons pay a fixed real rate on the
adjusted principal; principal is protected against deflation at maturity. Hence: `nominal yield ≈ TIPS real yield
+ inflation compensation`, where compensation = expected inflation + inflation risk premium − TIPS liquidity premium
(see Module 2, §1.8). A rise in nominal yields can therefore be "real" or "inflation"; the split changes its
meaning.

### 1.8 Discount rates, present value and duration
The value of a future cash flow is `PV = CF / (1 + r)^t`. Higher discount rates reduce the value of distant cash
flows most. **Duration** measures sensitivity: for small yield changes, `% price change ≈ −modified duration × Δy`.
A 10y par bond has modified duration around 8 years (exercise 6), so +100bp is roughly −8% in price. **Convexity**
makes losses slightly smaller and gains slightly larger than the linear estimate. Equities and real estate are
long-duration claims too, which is one route from rates to asset prices (a hypothesis to test, not a rule).

### 1.9 Term premium
The term premium is the extra yield investors demand to hold a long bond instead of rolling short bills over the
same horizon. `long yield = average expected short rate over the horizon + term premium`. **It is not observed
directly.** Model estimates exist (NY Fed ACM model; Fed Board Kim–Wright three-factor model); they differ in level
and sometimes in direction, and depend on survey and model choices. The lab has no term-premium series, so it
cannot split a yield move into expectations vs premium.

### 1.10 Financing conditions
- **Mortgage rates:** the 30-year fixed rate (Freddie Mac PMMS, weekly) is priced off agency MBS, whose expected
  life is shortened by prepayment, so it is usually compared with the 10y Treasury. The spread mixes the MBS–
  Treasury spread (prepayment and rate-volatility risk) and the primary–secondary spread (origination costs,
  guarantee fees, lender capacity).
- **Bank lending standards (SLOOS):** the Fed Board's quarterly Senior Loan Officer Opinion Survey asks banks
  whether standards **changed** over the past three months. The net percentage = % tightening − % easing. A positive
  value means standards are still getting tighter (cumulatively), even if the number falls; it is a direction
  gauge, not a level of credit availability.

## 2. Primary documentation

- Federal Reserve Board, *The Fed Explained* (Purposes & Functions): https://www.federalreserve.gov/aboutthefed/pf.htm
- Federal Reserve Board, Policy tools: https://www.federalreserve.gov/monetarypolicy/policytools.htm
- Federal Reserve Board, Interest on reserve balances: https://www.federalreserve.gov/monetarypolicy/reserve-balances.htm
- Federal Reserve Board, Overnight reverse repurchase agreement facility:
  https://www.federalreserve.gov/monetarypolicy/overnight-reverse-repurchase-agreements.htm
- Federal Reserve Board, Open market operations (target range history; the lab's source):
  https://www.federalreserve.gov/monetarypolicy/openmarket.htm
- Federal Reserve Board, FOMC meeting calendars, statements and implementation notes:
  https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
- Federal Reserve Board, How does the Federal Reserve affect inflation and employment?
  https://www.federalreserve.gov/faqs/money_12856.htm
- Federal Reserve Board, Monetary Policy Report: https://www.federalreserve.gov/monetarypolicy/publications/mpr_default.htm
- NY Fed, Monetary policy implementation:
  https://www.newyorkfed.org/markets/domestic-market-operations/monetary-policy-implementation
- NY Fed, EFFR: https://www.newyorkfed.org/markets/reference-rates/effr · SOFR: https://www.newyorkfed.org/markets/reference-rates/sofr
- NY Fed, Measuring the natural rate of interest: https://www.newyorkfed.org/research/policy/rstar
- NY Fed, Treasury term premia (ACM): https://www.newyorkfed.org/research/data_indicators/term-premia-tabs
- Federal Reserve Board, Three-factor nominal term structure model (Kim–Wright):
  https://www.federalreserve.gov/data/three-factor-nominal-term-structure-model.htm
- Treasury, yield curve methodology:
  https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology
- Treasury, daily par yield curve rates:
  https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve
- Treasury (TreasuryDirect), TIPS: https://www.treasurydirect.gov/marketable-securities/tips/
- Federal Reserve Board, Senior Loan Officer Opinion Survey: https://www.federalreserve.gov/data/sloos.htm

## 3. Exercises (real data)

Run `uv run macro series FFR_UPPER --n 10` (and `FFR_LOWER`), `EFFR --n 400`, `SOFR`, `UST3M`, `UST2Y`, `UST10Y`,
`TIPS10Y` (`--n 270` reaches a year back), `MORTGAGE30 --n 60`, `SLOOS_CI` and `uv run macro report --no-save`.

1. **Range and EFFR.** Target-range changes: cut to 3.50–3.75% effective 2025-12-11; raised to 3.75–4.00% on
   2026-09-17 and to 4.00–4.25% on 2026-12-10. EFFR was 3.89% (2025-12-10), 3.64% (2025-12-11), 3.63%
   (2026-09-16), 3.88% (2026-09-17), 3.89% (2026-12-09), 4.14% (2026-12-10). (a) For each date, compute EFFR minus
   the bottom of the prevailing range. (b) What does the stability of that gap tell you about how the Fed
   implements policy? (c) Why does EFFR move on the effective date and not gradually?
2. **SOFR vs EFFR.** SOFR: 4.15 (12-10), 4.13 (12-11), 4.14 (12-14), 4.20 (12-15), 4.18 (12-16), 4.17 (12-17).
   EFFR: 4.14 every day 12-10 to 12-16. (a) Compute SOFR − EFFR on matched dates. (b) The report prints +3bp using
   SOFR (12-17) and EFFR (12-16). What is the problem with that pairing, and does it change the conclusion?
   (c) ON RRP (others) was $10bn and reserves $2,919bn on 2026-12-16. Why does a near-empty ON RRP matter for
   how future liquidity drains would show up?
3. **Real policy rate proxies.** (a) Today: midpoint of 4.00–4.25% minus headline PCE y/y (3.845%, Oct 2026) and
   minus core PCE y/y (3.261%). (b) A year earlier: midpoint of 3.50–3.75% minus headline (2.657%) and core
   (2.705%) PCE y/y for Oct 2025. (c) The target rose 50bp; how much did each proxy change, and why? (d) The 10y
   TIPS yield rose from 1.92% to 2.86%. Why can't you conclude from (a)–(d) that policy is restrictive? (e) Why is
   (b) a latest-vintage calculation, and what would a point-in-time version need?
4. **The curve.** On 2026-12-17: 3m 4.40%, 2y 4.81%, 10y 4.99%. On 2025-12-17: 3m 3.64%, 2y 3.49%, 10y 4.16%.
   (a) Compute 10y − 2y and 10y − 3m on both dates and the changes. (b) Name the 12-month move (bear/bull,
   flattening/steepening) for 10y − 2y. (c) Why did the two spreads move in opposite directions? (d) Compute 2y −
   policy midpoint on both dates. What two things does it mix?
5. **Nominal = real + compensation; where is the term premium?** Using exercise 4 and TIPS 10y 2.86% / 1.92%:
   (a) decompose the 12-month change in the 10y. (b) Can you tell how much of the +83bp is term premium? What data
   would you need? (c) Run once loaded: if an ACM or Kim–Wright series is ever added (terms verified first),
   decompose the same move into expected short rates and term premium. No answer numbers: not in the snapshot.
6. **Present value and duration (hypothetical bond, real yields).** Treat the 10y par yields 4.16% and 4.99% as
   discount rates. (a) PV of $100 received in 10 years at each (annual compounding, a simplification). (b) A 10y
   bond with a 4.16% semiannual coupon was bought at par on 2025-12-17; its modified duration is 8.11. Estimate the
   price change if its yield rises to 4.99% (ignore the passage of time). (c) The exact repricing is 93.53. Explain
   the difference. (d) A 10y par bond at 4.99% has modified duration 7.80. Why is it lower?
7. **Mortgage spread.** 30y mortgage 7.15% (2026-12-17) vs 10y 4.99%; 6.21% (2025-12-18) vs 10y 4.12% (same day).
   (a) Compute both spreads and the 12-month changes in the mortgage rate and the 10y. (b) How much of the higher
   mortgage rate is Treasury yields vs spread? (c) The report's "+93bp y/y" differs from your (a). Why? (d) List two
   components of the spread and one reason each could widen.
8. **SLOOS.** Net % tightening C&I standards (large and middle-market firms): 2025-Q2 18.5, 2025-Q3 9.5, 2025-Q4
   6.5, 2026-Q1 5.3, 2026-Q2 8.1, 2026-Q3 0.0, 2026-Q4 1.7. (a) Over 2025-Q2 to 2026-Q4, did standards ever ease in
   net terms? (b) A colleague says "lending standards fell from 18.5 to 1.7, so credit got easier." Correct the
   statement. (c) What does the lab lack to say whether credit **demand** or credit **spreads** moved?

## 4. Research questions

- Why did the 2y rise far more than the policy rate over 2026 (+132bp vs +50bp)? Expected further hikes, term
  premium, or both? (Needs futures/OIS or a term-premium model.)
- Is the rise in 10y real yields (+94bp) about higher expected real policy rates, a higher r*, or a term premium?
- At what level of reserves did SOFR − EFFR begin to rise persistently in past episodes, and where are we now?
- How much of the mortgage–Treasury spread is MBS spread vs primary–secondary spread, and does it widen with
  rate volatility?
- How did the backward-looking real policy rate evolve through the 2025 cuts and the 2026 hikes, and did
  financing conditions follow it?

## 5. Knowledge check

1. What is the difference between the federal funds target range and the EFFR, and who publishes each?
2. In a floor system, why does EFFR trade below IORB, and what does the ON RRP facility do?
3. Name four transmission channels of monetary policy.
4. Give two reasons a positive real policy rate proxy does not prove policy is restrictive.
5. Why does 10y − 3m sometimes move in the opposite direction to 10y − 2y?
6. A bond has modified duration 8. Yields fall 50bp. Estimate the price change and say whether convexity makes
   the true change larger or smaller.
7. Why is the term premium described as "not observed directly", and what does that imply for reading a rise in
   the 10y yield?

## Answer key

1. (a) 3.89 − 3.75 = +14bp; 3.64 − 3.50 = +14bp; 3.63 − 3.50 = +13bp; 3.88 − 3.75 = +13bp; 3.89 − 3.75 = +14bp;
   4.14 − 4.00 = +14bp. (b) EFFR sits at a fixed position inside the range regardless of the level: it is pinned
   by administered rates (IORB, ON RRP) that move with the range, not by daily changes in reserve supply.
   (c) The administered rates change on the effective date, so arbitrage moves overnight rates the same day.
2. (a) 12-10: +1bp; 12-11: −1bp; 12-14: 0bp; 12-15: +6bp; 12-16: +4bp. (b) It compares different days; the right
   comparison is matched dates. Here the latest matched pair (12-16, +4bp) is also above the 3bp threshold, so the
   flag stands, but single days spike around settlement and tax dates (12-15: +6bp), which argues for an average.
   (c) With ON RRP near empty there is no buffer: a TGA rebuild or balance sheet runoff now drains reserves almost
   one for one, which is when repo rates tend to rise relative to administered rates.
3. (a) Midpoint 4.125%: 4.125 − 3.845 = +0.28pp (headline); 4.125 − 3.261 = +0.86pp (core). (b) Midpoint 3.625%:
   3.625 − 2.657 = +0.97pp; 3.625 − 2.705 = +0.92pp. (c) Headline proxy −0.69pp, core proxy −0.06pp: inflation
   rose by more (headline +1.19pp) or about as much (core +0.56pp) as the target (+0.50pp). (d) The neutral rate is
   unobservable; the proxy uses past inflation, not expected; the 10y TIPS yield reflects ten-year expectations and
   premia, not the current stance; restrictiveness depends on the gap to r*, not the sign. (e) The Oct 2025 PCE
   values are today's revised estimates; a point-in-time version needs the vintage published by Dec 2025 (e.g.
   from the BEA archive).
4. (a) Now: 4.99 − 4.81 = +18bp; 4.99 − 4.40 = +59bp. Year ago: 4.16 − 3.49 = +67bp; 4.16 − 3.64 = +52bp.
   Changes: 10y − 2y −49bp; 10y − 3m +7bp. (b) Bear flattening (2y +132bp, 10y +83bp). (c) The 3m rose +76bp
   (≈ the +50bp in policy plus bills moving above the midpoint), less than the 10y; the 2y rose more than both,
   pricing a higher path over two years. (d) Now: 4.81 − 4.125 = +68.5bp (the report rounds to +68). Year ago:
   3.49 − 3.625 = −13.5bp. It mixes the expected policy path and a term premium.
5. (a) +83bp nominal = +94bp real (2.86 − 1.92) + (−11bp) compensation (2.13 − 2.24). (b) No: both the real and
   compensation pieces contain term premia, and expected short rates are unobserved. Need a term-premium model
   estimate (ACM, Kim–Wright) or a policy path from futures/OIS plus surveys. (c) No key.
6. (a) 100 / 1.0416^10 = 66.53; 100 / 1.0499^10 = 61.45; −7.6%. (b) −8.11 × 0.83 = −6.73%, i.e. ≈ 93.27.
   (c) Exact 93.53 is −6.47%: convexity makes the loss smaller than the linear estimate. (d) Higher yields reduce
   the present value of distant cash flows more, so the weighted-average timing (duration) shortens.
7. (a) Now: 7.15 − 4.99 = 216bp; year ago: 6.21 − 4.12 = 209bp. Mortgage +94bp (7.15 − 6.21), 10y +87bp
   (4.99 − 4.12). (b) Roughly 87 of 94bp from Treasuries, +7bp from the spread. (c) The report compares with the
   last PMMS value on or before 2025-12-17 (6.22% on 2025-12-11): 7.15 − 6.22 = +93bp. Date conventions matter by
   a basis point or more. (d) MBS–Treasury spread (widens with rate volatility and prepayment uncertainty);
   primary–secondary spread (widens when lenders are capacity-constrained or guarantee fees rise).
8. (a) No: every reading is ≥ 0; 2026-Q3 (0.0) means as many banks tightened as eased. (b) The series measures the
   **change** in standards; positive readings mean standards kept tightening, more slowly. Since no quarter in the
   window shows net easing, standards in 2026-Q4 are, in net terms, at least as tight as at any earlier point in
   it; the survey cannot say by how much. (c) SLOOS demand questions are not loaded;
   corporate credit spreads have no verified free source yet (see the report's limitations).

Knowledge check: (1) The range is the FOMC's policy decision (published by the Board); the EFFR is the
volume-weighted median of overnight fed funds trades, published daily by the NY Fed. (2) Lenders such as FHLBs
cannot earn IORB, so they lend to banks below it and banks capture the difference; the ON RRP lets money funds and
others lend to the Fed at a set rate, putting a floor under money-market rates. (3) Interest rates/expectations,
bank lending/credit, asset prices and wealth, exchange rate (and inflation expectations). (4) r* is unobservable;
the proxy uses past rather than expected inflation; real rates over the relevant horizon differ from overnight.
(5) The 3m tracks the current policy rate while the 2y prices the expected path; if the path is expected to rise
(or fall) more than the current rate, they diverge. (6) ≈ −8 × (−0.50) = +4%; convexity makes the gain slightly
larger. (7) It is a model estimate of the gap between a long yield and expected future short rates, which are
unobserved; models disagree, so a rise in the 10y cannot be attributed to expectations vs premium without one.
