# Module 4: Banking, credit and financial intermediation

Goal: read bank, central-bank and household credit data as balance sheets and flows, know how money and credit
are created, and know what the lab's credit indicators can and cannot say about credit conditions and stress.
Every exercise uses data stored in this lab (snapshot as of 2026-12-18). Commands assume the repo root. Answer
keys are at the end; work the numbers first. Numbers not taken from the lab are labelled **hypothetical**.

## 1. Reading

### 1.1 A commercial bank's balance sheet
| Assets (uses of funds) | Liabilities and equity (sources of funds) |
|---|---|
| Reserves (deposits at the Fed) and vault cash | Deposits (checkable, savings, time) |
| Securities (Treasuries, agency MBS) | Borrowings (FHLB advances, repo, fed funds, Fed facilities) |
| Loans (C&I, real estate, consumer), net of loss allowances | Other liabilities |
| Other assets | **Equity capital** (assets − liabilities) |

Assets = liabilities + equity, always. A bank's business is **maturity and liquidity transformation**: it funds
long, illiquid, risky loans with short, liquid, mostly insured deposits, and earns the spread. That creates three
risks: **credit risk** (borrowers do not repay; losses hit equity first), **interest-rate risk** (assets reprice
more slowly than deposits; fixed-rate securities lose value when rates rise) and **liquidity/run risk** (depositors
can leave faster than assets can be sold at par). Capital (equity) absorbs losses; liquidity (reserves and
high-quality securities) meets outflows. They are different things: a bank can be liquid and insolvent, or solvent
and illiquid. The Fed Board's H.8 release shows the aggregate balance sheet of U.S. commercial banks weekly (not
loaded in the lab).

### 1.2 Money creation: loans create deposits
Most money held by the public is bank deposits. When a bank makes a loan, it credits the borrower's deposit
account: both sides of its balance sheet grow at once and **new money exists** (exercise 1). The bank does not
first collect deposits and then lend them out. When the borrower spends, the deposit (and an equal amount of
reserves for settlement) usually moves to another bank; for the system as a whole the deposit stays. Repaying a
loan destroys money. The textbook "money multiplier" (reserves × 1/required ratio = maximum deposits) does not
describe the U.S. today: reserve requirements have been **zero since March 2020**, and reserves are abundant.

What limits lending is therefore not reserves but **capital** (regulatory ratios), **profitability** (the loan rate
versus funding cost, which the policy rate drives), **risk appetite and standards** (SLOOS), **borrower demand** and
**regulation/supervision**. Banks also create deposits when they buy securities from non-banks.

### 1.3 Reserves in an ample-reserves regime
Only the Fed changes the **total** of reserves. It creates them when it buys assets or lends, and they move with
other Fed liabilities: a rise in the Treasury General Account (TGA), currency or ON RRP balances **drains**
reserves one for one, all else equal. Since January 2019 the FOMC has stated it will implement policy in a regime
of **ample reserves**: it steers rates with administered rates (IORB, ON RRP rate; Module 3 §1.3), not by fine-tuning
the quantity of reserves. So the **quantity** of reserves is not the stance of policy: the Fed raised its range by
50bp over 2026 while reserves were about flat (exercise 3). Quantities still matter at the margin: when ON RRP is
near zero, further drains come from reserves, and money-market rates can drift up relative to administered rates.

### 1.4 Bank lending and credit standards (SLOOS)
Bank credit is one channel of policy transmission (Module 3 §1.4). The Fed Board's quarterly **Senior Loan
Officer Opinion Survey** asks banks whether their standards (the criteria for approving a loan) and terms
(spreads, collateral, covenants) **changed** over the past three months, and whether demand changed. The headline
is a net percentage: share tightening − share easing. It is a **direction** gauge: a positive number means standards
are still getting tighter, even if the number falls. Consecutive positive readings accumulate, but the survey
measures how many banks tightened, not how much, so there is no level of "credit availability" in it. The lab
stores only the C&I standards question for large and middle-market firms (`SLOOS_CI`); demand and consumer
questions are not loaded.

### 1.5 Credit spreads (concept)
A credit spread is the extra yield on a risky bond over a default-free bond of similar maturity (usually
Treasuries). It compensates for:
`spread ≈ expected default loss (probability of default × loss given default) + credit risk premium + liquidity
premium` (± taxes, embedded options). Spreads are usually much larger than historical expected losses: most of the
spread is premium, and premia rise sharply in stress. Research measures (e.g. Gilchrist and Zakrajšek, 2012, the
"excess bond premium") strip out expected default to isolate the premium. **This lab cannot ingest corporate spread
indices**: the common ones (ICE BofA, Moody's) are licensed third-party data, even when an aggregator displays them
(`docs/data-sources.md`). The mortgage–Treasury spread the lab can compute (Module 3 §1.10) is mostly a prepayment
and intermediation spread on guaranteed MBS, not a corporate credit spread.

### 1.6 Delinquencies, defaults and charge-offs
- **Delinquent:** a payment is past due. The Fed Board's delinquency rate covers loans 30+ days past due and
  still accruing plus nonaccrual loans, as a share of loans outstanding, at commercial banks.
- **Default:** a contractual event (missed payments beyond a threshold, bankruptcy); definitions vary by product.
- **Charge-off:** the bank writes the loan off as uncollectible (net charge-offs = gross charge-offs − recoveries),
  usually expressed as an annualized share of average loans. Charge-offs lag delinquencies by months; an
  allowance for credit losses is usually built before them.
Ratios have **denominators**: fast loan growth lowers a delinquency rate mechanically even if problem loans do not
fall (exercise 6). Bank data miss nonbank lenders (finance companies, fintech, buy-now-pay-later), and the lab's
series is consumer loans at commercial banks only. Charge-off rates are published in the same Board release but are
**not loaded** in the lab.

### 1.7 Household debt: balances vs flows, nominal vs real
A **balance** (stock) is the amount outstanding at a date; a **flow** is the change over a period. The change in a
balance is a **net** flow: new borrowing − repayments − charge-offs (+ reclassifications and breaks in the
series). A falling aggregate balance therefore does not mean no household borrowed (the lab's 2026-12-18 journal
corrected an earlier note on exactly this). Nominal balances grow with prices and incomes; compare **real** growth
(deflated, e.g. by the PCE price index) or ratios to income. The burden of debt depends on the **debt service
ratio** (payments / disposable income, Fed Board), which depends on interest rates and maturities, not only on
balances. The lab has **consumer credit (G.19)** only: it excludes mortgages and home-equity loans (the largest
part of household debt; look up the current share in the NY Fed's Household Debt and Credit Report) and includes
student loans. Z.1 household balance sheets, the debt service ratio and the NY Fed report are not loaded.

### 1.8 Financial stress
Stress is a state in which the financial system amplifies shocks instead of absorbing them: funding dries up,
spreads and volatility jump, asset sales become forced, lenders tighten together. The Fed Board's Financial
Stability Report organizes vulnerabilities into four groups: **asset valuations**, **borrowing by businesses and
households**, **leverage in the financial sector** and **funding risks**. Composite stress indexes exist, but most
need licensed market data or come with terms the lab has not verified. The lab can watch a few pieces only:
money-market funding (SOFR − EFFR, ON RRP, reserves), the curve, bank standards and consumer delinquencies
(exercise 8). Absence of a stress signal in those series is weak evidence of calm: the missing ones (credit
spreads, equity volatility, bank funding costs, nonbank leverage) are where stress usually shows first.

## 2. Primary documentation

- Federal Reserve Board, *The Fed Explained* (Purposes & Functions): https://www.federalreserve.gov/aboutthefed/pf.htm
- Federal Reserve Board, H.8 Assets and Liabilities of Commercial Banks in the United States:
  https://www.federalreserve.gov/releases/h8/
- Federal Reserve Board, H.4.1 Factors Affecting Reserve Balances (the lab's source for reserves, TGA, ON RRP,
  total assets): https://www.federalreserve.gov/releases/h41/
- Federal Reserve Board, Reserve requirements: https://www.federalreserve.gov/monetarypolicy/reservereq.htm
- Federal Reserve Board, Interest on reserve balances: https://www.federalreserve.gov/monetarypolicy/reserve-balances.htm
- Federal Reserve Board, *Statement Regarding Monetary Policy Implementation and Balance Sheet Normalization*
  (January 2019, ample reserves): https://www.federalreserve.gov/newsevents/pressreleases/monetary20190130c.htm
- NY Fed, Monetary policy implementation:
  https://www.newyorkfed.org/markets/domestic-market-operations/monetary-policy-implementation
- Federal Reserve Board, Senior Loan Officer Opinion Survey: https://www.federalreserve.gov/data/sloos.htm
- Federal Reserve Board, G.19 Consumer Credit: https://www.federalreserve.gov/releases/g19/current/default.htm
- Federal Reserve Board, Charge-off and delinquency rates on loans and leases at commercial banks:
  https://www.federalreserve.gov/releases/chargeoff/
- Federal Reserve Board, Household debt service and financial obligations ratios:
  https://www.federalreserve.gov/releases/housedebt/
- Federal Reserve Board, Z.1 Financial Accounts of the United States: https://www.federalreserve.gov/releases/z1/
- NY Fed, Household Debt and Credit Report: https://www.newyorkfed.org/microeconomics/hhdc
- Federal Reserve Board, Financial Stability Report:
  https://www.federalreserve.gov/publications/financial-stability-report.htm
- Federal Reserve Board, Stress tests and capital planning:
  https://www.federalreserve.gov/supervisionreg/stress-tests-capital-planning.htm
- BIS, Credit to the non-financial sector (total credit statistics): https://www.bis.org/statistics/totcredit.htm

## 3. Exercises (real data)

Run `uv run macro series FED_ASSETS --n 14` (and `RESERVES`, `TGA`, `ON_RRP`), `EFFR`, `SLOOS_CI --n 150`,
`CONSUMER_CREDIT --n 30`, `PCE_PRICE`, `DELINQ_CONSUMER --n 160`, `SOFR` and `uv run macro report --no-save`.

1. **T-accounts (hypothetical).** Bank A: reserves 10, securities 20, loans 70; deposits 90, equity 10.
   (a) Bank A lends 5 to a firm by crediting the firm's deposit account. Write the new balance sheet. (b) The firm
   pays a supplier who banks at Bank B. Write both banks' changes. (c) What happened to deposits and to reserves
   in the banking system as a whole? (d) Compute equity/assets before and after (a). Which constraint binds
   first in this regime: reserves or capital?
2. **The Fed's balance sheet.** On 2026-12-16: total assets $6,749,679m, reserves $2,919,473m, TGA $924,399m,
   ON RRP (others) $9,871m. On 2026-12-09: assets $6,743,107m, reserves $3,042,910m, TGA $823,025m, ON RRP $281m.
   (a) What share of the Fed's assets is funded by reserves? (b) What is left for other liabilities and capital,
   and what is the largest item in it (not loaded)? (c) Decompose the one-week change in reserves into the change
   in assets, TGA, ON RRP and a residual. (d) What could explain the TGA move, and why should you not read one
   Wednesday's reserve level as a trend?
3. **Ample reserves and the policy rate.** Over the 52 weeks to 2026-12-16, reserves changed by −$14,179m
   (−0.48%), total assets by +$192,818m, TGA by +$62,982m and ON RRP by −$490m. EFFR rose from 3.64% (2025-12-16)
   to 4.14% (2026-12-16). (a) Where did the asset growth go, if not into reserves? (b) How did the Fed raise rates
   by 50bp without draining reserves? (c) A colleague says "banks can't lend more because reserves fell." Correct it.
4. **SLOOS through cycles.** `SLOOS_CI` has 147 quarters (1990-Q2 to 2026-Q4), mean +6.6. Peaks: 83.6 (2008-Q4),
   71.2 (2020-Q3), 50.8 (2023-Q3). It was −14.5 in 2022-Q1 and −1.5 in 2022-Q2, then 24.2, 39.1, 44.8, 46.0, 50.8,
   33.9 (2022-Q3 to 2023-Q4), 14.5, 15.6, 7.9, 0.0 (2024), 6.2, 18.5, 9.5, 6.5 (2025), 5.3, 8.1, 0.0, 1.7 (2026).
   68 of 147 quarters are negative. (a) How many consecutive quarters to 2026-Q4 show no net easing? (b) Sum the
   readings from 2022-Q3 to 2026-Q4. What does this crude cumulative index show, and why does it have no units?
   (c) Is a reading of 1.7 "neutral"? Use the mean and the share of negative quarters. (d) What would you need to
   say whether lending fell?
5. **Consumer credit: balances, flows, real terms and a break.** Consumer credit was $5,079,866.39m (Oct 2025),
   $5,218,244.56m (Sep 2026), $5,224,398.15m (Oct 2026). Headline PCE prices rose 3.845% y/y in Oct 2026.
   (a) Compute the 12-month net flow and the nominal growth rate. (b) Compute real growth. (c) Compute the October
   monthly flow and its annualized rate; compare with the table's 3m annualized 3.08%. (d) The y/y rate jumps from
   0.346% (Nov 2025) to 3.064% (Dec 2025) though Dec 2025 m/m was only 0.307%. Use Nov 2024 $5,065,689.77m and
   Dec 2024 $4,947,229.57m to explain. What must you check before calling Dec 2024 "deleveraging"? (e) Why does
   negative real growth not show that households stopped borrowing?
6. **Delinquencies.** The consumer delinquency rate at commercial banks was 2.62% in 2026-Q3 (−0.10pp y/y). Its
   history (159 quarters from 1987-Q1) ranges from 1.52% (2021-Q3) to 4.85% (2009-Q2); 27% of quarters are lower
   than 2.62%. It was 3.71% in 2008-Q3 and 4.27% in 2008-Q4. (a) Place today's reading in its history. (b)
   **Hypothetical:** 26.2 of 1,000 loans are delinquent. Loans grow 5% with no new delinquencies. New rate? (c) Why
   might delinquencies be falling while SLOOS shows banks still tightening? Give two non-exclusive reasons. (d) Name
   three kinds of household credit this series misses.
7. **Credit spreads without spread data.** (a) **Hypothetical:** a 5-year corporate bond yields 150bp over
   Treasuries; annual default probability 1.0%, loss given default 60%. Compute expected loss and the residual
   premium. (b) In stress, PD rises to 2.0% and the spread to 400bp. Recompute; which component moved more?
   (c) Why can't the lab compute (a) with real data, and which stored series are partial substitutes? What does
   each miss?
8. **A stress dashboard from stored data.** Assemble for mid-December 2026: SOFR − EFFR on 2026-12-16 (SOFR 4.18%,
   EFFR 4.14%), ON RRP and reserves (exercise 2), 10y − 3m (+59bp on 2026-12-17, Module 3 exercise 4), SLOOS 1.7,
   delinquency 2.62%. (a) For each, say whether it points to more or less stress and why. (b) List the Financial
   Stability Report's four vulnerability groups and mark which the lab covers. (c) Why is "no stress signal here"
   weak evidence?

## 4. Research questions

- How did consumer credit growth behave before and after past SLOOS tightening peaks (1990, 2000–01, 2008, 2020,
  2023)? Does it follow standards with a lag, or move with income?
- What caused the December 2024 level drop in G.19 consumer credit (reclassification, sale, break)? Check the G.19
  notes and the revision history before using the series across it.
- Do bank consumer delinquencies lead or lag charge-offs and the unemployment rate in this history? (Needs the
  charge-off series, available in the same Board release.)
- How large is the household debt service ratio now, and has it risen with 2026's higher rates? (Needs the Board
  series, published through the retiring DDP.)
- Is there a free, terms-verified source of corporate credit conditions (e.g. Board research series) that could
  replace licensed spread indices?

## 5. Knowledge check

1. When a bank makes a new loan, what happens to deposits and to reserves in the banking system as a whole?
2. Why does the money multiplier not describe U.S. bank lending today? Name two actual constraints on lending.
3. Name three items that drain reserves when they rise, and say who controls total reserves.
4. A SLOOS net tightening reading fell from 8.1 to 0.0. Did credit get easier?
5. Write the decomposition of a credit spread and say which component usually dominates.
6. Define delinquency and charge-off, and explain how loan growth can lower a delinquency rate.
7. Why is the change in consumer credit outstanding a net flow, and what does that imply for reading a decline?

## Answer key

1. (a) Assets: reserves 10, securities 20, loans 75 = 105; liabilities: deposits 95, equity 10. (b) Bank A:
   deposits −5, reserves −5 (reserves 5, deposits 90, loans 75, assets 100). Bank B: deposits +5, reserves +5.
   (c) System deposits +5 (money created by the loan); system reserves unchanged (they only moved between banks).
   (d) 10 / 100 = 10.0% before, 10 / 105 = 9.52% after. With zero reserve requirements and ample reserves, capital
   (and profitability and risk) binds, not reserves.
2. (a) 2,919,473 / 6,749,679 = 43.3%. (b) 6,749,679 − (2,919,473 + 924,399 + 9,871) = 6,749,679 − 3,853,743 =
   $2,895,936m; mostly currency in circulation (plus capital and other items), which the lab does not store.
   (c) Δreserves = 2,919,473 − 3,042,910 = −123,437. Δassets = +6,572; ΔTGA = +101,374; ΔON RRP = +9,590.
   Residual (other liabilities and capital) = 6,572 − 101,374 − 9,590 + 123,437 = +19,045. So
   −123,437 = 6,572 − 101,374 − 9,590 − 19,045: the TGA rise explains most of the drain. (d) A hypothesis:
   mid-December corporate tax receipts flow into the TGA (the lab has no daily Treasury cash data loaded).
   Wednesday levels swing with tax dates, settlements and month-ends; use averages or 13-week changes.
3. (a) Asset growth 192,818 − reserves (−14,179) − TGA 62,982 − ON RRP (−490) = 144,505: into other liabilities,
   mostly currency (not loaded). (b) By raising administered rates (IORB, ON RRP rate) with the range; in a floor
   system the rate is set by those, not by the quantity of reserves. EFFR stayed about 14bp above the bottom of the
   range (Module 3 exercise 1). (c) Reserves are not a lending constraint (no requirement; ample supply); lending
   depends on capital, profitability, standards and demand. A 0.5% change in reserves is noise in this regime.
4. (a) 18 (2022-Q3 to 2026-Q4; two quarters are exactly 0.0, none negative). (b) 24.2 + 39.1 + 44.8 + 46.0 + 50.8 +
   33.9 + 14.5 + 15.6 + 7.9 + 0.0 + 6.2 + 18.5 + 9.5 + 6.5 + 5.3 + 8.1 + 0.0 + 1.7 = 332.6. It shows tightening was
   persistent and has not been reversed; but each reading is a share of banks, not a size of change, and the panel
   changes, so the sum is an ordinal summary with no units. (c) No single "neutral" value exists; 1.7 is below the
   mean (+6.6) and 46% of quarters were net easing, so a near-zero reading is not unusual, but it still means
   standards did not ease on net. (d) Loan volumes (H.8, not loaded), SLOOS demand questions, and spreads/terms.
5. (a) 5,224,398.15 − 5,079,866.39 = $144,531.76m; 144,531.76 / 5,079,866.39 = 2.845%. (b) 1.02845 / 1.03845 − 1 =
   −0.96%. (c) 5,224,398.15 − 5,218,244.56 = $6,153.59m; m/m 0.118%; 1.00118^12 − 1 = 1.42%. One month is noisy; the
   3m rate (3.08%) averages a strong September (0.503% m/m). (d) Dec 2024 fell 5,065,689.77 → 4,947,229.57
   (−$118,460m, −2.34% m/m). The Dec 2025 y/y compares with that depressed base: 5,098,809.79 / 4,947,229.57 − 1 =
   3.06%, while Nov 2025 compares with the higher Nov 2024 base: 5,083,199.61 / 5,065,689.77 − 1 = 0.35%. A base
   effect, not a surge. Check the G.19 notes for breaks, reclassifications or loan sales; the lab stores values as
   published and does not adjust breaks. (e) The balance change nets new borrowing against repayments and
   charge-offs across all households; gross borrowing and its distribution are not observed.
6. (a) Lower part of its range but not unusually low: about 73% of quarters were at or above it; below the
   2008–09 peak (4.85%) and above the 2021 trough (1.52%); edging down (−0.10pp y/y). (b) 26.2 / 1,050 = 2.50%
   (from 2.62%) with no improvement in credit quality. (c) Tighter standards since 2022 may select better
   borrowers, so newer loans perform better (a hypothesis; needs cohort data); the denominator grew; standards
   respond to expected conditions (outlook, risk tolerance, funding), not only to current losses. (d) Nonbank
   and fintech lending, buy-now-pay-later, federally held student loans, and mortgages (which are not consumer
   loans in this series).
7. (a) EL = 1.0% × 60% = 0.60% = 60bp; premium = 150 − 60 = 90bp. (b) EL = 2.0% × 60% = 120bp; premium = 400 − 120 =
   280bp. EL rose 60bp, the premium 190bp: premia dominate moves in stress. (c) Corporate spread indices are licensed
   (not ingested). Substitutes: SLOOS (bank standards, direction only), delinquencies (realized consumer credit
   quality, bank loans only), the mortgage–Treasury spread (guaranteed MBS; prepayment and intermediation, not
   default risk). None prices corporate default risk in real time.
8. (a) SOFR − EFFR +4bp: slight repo pressure above the 3bp flag (watch, single day). ON RRP near zero (single-digit
   $bn): no buffer, so drains hit reserves. Reserves ~$2.9tn, about flat y/y: ample by the Fed's framework. 10y − 3m
   +59bp: not inverted. SLOOS 1.7: still tightening, barely. Delinquency 2.62% and falling: no consumer credit
   deterioration at banks. (b) Asset valuations (no: asset prices not ingested), borrowing by businesses and
   households (partly: consumer credit, delinquencies, SLOOS; no business debt or mortgages), financial-sector
   leverage (no), funding risks (partly: SOFR − EFFR, reserves, ON RRP). (c) The uncovered areas (spreads,
   volatility, bank funding, nonbank leverage) usually move first, and lagging quantities (delinquencies) confirm
   stress only after it starts.

Knowledge check: (1) Deposits rise by the loan amount (money is created); total reserves do not change (only the
Fed changes them; they move between banks when the money is spent). (2) Reserve requirements are zero and reserves
abundant; lending is constrained by capital, profitability (loan rate vs funding cost), risk appetite and standards,
borrower demand and regulation. (3) The TGA, currency in circulation and ON RRP balances (also foreign official
repo); the Fed controls total reserves through its assets and administered rates, while the Treasury and the public
shift the mix of its liabilities. (4) No: 0.0 means as many banks tightened as eased, i.e. standards stopped
tightening on net; the previous tightening was not reversed. (5) Spread ≈ expected default loss (PD × LGD) + credit
risk premium + liquidity premium (± taxes, options); the premia usually dominate, especially in stress.
(6) Delinquent: payment past due (30+ days or nonaccrual in the Board's series); charge-off: loan written off as
uncollectible, net of recoveries. With a fixed amount of problem loans, a larger loan book lowers the ratio.
(7) It equals new borrowing − repayments − charge-offs (plus breaks and reclassifications); a decline can coexist
with heavy borrowing by some households, so it says nothing about gross flows or their distribution.
