# Module 5: International economics and exchange rates

Goal: read exchange rates, cross-country rate and inflation differentials and external accounts without the
usual mistakes (inverted quotes, par vs spot yields, HICP vs PCE, identities read as causes, UIP read as a
forecast). Exercises use the lab's ECB slice (euro area HICP, deposit facility rate, AAA yield curve, EUR/USD) next
to U.S. data (snapshot as of 2026-12-18). Commands assume the repo root. Answer keys are at the end; work the
numbers first. Numbers not taken from the lab are labelled **hypothetical**.

## 1. Reading

### 1.1 Exchange-rate quotation
An exchange rate is the price of one currency in another. Notation `EUR/USD = 1.071` means 1 euro (the **base**
currency) costs 1.071 U.S. dollars (the **quote** currency). **The lab stores EURUSD as USD per euro** (the ECB
reference rate), so a **higher** number means a stronger euro and a weaker dollar. The inverse (EUR per USD) is
1/1.071. Percentage changes are not symmetric: a euro that falls 8.6% against the dollar means a dollar that rises
about 9.4% against the euro (exercise 1); log changes are symmetric. Other conventions differ (USD/JPY is yen per
dollar), so always write the units. The ECB reference rate is a daily fixing published for information, not a
transaction rate. A **trade-weighted** (effective) exchange rate averages many bilateral rates (BIS, Fed Board
indexes); EUR/USD is one bilateral rate, not "the dollar".

**Nominal vs real.** The real exchange rate adjusts for price levels: `q = S × P_EA / P_US` (with S in USD per
euro). A rise in q is a real appreciation of the euro: euro-area goods get more expensive relative to U.S. goods.
In growth rates: `%Δq ≈ %ΔS + π_EA − π_US`.

### 1.2 Purchasing power parity
- **Absolute PPP:** the same basket costs the same in both places once converted: `S = P_US / P_EA`. It needs
  comparable price **levels**, which ordinary CPI/HICP indexes do not give (they are indexes with arbitrary base
  years). The OECD and the World Bank's International Comparison Program estimate PPP conversion factors; they are
  not loaded in the lab. Absolute PPP fails for non-traded goods (services, rent), transport costs, trade barriers
  and pricing to market; poorer countries have lower price levels (Balassa–Samuelson).
- **Relative PPP:** exchange rates move to offset inflation differentials: `%ΔS ≈ π_US − π_EA`. It needs only
  indexes but assumes PPP held in a base period. Empirically it fails at horizons of months to a few years
  (nominal and real rates move almost together, exercise 2); deviations decay slowly, with half-lives that the
  literature often puts at several years (Rogoff, 1996). PPP is a long-run anchor, not a timing tool.

### 1.3 Interest-rate differentials and uncovered interest parity
**Covered interest parity (CIP)** is an arbitrage condition: `F / S = (1 + i_USD) / (1 + i_EUR)`, with F the
forward rate (USD per euro). The forward is set by the rate differential; it is **not** a forecast. Since 2008 CIP
has shown persistent deviations (the cross-currency basis), linked to bank balance-sheet costs (BIS, 2016).

**Uncovered interest parity (UIP)** is a hypothesis about expectations: `E[%ΔS] ≈ i_USD − i_EUR`. The currency with
the higher interest rate should be expected to depreciate by the differential, so expected returns are equal in a
common currency. **It fails empirically**: across many currencies and decades, regressions of exchange-rate changes
on interest differentials give slopes well below one and often negative (Fama, 1984: the forward premium puzzle).
High-yield currencies have on average not depreciated enough, the basis of "carry trades", which earn the
differential and occasionally lose heavily in crashes. Explanations: time-varying risk premia, expectation errors,
slow-moving capital, and safe-haven demand (the dollar tends to rise in global stress). A single year's outcome
(exercise 6) can neither confirm nor reject UIP.

### 1.4 Balance of payments identities
BOP accounts (IMF BPM6) record a country's transactions with the rest of the world:
- **Current account (CA)** = goods and services balance (X − M) + primary income (investment income, compensation)
  + secondary income (transfers).
- **Capital account (KA)**: capital transfers and non-produced assets (small for the U.S.).
- **Financial account (FA)**: net acquisition of foreign financial assets − net incurrence of liabilities (direct
  investment, portfolio, other investment, reserve assets).
- Identity: `CA + KA = FA` (net lending to the rest of the world); the statistical gap is **net errors and
  omissions**. A current-account deficit is matched by net financial inflows, by construction.
- From national accounts: `CA = S − I` (national saving minus domestic investment) and `CA ≈ GNI − domestic
  absorption`. A deficit means the country spends more than its income and borrows the difference from abroad.

**Identities do not give causality.** "The deficit is financed by capital inflows" and "capital inflows cause the
deficit" are both consistent with `CA + KA = FA`; theory and other data must decide. The **net international
investment position** (BEA) is the stock counterpart: accumulated flows plus valuation changes (exchange rates and
asset prices move stocks without any flow).

### 1.5 Trade
Net exports in GDP are `X − M`. Imports are subtracted because they are already counted in C, I and G (Module 1
§1.2), so a rise in imports does not by itself reduce domestic production. Quarterly trade contributions to GDP
growth are large and often reverse (stockpiling ahead of tariffs, oil, aircraft shipments), and they interact with
inventories. A weaker currency tends to raise exports and lower imports with long lags (the J-curve: the trade
balance can first worsen because import prices rise before volumes respond). **Exchange-rate pass-through** to
import and consumer prices is partial and slow, and dollar invoicing makes it smaller for U.S. import prices than
for other countries'.

### 1.6 Capital flows
Gross flows (purchases and sales by residents and non-residents) are much larger than net flows and matter more for
financial stability: sudden stops and retrenchments are gross-flow events. The U.S. issues the main reserve and
invoicing currency, so foreign demand for dollar safe assets is a structural part of U.S. capital flows. Treasury's
TIC system reports cross-border portfolio holdings and flows (not loaded). In stress, flows into dollar assets can
strengthen the dollar even when U.S. conditions caused the stress.

### 1.7 Currency risk
A foreign asset's return in your currency is `(1 + r_local) × (S_end / S_start) − 1`. Over a year, exchange-rate
moves are often larger than yield differences (exercise 7). **Hedging** with forwards removes most of that risk, but
by CIP the hedged return is approximately the **domestic** rate (± the basis): hedging removes both the FX risk and
the yield pickup. Unhedged foreign bonds are mostly an FX exposure; this is a mechanism, not a recommendation.

### 1.8 Monetary policy divergence: comparing the Fed and the ECB
The lab can compare, with these comparability limits:
- **Policy rates.** The ECB steers money-market rates through the **deposit facility rate (DFR)** in a regime of
  ample excess liquidity (operational framework review, March 2024); €STR trades a little below it (not loaded).
  The Fed sets a **range**, and the EFFR is a **market** rate inside it. Like with like is DFR vs the Fed's
  administered floor rates, or €STR vs EFFR; DFR vs EFFR mixes an administered rate with a market rate (a gap of
  roughly the EFFR's position in the range). The lab dates ECB_DFR by **effective** date: 2.75% effective 2026-12-23
  was already published on 2026-12-18.
- **Yields.** U.S. Treasury yields in the lab are **par yields** (bond-equivalent, semiannual); ECB AAA yields are
  **spot** (zero-coupon) rates from a Svensson model, **continuously compounded**, fitted to AAA-rated euro area
  central government bonds only. Convert compounding (`2 × (e^{r/2} − 1)` for continuous → semiannual) and remember
  par ≠ spot when the curve slopes. The AAA curve sits below the all-issuer curve (`EA_GOV_10Y`); the gap is a
  credit/fragmentation gauge, so "the euro area 10y yield" depends on which curve you use.
- **Inflation.** The ECB targets 2% for the **HICP** (headline, symmetric, medium term); the Fed's 2% objective is
  in **headline PCE**. HICP excludes owner-occupied housing costs (PCE includes owners' imputed rent, a large
  weight), covers households' monetary expenditure only (PCE adds spending on their behalf, e.g. employer health
  insurance), uses annually updated chain-linked weights (PCE: Fisher chain), and is generally not revised except
  seasonal factors (PCE is revised with every NIPA update). Official HICP rates are **not seasonally adjusted**; the
  ECB's SA index gives slightly different y/y rates. Core definitions differ too: the ECB measure excludes energy,
  food, **alcohol and tobacco**. Eurostat changed HICP methodology in early 2026 (new dataset from 2026-02-04).

## 2. Primary documentation

- ECB, Monetary policy decisions: https://www.ecb.europa.eu/press/govcdec/mopo/html/index.en.html
- ECB, Key ECB interest rates: https://www.ecb.europa.eu/stats/policy_and_exchange_rates/key_ecb_interest_rates/html/index.en.html
- ECB, Monetary policy implementation (operational framework):
  https://www.ecb.europa.eu/mopo/implement/html/index.en.html
- ECB, Monetary policy strategy: https://www.ecb.europa.eu/mopo/strategy/html/index.en.html
- ECB, What is excess liquidity?
  https://www.ecb.europa.eu/ecb/educational/explainers/tell-me-more/html/excess_liquidity.en.html
- ECB, Euro short-term rate (€STR):
  https://www.ecb.europa.eu/stats/financial_markets_and_interest_rates/euro_short-term_rate/html/index.en.html
- ECB, Euro foreign exchange reference rates:
  https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html
- ECB, Euro area yield curves (Svensson model, AAA and all issuers):
  https://www.ecb.europa.eu/stats/financial_markets_and_interest_rates/euro_area_yield_curves/html/index.en.html
- ECB, HICP statistics: https://www.ecb.europa.eu/stats/macroeconomic_and_sectoral/hicp/html/index.en.html
- ECB Data Portal (the lab's source): https://data.ecb.europa.eu/
- Federal Reserve Board, H.10 Foreign Exchange Rates (incl. dollar indexes): https://www.federalreserve.gov/releases/h10/
- BIS, Effective exchange rate indices: https://www.bis.org/statistics/eer.htm
- BIS, Triennial Central Bank Survey, OTC foreign exchange turnover (April 2022): https://www.bis.org/statistics/rpfx22.htm
- BIS Quarterly Review (September 2016), Borio, McCauley, McGuire and Sushko, *Covered interest parity lost:
  understanding the cross-currency basis*: https://www.bis.org/publ/qtrpdf/r_qt1609e.htm
- BEA, U.S. International Transactions: https://www.bea.gov/data/intl-trade-investment/international-transactions
- BEA, U.S. International Trade in Goods and Services:
  https://www.bea.gov/data/intl-trade-investment/international-trade-goods-and-services
- BEA, U.S. International Investment Position:
  https://www.bea.gov/data/intl-trade-investment/international-investment-position
- Treasury, Treasury International Capital (TIC) System: https://home.treasury.gov/data/treasury-international-capital-tic-system
- Treasury, Macroeconomic and Foreign Exchange Policies of Major Trading Partners of the United States:
  https://home.treasury.gov/policy-issues/international/macroeconomic-and-foreign-exchange-policies-of-major-trading-partners-of-the-united-states
- IMF, *Balance of Payments and International Investment Position Manual*, sixth edition (BPM6):
  https://www.imf.org/external/pubs/ft/bop/2007/pdf/bpm6.pdf. This link was not checked automatically because
  imf.org returned HTTP 403 to the lab's automated client.

## 3. Exercises (real data)

Run `uv run macro series EURUSD --n 400` (and `--n 8000` for 1999), `ECB_DFR --n 20`, `EFFR --n 400`, `EA_AAA_2Y`,
`EA_AAA_10Y`, `EA_GOV_10Y`, `UST2Y`, `UST10Y` (`--n 400`), `EA_HICP_YOY`, `EA_HICP_CORE_SA`, `EA_HICP_SA --n 400`,
`PCE_PRICE`, `PCE_CORE`, `CPI --n 700` and `GDPC_NETEXP`.

1. **Quotation.** EUR/USD was 1.172 on 2025-12-17 and 1.071 on 2026-12-17 (USD per euro). (a) Express both as EUR
   per USD. (b) Compute the 12-month % change of the euro against the dollar and of the dollar against the euro.
   (c) Why do they differ, and what measure is symmetric? (d) A headline says "EUR/USD fell": which currency
   weakened? (e) The table prints −8.625% for the change to 2026-12-17. Why does your figure differ slightly?
2. **Relative PPP over one year.** U.S. CPI inflation was 3.733% y/y in Nov 2026; euro area HICP 3.7%. (a) What
   change in EUR/USD does relative PPP imply over the year? (b) Compare with exercise 1. (c) Compute the change in
   the real exchange rate of the euro (exact form). How much of the nominal move was real? (d) Redo (a) with
   Oct 2026 headline PCE (3.845%) and HICP (4.0%). Does the choice of index change the conclusion?
3. **Relative PPP since 1999.** EUR/USD was 1.179 on 1999-01-04 and 1.070 on 2026-12-18. U.S. CPI (SA) was 164.7 in
   Jan 1999 and 337.196 in Nov 2026; the euro area HICP index (ECB SA, 2025 = 100) 57.52 and 104.39. (a) Compute
   cumulative inflation in each. (b) Compute the EUR/USD rate implied by relative PPP from the 1999 base. (c) By how
   much is the euro below that? (d) List four reasons this is not a measure of "fair value".
4. **Policy divergence and real policy rates.** ECB DFR: 2.00% from 2025-06-11, 2.25% from 2026-06-17, 2.50% from
   2026-09-16, 2.75% effective 2026-12-23. EFFR: 3.64% (2025-12-17), 4.14% (2026-12-16); Fed range 4.00–4.25% from
   2026-12-10 (3.50–3.75% a year earlier). (a) Compute EFFR − DFR on 2025-12-17 and on 2026-12-16, and after
   2026-12-23 assuming (**hypothetically**) EFFR is unchanged. (b) Why is EFFR − DFR not a like-for-like policy
   differential? (c) Real policy rate proxies: Fed midpoint minus headline PCE y/y (3.845% Oct 2026; 2.657%
   Oct 2025) and DFR minus HICP y/y (3.7% Nov 2026; 2.1% Nov 2025). Compute both dates and the real differential.
   (d) Core: core PCE 3.261% (Oct 2026) vs ECB core HICP (SA) 2.553% (Oct 2026); 2.705% vs 2.390% a year earlier.
   Name three reasons the two core rates are not directly comparable. (e) On 2026-12-18 a back-test that looks up
   "the DFR in effect" by effective date returns 2.50%. Is that look-ahead bias, or the opposite?
5. **Yield differentials: spot vs par.** On 2026-12-17: UST2Y 4.81%, UST10Y 4.99% (par, semiannual); EA_AAA_2Y
   2.969%, EA_AAA_10Y 3.214% (spot, continuous); EA_GOV_10Y 3.795%. On 2025-12-17: 3.49%, 4.16%, 2.103%, 2.946%.
   (a) Compute raw 2y and 10y differentials (U.S. − EA AAA) on both dates and the changes. (b) Convert the EA rates to
   semiannual compounding and recompute. How much does it matter for levels and for changes? (c) Why does par vs
   spot also bias the 10y level comparison, and in which direction when the U.S. curve slopes upward? (d) Compute
   EA_GOV_10Y − EA_AAA_10Y. What does it measure?
6. **UIP for one year.** Use overnight policy-related rates as a crude one-year proxy (a **simplification**; the
   lab stores no 1-year rates): EFFR 3.64% and DFR 2.00% on 2025-12-17, EUR/USD 1.172. (a) What 12-month change in
   EUR/USD does UIP imply, and what level? (b) Compare with 1.071. (c) Does this outcome reject UIP? (d) What did
   the higher-yielding currency do, and how does that relate to the forward premium puzzle? (e) Compute the CIP
   forward with the same rates. Is it a forecast?
7. **Currency risk (hypothetical investor, real rates).** Treat the 2y yields of 2025-12-17 as one-year holding
   returns (a **simplification**: ignores price changes and the spot/par difference). (a) A dollar-based investor
   buys a euro asset yielding 2.103% at EUR/USD 1.172 and sells after a year at 1.071. Return in USD? (b) A
   euro-based investor buys a U.S. asset yielding 3.49%. Return in EUR? (c) Which mattered more: the yield
   difference or the exchange rate? (d) Approximately what would a fully hedged euro asset have returned in USD
   under CIP, and why?
8. **BOP and trade.** (a) **Hypothetical:** CA −1,000, KA +5, FA (net lending) −1,100. Compute net errors and
   omissions. (b) **Hypothetical:** national saving 18% of GDP, investment 22%. What is the CA balance? Give two
   opposite causal stories consistent with it. (c) Net exports contributed −3.21pp to real GDP growth (SAAR) in
   2026-Q3 and −1.10pp in Q2 (`GDPC_NETEXP`). Does that mean trade reduced U.S. production by 3.21pp? What else
   must you look at? (d) Why can the net international investment position change in a quarter with no flows?

## 4. Research questions

- How much of 2026's euro depreciation coincided with the widening of the U.S.–euro area 2y differential, and does
  that relationship hold across the 2022–2026 cycle? (Watch overlapping windows; Module 6.)
- How fast have deviations from relative PPP decayed for EUR/USD since 1999, and how sensitive is that to CPI vs
  PCE vs HICP and to the base month?
- Is the euro area's inflation surge in 2026 energy-driven (headline 3.7% vs core 2.4% SA in Nov) while U.S. core
  is higher? What do the components say about pass-through from the exchange rate?
- How large is the gap between U.S. par and spot (zero-coupon) yields at 2y and 10y? (Needs a Treasury spot curve
  with verified terms.)
- Does the AAA vs all-issuer spread widen when the ECB tightens? (Fragmentation risk.)

## 5. Knowledge check

1. EUR/USD rises from 1.07 to 1.10. Which currency appreciated, and what is the euro's value in EUR per USD at 1.10?
2. State absolute and relative PPP, and say why absolute PPP cannot be tested with CPI and HICP indexes.
3. What is the difference between covered and uncovered interest parity, and which one is an arbitrage condition?
4. What is the forward premium puzzle?
5. Write the BOP identity and the saving–investment identity for the current account.
6. Give three reasons the euro area HICP and U.S. PCE inflation rates are not directly comparable.
7. Why should you convert compounding before comparing ECB AAA yields with U.S. Treasury par yields, and what
   bias remains after converting?

## Answer key

1. (a) 1 / 1.172 = 0.8532 EUR per USD; 1 / 1.071 = 0.9337. (b) Euro: 1.071 / 1.172 − 1 = −8.62%. Dollar:
   0.9337 / 0.8532 − 1 = 1.172 / 1.071 − 1 = +9.43%. (c) Percentage changes use different bases; the log change
   ln(1.071 / 1.172) = −0.0901 is symmetric (−9.01% for the euro, +9.01% for the dollar). (d) The euro weakened, the
   dollar strengthened. (e) The lab computes from unrounded rates; the printed values are rounded to three decimals.
2. (a) π_US − π_EA = 3.733 − 3.7 = +0.03pp: essentially no change. (b) Actual −8.62%: relative PPP missed almost
   the whole move. (c) %Δq = (1.071 / 1.172) × (1.037 / 1.03733) − 1 = 0.913823 × 0.999682 − 1 = −8.65%: almost all of
   the nominal depreciation was a real depreciation. (d) 3.845 − 4.0 = −0.155pp: PPP implies a 0.15% fall in
   EUR/USD; same conclusion (a tiny predicted move against an 8.6% actual one).
3. (a) U.S.: 337.196 / 164.7 = 2.0473 (+104.7%). EA: 104.39 / 57.52 = 1.8148 (+81.5%). (b) 1.179 × 2.0473 / 1.8148
   = 1.179 × 1.1281 = 1.330. (c) 1.070 / 1.330 − 1 = −19.6%. (d) It assumes PPP held in Jan 1999 (the base month is
   arbitrary); CPI and HICP differ in scope (owner-occupied housing), weights and formula; the euro area's
   membership has grown since 11 founding members, so the HICP covers different countries over time; productivity
   and terms-of-trade trends (Balassa–Samuelson) and persistent capital flows move real exchange rates for decades.
4. (a) 3.64 − 2.00 = 1.64pp; 4.14 − 2.50 = 1.64pp; 4.14 − 2.75 = 1.39pp (hypothetical EFFR). (b) The DFR is an
   administered rate; EFFR is a market rate trading about 14bp above the bottom of the Fed's range (Module 3
   exercise 1). Compare the DFR with the Fed's floor rates, or €STR with EFFR. (c) Fed: 4.125 − 3.845 = +0.28pp now,
   3.625 − 2.657 = +0.97pp a year earlier. ECB: 2.50 − 3.7 = −1.20pp now, 2.00 − 2.1 = −0.10pp a year earlier. Real
   differential: 0.28 − (−1.20) = 1.48pp now vs 0.97 − (−0.10) = 1.07pp; widened 0.41pp, because euro area headline
   inflation rose by more (+1.6pp) than the ECB's +50bp. Months differ (Oct PCE vs Nov HICP). (d) HICP excludes
   owner-occupied housing, PCE includes imputed rent; PCE includes third-party payments (employer health care); the
   ECB core also excludes alcohol and tobacco; formulas differ; the ECB SA series differs from the official NSA rate.
   (e) The opposite: the 2.75% decision was already public on 2026-12-18, so dating by effective date delays known
   information (a model using it would lag). Look-ahead would be using a value before it was published.
5. (a) 2y: 4.81 − 2.969 = 1.841pp now; 3.49 − 2.103 = 1.387pp then; +45.4bp. 10y: 4.99 − 3.214 = 1.776pp;
   4.16 − 2.946 = 1.214pp; +56.2bp. (b) 2 × (e^{0.02969/2} − 1) = 2.991%; 2.114%, 3.240%, 2.968%. 2y: 4.81 − 2.991 =
   1.819 and 3.49 − 2.114 = 1.376 (+44.3bp); 10y: 4.99 − 3.240 = 1.750 and 4.16 − 2.968 = 1.192 (+55.8bp). Levels move
   by about 2–3bp, changes by about 1bp. (c) A par yield is a cash-flow-weighted average of spot rates; with an
   upward-sloping curve the 10y par yield is below the 10y spot rate, so U.S. par − EA spot understates the spot
   differential (by an amount the lab cannot measure without a U.S. spot curve). (d) 3.795 − 3.214 = 58bp: the
   extra yield on lower-rated euro area sovereigns, a credit/fragmentation gauge (also a curve-choice warning).
6. (a) +1.64%: 1.172 × 1.0164 = 1.191 (euro expected to appreciate, as the lower-yielding currency). (b) 1.071 /
   1.191 − 1 = −10.1%: a large miss. (c) No: UIP is about expected changes; one realization of a volatile variable
   says almost nothing (and the proxy rates are crude). (d) The dollar (higher-yielding) appreciated instead of
   depreciating, the direction typical of the forward premium puzzle; a carry position long USD vs EUR earned the
   differential plus the currency move. (e) F ≈ 1.172 × 1.0364 / 1.0200 = 1.191. It is fixed by arbitrage from the
   rates (CIP, ignoring the basis), so it equals the UIP "prediction" by construction and is not a forecast.
7. (a) 1.02103 × (1.071 / 1.172) − 1 = 1.02103 × 0.913823 − 1 = −6.70%. (b) 1.0349 × (1.172 / 1.071) − 1 =
   1.0349 × 1.094304 − 1 = +13.25%. (c) The exchange rate: an 8.6–9.4% move against a 1.39pp yield difference.
   (d) About the U.S. rate (≈ 3.5%, ± the cross-currency basis): hedging locks in the forward, which embeds the rate
   differential, so the hedged euro asset earns roughly the dollar rate.
8. (a) Net errors and omissions = FA − (CA + KA) = −1,100 − (−995) = −105. (b) CA = S − I = 18 − 22 = −4% of GDP.
   Story 1: low domestic saving (fiscal deficits, consumption) pulls in foreign funds. Story 2: strong foreign demand
   for U.S. assets (safe assets, returns) raises the dollar and the deficit. The identity cannot decide. (c) No:
   contributions are arithmetic; imports are subtracted because they are already in C, I and G. Look at final
   demand, inventories (stockpiling often offsets trade swings), and whether the swing reverses. (d) Valuation
   changes: exchange-rate moves change the dollar value of foreign-currency assets, and asset prices change both
   sides' holdings, with no transactions.

Knowledge check: (1) The euro appreciated (the dollar depreciated); 1 / 1.10 = 0.909 EUR per USD. (2) Absolute:
S = P_US / P_EA for the same basket; relative: %ΔS ≈ π_US − π_EA. CPI and HICP are indexes with arbitrary bases,
not price levels of a common basket, so only relative PPP can be checked with them. (3) CIP links the forward rate
to interest differentials (arbitrage, hedged); UIP says the expected spot change equals the differential (unhedged,
an expectations hypothesis). CIP is the arbitrage condition. (4) Empirically, high-interest currencies tend not to
depreciate by the interest differential and often appreciate, so forward rates are biased predictors of future spot
rates (Fama, 1984). (5) CA + KA = FA (net lending), with net errors and omissions closing the gap; CA = S − I.
(6) Owner-occupied housing (excluded from HICP, imputed rent in PCE); scope (PCE includes third-party payments);
formula and weights; HICP official rates are NSA and rarely revised while PCE is SA and revised; core definitions
differ. (7) ECB AAA rates are continuously compounded spot rates; Treasury par yields are semiannual bond-equivalent
yields. After converting compounding, the par vs spot difference remains (and AAA vs all-issuer credit differences).
