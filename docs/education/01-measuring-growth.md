# Module 1: Measuring and interpreting economic growth

Goal: read a GDP release and the labor and income data around it without common mistakes. Every exercise uses
data stored in this lab (latest vintage as of 2026-12-17). Commands assume the repo root. Answer keys are at the
end; work the numbers first.

## 1. Reading

### 1.1 Nominal vs real GDP
Nominal GDP values output at current prices. Real GDP values it at the prices of a reference year (chained 2017
dollars), so it moves only with quantities. Nominal growth ≈ real growth + price growth (the GDP price index).
A 6% rise in nominal GDP can be 2% more stuff and 4% higher prices, or the other way round. Only real GDP tells you
how much more was produced.

### 1.2 Components (expenditure approach)
GDP = C (personal consumption) + I (gross private domestic investment: fixed investment in equipment,
intellectual property and structures, plus the **change** in inventories) + G (government consumption and
investment) + NX (exports − imports). Imports are subtracted because they are already counted in C, I and G.
Higher imports do not by themselves reduce domestic production. BEA publishes each component's **contribution
to growth** in percentage points; contributions add up to real GDP growth.

### 1.3 Quarterly annualized vs year-over-year
BEA headlines the quarter-on-quarter change compounded to an annual rate: `((Q_t / Q_{t−1})^4 − 1) × 100`. It
answers "how fast did output grow this quarter, if that pace lasted a year?" and is volatile. Year-over-year
compares with the same quarter a year earlier, averages four quarters of growth, and turns later. A strong
annualized quarter after weak ones can coexist with modest y/y growth. Never compare one measure with the other.

### 1.4 Revisions
Each quarter is estimated three times (advance, second, third) in the following three months, then revised in
annual updates and comprehensive revisions. Early estimates rely on incomplete source data (e.g. services
spending, inventories, trade). This lab's backfilled history is the **latest vintage**: it shows today's view of
the past, not what was known at the time. Forward-observed values (`change_kind = new/revision`) build real-time
history from now on.

### 1.5 Consumption, disposable income and saving
Personal disposable income (DPI) = personal income − personal current taxes. The personal saving rate =
personal saving / DPI, where saving = DPI − outlays (consumption, interest, transfers). The saving rate is a
**residual**: errors in income or spending flow into it, so it is often revised by a percentage point or more.
If real spending grows faster than real DPI, the saving rate falls (arithmetically). That identity does not say
*why*: wealth, borrowing, expectations or measurement can each be the reason.

### 1.6 Productivity and the employment–output relationship
Output growth ≈ growth in hours worked + growth in output per hour (labor productivity). Hours = employment ×
average hours per worker. So GDP can grow faster than payrolls when hours per worker rise, productivity rises,
or output comes from less labor-intensive activity (e.g. equipment and software investment, inventories). Note
that official productivity covers the nonfarm business sector, not all of GDP. Payroll employment counts jobs,
not people or hours. A residual "GDP growth minus payroll growth" mixes all of these and is only a starting point.

## 2. Primary documentation

- BEA, *Measuring the Economy: A Primer on GDP and the National Income and Product Accounts*:
  https://www.bea.gov/resources/methodologies/measuring-the-economy
- BEA, *NIPA Handbook: Concepts and Methods of the U.S. NIPAs* (chapters 2–5 on GDP, consumption, investment):
  https://www.bea.gov/resources/methodologies/nipa-handbook
- BEA, What to know about GDP: https://www.bea.gov/resources/learning-center/what-to-know-gdp
- BEA, Personal saving rate: https://www.bea.gov/data/income-saving/personal-saving-rate
- BLS Handbook of Methods, Productivity measures and the Current Employment Statistics chapters
  (https://www.bls.gov/opub/hom/). This link was not checked automatically because bls.gov blocks automated clients.

## 3. Exercises (real data)

Run `uv run macro series GDP --n 6`, `uv run macro series GDP_NOMINAL --n 4`, `uv run macro series SAVING_RATE
--n 14`, `uv run macro series PAYROLLS --n 13` and `uv run macro report --no-save`.

1. **Annualizing.** Real GDP (chained 2017 dollars, SAAR, millions) was 24,408,011 in 2026-Q2 and 24,665,201 in
   2026-Q3. Compute the q/q % change and the annualized rate. Why is the second roughly four times the first?
2. **q/q vs y/y.** Q3 2026 grew 4.3% annualized but 2.3% y/y. Using the quarterly series (Q4 2025 0.2%,
   Q1 2026 2.5%, Q2 2.2%, Q3 4.3% annualized), explain why y/y is lower. Roughly, what is the average of the four
   annualized rates?
3. **Nominal vs real.** Nominal GDP grew 6.0% y/y in Q3 2026 and real GDP 2.3%. Approximate GDP price inflation.
   Compare it with core PCE inflation (3.3%). Why might they differ?
4. **Contributions.** For Q3 2026, BEA contributions (pp) are: consumption +2.78, investment +3.74 (of which
   equipment +1.21, IP products +0.75, inventories +1.64), net exports −3.21, government +0.97. (a) Check they sum
   to real GDP growth. (b) Compute "private final demand" (consumption + fixed investment). (c) How much of the
   quarter's growth came from inventories and trade together?
5. **Saving rate.** The saving rate over the 13 months to Oct 2026 was 4.9, 4.9, 5.0, 5.6, 5.3, 5.1, 4.4, 4.3,
   4.2, 4.4, 3.9, 3.6, 4.1%. Real DPI grew 1.6% y/y and real PCE 2.5%. Explain the link. List two explanations the
   lab cannot test with its current data.
6. **Employment and output.** Payrolls grew 0.5% y/y (Nov 2026) and real GDP 2.3% y/y (Q3). Write the
   decomposition output = hours × output per hour and list what data are needed to fill each term. Which of
   those does the lab have today, and which arrive with the next BLS refresh (`AWH`, `PRODUCTIVITY`)?
7. **Revisions.** Run `uv run macro revisions GDP`. Why is it empty today? What will make it non-empty, and what
   source (see `docs/vintages.md`) would allow measuring past revisions?

## 4. Research questions

- Is 2026's output growth driven by final demand or by inventory and trade swings that typically reverse?
- How much of the gap between GDP and payroll growth is hours per worker, productivity, or composition?
- Is the falling saving rate a funding source that can continue, given credit and wealth data?
- How large have revisions to early GDP estimates been historically around turning points (BEA archive)?

## 5. Knowledge check

1. True or false: a quarter of 4% annualized growth means GDP is 4% higher than a year ago.
2. Why are imports subtracted in the expenditure identity?
3. Which is more affected by inventory swings in a single quarter, q/q annualized or y/y growth? Why?
4. Name two reasons the saving rate is often revised.
5. Payrolls rose 0.5% while real GDP rose 2.3%. Give three non-exclusive explanations.
6. What does "latest vintage" mean for the history stored in this lab, and why does it matter for back-testing?
7. Why is official productivity not directly comparable with GDP divided by payroll employment?

## Answer key

1. Q/Q = 24,665,201 / 24,408,011 − 1 = 1.054%. Annualized = 1.01054^4 − 1 = 4.28%. Compounding four quarters
   gives slightly more than 4 × 1.054%.
2. Y/Y spans the last four quarters, including the weak 0.2% (annualized) Q4 2025. The average of 0.2, 2.5, 2.2
   and 4.3 is ≈ 2.3%, which matches y/y (approximately; the exact figure compounds the quarterly changes).
3. ≈ 6.0 − 2.3 = 3.7pp. The GDP price index covers investment, government and trade prices (export prices count,
   import prices do not), while PCE covers only consumer prices; terms of trade and investment prices can diverge.
4. (a) 2.78 + 3.74 − 3.21 + 0.97 = 4.28 ≈ 4.3. (b) 2.78 + (3.74 − 1.64) = 4.88pp. (c) 1.64 − 3.21 = −1.57pp. Trade
   and inventories subtracted from growth this quarter, so final demand was even stronger than the headline.
5. Spending grew faster than income, so saving (DPI − outlays) fell as a share of DPI. Untested: wealth effects
   (no Z.1 net worth), the distribution across income groups, and the saving rate's own revisions.
6. Output growth ≈ hours growth + productivity growth. Hours need payrolls × average weekly hours (AWH, next BLS
   refresh). Productivity needs BLS nonfarm business output per hour (PRODUCTIVITY, next BLS refresh). Today the
   lab has payrolls and GDP only, so it can compute only the crude residual (≈ +1.8pp).
7. Revisions are recorded only after the first load (backfill is latest vintage). They appear when BEA revises a
   stored quarter on a later refresh (e.g. the Q3 third estimate on 2026-12-23). The BEA Data Archive would provide
   past vintages.

Knowledge check: (1) False; it is the pace of one quarter. (2) Imports are already included in C, I and G but
were not produced domestically. (3) Q/Q annualized; one quarter's inventory change is compounded and not averaged
out. (4) The saving rate is a residual of two large, revised aggregates; source data such as tax records and
services spending arrive late. (5) Rising hours per worker, productivity growth, and composition (capital-intensive
or inventory-driven output); also measurement and revisions. (6) It is today's estimate of past values, so a
back-test using it assumes knowledge that was not available at the time. (7) It covers the nonfarm business
sector (excluding government, households and nonprofits, farms), and it uses hours, not jobs.
