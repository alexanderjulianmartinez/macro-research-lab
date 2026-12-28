# International coverage: implementation plan

Status: **plan + one vertical slice (ECB, not yet registered)**. Prepared 2026-12-18. Scope: euro area, United
Kingdom, Japan, China, Canada. Research only; $0 data budget; official sources only. FRED/ALFRED (storage
prohibited without consent) and aggregators (Trading Economics, DBnomics redistribution, Investing.com, etc.) are
**not** used as substitutes, even where they mirror official data.

Everything marked **verified** was checked on 2026-12-18 by fetching the official page or calling the endpoint
with the project's generic `USER_AGENT` (no personal details sent). Release timings marked *typical* are from
publishers' usual calendars and still need checking against each official release calendar before they're
coded into `release_calendar.py`.

## 1. Summary and recommended rollout

| # | Source | Economies / indicators | Access | Terms | Complexity | Recommendation |
|---|---|---|---|---|---|---|
| 1 | **ECB Data Portal** (SDMX REST) | EA HICP (headline y/y, SA index, core SA), ECB deposit rate, AAA and all-issuer curves (2y/10y), EUR/USD and other ECB reference rates, EA unemployment (LFSI), EA GDP (MNA) | No key (verified) | Free use, cite ECB, flag modifications (verified) | **Low** | **Do first.** Slice implemented: `src/macro_lab/sources/ecb.py` |
| 2 | **Bank of Canada Valet** + **Statistics Canada WDS** | CA policy rate, USD/CAD, CPI, LFS unemployment, GDP (monthly + quarterly), industrial production | No key (verified both) | BoC: free use, attribute; StatCan Open Licence (verified) | **Low** | Second. **Exclude BoC bond yields**: CanDeal-proprietary (verified) |
| 3 | **Eurostat API** | EA industrial production (and cross-check GDP) | No key (verified) | Reuse allowed with source acknowledgement (verified) | Low | With or right after #1 (only IP isn't already in the ECB flows) |
| 4 | **Japan**: BoJ Time-Series API + MOF JGB CSV + Statistics Bureau / e-Stat **file downloads** (no API key) + ESRI CSV | JP call rate, USD/JPY, 2y/10y JGB, CPI, unemployment, GDP, IP | BoJ API & MOF CSV no key (verified); e-Stat **API needs registration** (verified) | BoJ: copying OK, credit BoJ, **commercial use needs permission**; MOF/Statistics Bureau: PDL 1.0 (verified) | **Medium** (BoJ/MOF low; CPI/LFS/GDP/IP files are Japanese-layout CSV/Excel) | Third. BoJ + MOF first (low), then the e-Stat files |
| 5 | **ONS** (UK) | CPI/CPIH, GDP (monthly + quarterly), unemployment, IoP | No key; JSON time-series endpoints work for all six ids (verified) | OGL v3.0 (verified) | Low–Medium | Fourth, **but read the UA question** (§3.2) |
| 6 | **Bank of England IADB** (UK) | Bank Rate, gilt yields, GBP/USD | **HTTP 403 to our generic client on all of bankofengland.co.uk** (verified) | Database: OGL, **except selected exchange-rate series** (verified) | Blocked | Needs a decision (§6). No browser impersonation |
| 7 | **China** (NBS, PBoC, CFETS, ChinaBond) | CPI, PPI, IP growth, urban unemployment, GDP growth, 7-day reverse repo / LPR, USD/CNY fixing, 10y CGB | NBS database **WAF-blocked (403)**; press releases reachable; CFETS needs a written licence for market data; ChinaBond terms not found | Mixed / ambiguous | **High** | Last; most of it needs approval or isn't available |

**Top recommendation:** register the ECB slice now (8 series, one request each, small payloads). Then do the
Canada pair, which covers a full G7 economy from two keyless, clearly licensed APIs (except bond yields), then
Japan's BoJ/MOF pieces.

## 2. Verified terms, access and limits by source

### 2.1 European Central Bank: Data Portal

- **Terms** ([ECB disclaimer & copyright](https://www.ecb.europa.eu/services/disclaimer/html/index.en.html),
  fetched 2026-12-18, no "last updated" date shown): "users of this website may make free use of the information
  obtained directly from it", on condition that "When such information is distributed or reproduced, it must
  appear accurately and the ECB must be cited as the source" and, "If the information is modified by the user",
  "this must be stated explicitly". The page says reference exchange rates and €STR carry no ECB liability.
  Authored documents need prior written authorisation (not relevant to data).
- **Attribution to use:** "Source: ECB Data Portal (European Central Bank)." For HICP add "compiled by Eurostat";
  the ECB's seasonally adjusted HICP is labelled as ECB-adjusted. Our derived measures (m/m, annualized, bp
  changes) are "modified", so they must be labelled as our calculations (the dashboard already does this for US
  series).
- **Access (verified):** `https://data-api.ecb.europa.eu/service/data/{flow}/{key}?format=csvdata`. No key, no
  registration. Supports `startPeriod`, `endPeriod`, `lastNObservations`, `firstNObservations`,
  `updatedAfter`, `detail=dataonly|serieskeysonly`. `If-Modified-Since` isn't honoured (always 200). Payloads are
  small: monthly HICP is about 360 rows; a daily yield since 2004 is about 3.2 MB as full-attribute CSV.
- **Rate limits:** no published limit found. The API help page (`data.ecb.europa.eu/help/api/overview`) returned
  HTTP 503 twice during review, so this is **unverified**. The adapter makes 8 GETs per run.
- **History (verified):** HICP from Jan 1997 (y/y, SA index) and Jan 1996 (NSA index); DFR changes from 1 Jan 1999;
  AAA/all-issuer curves from 6 Sep 2004; EUR/USD from 4 Jan 1999.
- **Important change (verified):** the old `ICP` dataset was **discontinued on 4 Feb 2026** (last observation Dec
  2025) and replaced by the `HICP` dataflow (index reference **2025 = 100**), following Eurostat's methodological
  changes. Eurostat's old `prc_hicp_manr` also stopped updating in Feb 2026. Use `HICP` only.

### 2.2 Eurostat

- **Terms** ([Eurostat copyright notice](https://ec.europa.eu/eurostat/web/main/help/copyright-notice), fetched
  2026-12-18; Commission Decision of 12 Dec 2011): data may be reused for commercial or non-commercial purposes
  "provided you acknowledge the source and indicate any changes you have made". Exceptions: third-party data, and
  data for non-EU/EFTA/candidate countries (e.g. US, Japan, China) aren't for commercial reuse. That doesn't
  matter here because we use euro area aggregates only.
- **Access (verified):** `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/{dataset}/{key}?format=SDMX-CSV`.
  No key. Each row carries a `LAST UPDATE` timestamp, which can be stored as `source_published_at`. No published
  rate limit found.
- Verified series: `sts_inpr_m/M.PRD.B-D.SCA.I21.EA20` (IP excl. construction, SCA, 2021=100; latest 2026-10 = 98.0,
  updated 17/12/26) and `namq_10_gdp/Q.CLV_I20.SCA.B1GQ.EA20` (real GDP index, latest 2026-Q3).
- **Gap:** the `une_rt_m` dimension order rejected `EA20`, so the query still needs fixing. Use ECB `LFSI` instead
  (verified).

### 2.3 Bank of Canada: Valet API

- **Terms** ([BoC Terms of Use](https://www.bankofcanada.ca/terms/), fetched 2026-12-18, no date shown): "the Bank
  permits you to freely use, copy, distribute and transmit its website content", provided "You must attribute the
  Bank of Canada as the source of the content, and indicate if changes were made", without suggesting
  endorsement. Third-party content is excluded "unless it expressly indicates that You may do so". Exchange rates
  "are released for statistical and analytical purposes only" (the underlying data is sourced from LSEG). Users
  must not "Circumvent such limit or limits imposed by the Bank with respect to the number or frequency of
  requests", and the Valet API is named as an example. Every Valet response embeds `"terms": {"url": ".../terms/"}`.
- **Bond yields are NOT usable (verified in series metadata):** `BD.CDN.2YR.DQ.YLD` / `BD.CDN.10YR.DQ.YLD` are
  sourced from CanDeal: "Benchmark yield data is proprietary to CanDeal and/or its licensors and is made
  available for reference purposes only. Commercial use, redistribution, or other reuse is not authorized by the
  Bank and requires any necessary permissions from CanDeal and/or its licensors." **Do not ingest.**
- **Access (verified):** `https://www.bankofcanada.ca/valet/observations/{series,...}/json?start_date=YYYY-MM-DD`
  (or `recent=N`). No key. No published numeric rate limit found; the docs page renders client-side and wasn't
  readable.
- Verified series: `V39079` target for the overnight rate (business daily, 2.75 on 2026-12-17) and `FXUSDCAD`
  (CAD per USD, daily average, 1.4449 on 2026-12-17).

### 2.4 Statistics Canada: Web Data Service

- **Terms** ([Statistics Canada Open Licence](https://www.statcan.gc.ca/en/reference/licence), date modified
  2025-07-10, fetched 2026-12-18): "worldwide, royalty-free, non-exclusive licence" to use, copy, publish,
  distribute and sell. Required notice: "Source: Statistics Canada, name of product, reference date. Reproduced and
  distributed on an "as is" basis with the permission of Statistics Canada." For value-added products: "Adapted
  from Statistics Canada, name of product, reference date. This does not constitute an endorsement by Statistics
  Canada of this product."
- **Access (verified):** `POST https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorsAndLatestNPeriods`
  (JSON list of `{vectorId, latestN}`); also `getBulkVectorDataByRange` and `getFullTableDownloadCSV`. No key.
  Limits ([WDS user guide](https://www.statcan.gc.ca/en/developers/wds/user-guide)): 50 requests/s overall and
  **25 requests/s per IP**. Releases at **08:30 ET**; tables can return HTTP 409 between midnight and 08:30 while
  locked. Each data point carries **`releaseTime`**, a real publication timestamp, so `source_published_at` can
  be filled.
- Verified vectors: `v2062815` unemployment rate SA (14-10-0287; 6.4% Nov 2026, released 2026-12-04T08:30);
  `v41690973` CPI all-items NSA (18-10-0004; 169.3 Nov 2026, released 2026-12-14T08:30); `v41690914` CPI all-items
  SA (18-10-0006); `v65201210` monthly real GDP, all industries, SAAR chained 2017$ (36-10-0434); `v62305752`
  quarterly real GDP at market prices, SAAR (36-10-0104).
- Note: StatCan table 10-10-0122/10-10-0139 also republishes BoC rates and bond yields. The yields come from the
  same CanDeal feed, so whether the Open Licence covers them is **ambiguous**. Don't use them without approval.

### 2.5 Bank of Japan: Time-Series Data Search API (launched 2026-02-18)

- **Copyright** ([BoJ copyright page](https://www.boj.or.jp/en/about/copyright.htm), fetched 2026-12-18, no date
  shown): "The information included in the site may be copied or reproduced with the exceptions below." The
  exceptions include "The copying or reproduction of the content for commercial purposes" (permission needed).
  "When copying or reproducing, the source, the Bank of Japan, should be explicitly credited." Contents "may not
  be altered or erased without the prior permission of the Bank".
- **API notice** ([Notice Regarding the Use of the API Service](https://www.stat-search.boj.or.jp/info/api_notice_en.pdf),
  fetched 2026-12-18): if a user **releases a service** using the API, they should notify the BoJ Research and
  Statistics Department by email (post.rsd17@boj.or.jp). The requested credit is: "This service uses the API
  provided by the "Bank of Japan Time-Series Data Search." The Bank of Japan does not guarantee the content of the
  service." "Excessive access frequency" is prohibited. A personal research tool that isn't released isn't a
  "service", so no notification is needed. Publishing anything built on it would need that email, which is a
  user decision.
- **Access (verified):** `https://www.stat-search.boj.or.jp/api/v1/getDataCode?format=json&lang=en&db=FM01&startDate=YYYYMM&code=STRDCLUCON`.
  No key. Limits ([API manual](https://www.stat-search.boj.or.jp/info/api_manual_en.pdf)): 250 series and 60,000
  data points per request, with a `NEXTPOSITION` pager; "Excessive access frequency may result in a restriction
  of access". Responses carry `LAST_UPDATE` (date only).
- Verified series: `FM01/STRDCLUCON` uncollateralized overnight call rate (1.228% on 2026-12-16); `FM08/FXERD01`
  USD/JPY 9:00 JST (161.79 on 2026-12-16) and `FXERD04` USD/JPY 17:00 JST (from 1998). `IR01/MADR1Z@D` is the basic
  loan rate (not the policy rate).
- **Gap:** no series for the **policy-rate guideline** (target for the call rate) was found in the FM01/IR01–IR03
  metadata. Options: (a) store the effective call rate (like EFFR) and (b) a hand-checked event table from BoJ
  Monetary Policy Meeting statements (HTML; medium effort).

### 2.6 Ministry of Finance Japan: JGB yields

- **Terms** ([MOF website notice](https://www.mof.go.jp/english/about_mof/notice/index.html), fetched
  2026-12-18): content is under the **Public Data License (Version 1.0)** "unless any rights are indicated". PDL 1.0
  allows commercial use with source citation, and the Japanese Government Standard Terms are CC BY 4.0-compatible.
  The JGB page itself carries only "Copyright © Ministry of Finance Japan. All Rights Reserved.", a **minor
  ambiguity**, but the site notice's licence governs.
- **Access (verified):** `https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv`
  (current month) and `.../historical/jgbcme_all.csv` (from 1974). No key. Constant-maturity yields 1Y–40Y,
  including **2Y and 10Y** (2026-12-01: 2Y 1.81, 10Y 2.724). The CSV has a title row, then a trailing blank row
  and a Japanese-encoded note, so the parser must tolerate both.

### 2.7 Statistics Bureau of Japan / e-Stat / ESRI / METI

- **Statistics Bureau terms** ([Terms of Use](https://www.stat.go.jp/english/info/riyou.htm), established
  2025-03-07, fetched 2026-12-18): PDL 1.0; "Commercial use of Content is also permitted"; "numerical data and
  data in Simple tables, graphs, and so forth are not subject to copyright". Citation: "Source: Statistics Bureau,
  Ministry of Internal Affairs and Communications website (URL of the relevant page)".
- **e-Stat terms** ([Terms of Use](https://www.e-stat.go.jp/en/terms-of-use), established 2016-01-29): free use
  including commercial; compatible with CC BY 4.0. Citation: "Source: Portal Site of Official Statistics of Japan
  website (https://www.e-stat.go.jp/)".
- **e-Stat API requires registration** ([API page](https://www.e-stat.go.jp/api/en): "Registration on e-Stat must
  be required for utilizing API functions"). This is an account with personal details, so it **needs the user's
  approval**. The keyless alternative is e-Stat's **file download** pages, e.g.
  `e-stat.go.jp/en/stat-search/files?toukei=...`, which were reachable (HTTP 200).
- **ESRI (Cabinet Office) GDP**: English QE pages reachable (`esri.cao.go.jp/en/sna/sokuhou/sokuhou_top.html`).
  CSV file URLs change every release, so they have to be discovered from the release page (medium effort).
- **METI industrial production**: `www.meti.go.jp` returns **HTTP 403** to our generic client (verified). Use the
  IIP files on e-Stat instead (to confirm), or treat it as a gap.

### 2.8 United Kingdom: ONS and Bank of England

- **ONS terms** ([ONS licences](https://www.ons.gov.uk/methodology/geography/licences), updated 2022-04-26;
  [bots/rate-limit policy](https://developer.ons.gov.uk/bots/), fetched 2026-12-18): Open Government Licence
  v3.0. Attribution: "Source: Office for National Statistics licensed under the Open Government Licence v.3.0".
  Rate limits: **120 requests / 10 s, 200 / min, 15 / 10 s for high-demand assets**; HTTP 429 with `Retry-After`,
  and ignoring it risks a block of up to an hour. **User-Agent rules:** name and version, plus "an organisation
  URL or a company contact email, but never a personal one".
- **ONS access (verified):** `https://www.ons.gov.uk/{topic path}/timeseries/{cdid}/{dataset}/data` returns JSON
  with `years`, `quarters` and `months` arrays and per-point `updateDate`. Example: `d7g7/mm23` (CPI annual rate).
  The CSV `generator` endpoint also responds. The beta API (`api.beta.ons.gov.uk`) doesn't carry these time
  series.
- **BoE terms** ([BoE legal page](https://www.bankofengland.co.uk/legal), "last updated 04 December 2026", fetched
  via the web tool): "Reproduction of data in the Database is subject to the terms of the UK Open Government
  Licence". Exceptions: "selected exchange rate data and series are excluded from this licence", and third-party
  data (e.g. LSEG) needs the third party's approval.
- **BoE access: blocked.** `bankofengland.co.uk` (IADB `_iadb-fromshowcolumns.asp`, the database home page, even
  `/legal`) returns **HTTP 403 (Akamai) to the generic client**, the same situation as bls.gov. We don't
  impersonate a browser.

### 2.9 China

- **NBS** ([Terms of Service](https://www.stats.gov.cn/english/nbs/200701/t20070104_59236.html), dated 2022-09-06,
  fetched 2026-12-18): "You are allowed to download and use the statistical data on this website." Reprints or
  quotes must state they come from the NBS website and include `www.stats.gov.cn`. Reprinting is framed around
  news or free public-information purposes, and **commercial use isn't addressed**, so terms are **ambiguous
  beyond personal research**. **Access:** the database query endpoint (`data.stats.gov.cn/.../easyquery.htm`)
  returned **HTTP 403 (WAF "UrlACL")**. English press releases (`stats.gov.cn/english/PressRelease/`) are
  reachable as HTML, which means release-text parsing (high effort, fragile).
- **NBS data content gaps:** IP is published only as **y/y growth of value added** (no index level); GDP as y/y and
  SA q/q growth (no official real level index); surveyed urban unemployment rate from 2018; CPI/PPI as y/y and
  m/m (index levels relative to a variable base). Transforms would need growth-rate profiles.
- **PBoC:** no copyright or terms page was found on the English site (fetched 2026-12-18); the footer only says the
  English translation is for reference. The policy rate (7-day reverse repo since 2024) and LPR (published on the
  20th by the National Interbank Funding Center) appear as announcements, not as a series API. **Terms
  unverified.**
- **CFETS (USD/CNY central parity):** the footer says "All Rights Reserved", and the data-service page says any
  institution or individual needing CFETS market data should obtain a **written licence**. **Not usable without
  approval/licence.**
- **ChinaBond (10y CGB):** proprietary pricing data (CCDC/ChinaBond Pricing Center); no public reuse terms found.
  The PBoC publishes a monthly "Chinabond Government Securities Yield" table in its statistics section; its reuse
  terms are unverified. **Gap.**

## 3. Indicator matrix

Legend: ✅ verified working endpoint and series id; ◐ source verified, series id or parsing still to confirm;
✖ not available or not permitted.

### 3.1 Euro area

| Indicator | Best official source | Series id | Freq | SA | History | Release (typical) | Complexity | Status |
|---|---|---|---|---|---|---|---|---|
| HICP headline y/y (official) | ECB `HICP` (Eurostat-compiled) | `HICP.M.U2.N.000000.4D0.ANR` | M | NSA | 1997-01 | Flash ~last working day; full ~17th of next month | Low | ✅ slice |
| HICP index, SA | ECB (ECB-adjusted) | `HICP.M.U2.Y.000000.4F0.INX` (2025=100) | M | Working-day & SA | 1997-01 | with full release | Low | ✅ slice |
| HICP core (ex energy, food, alcohol, tobacco), SA | ECB | `HICP.M.U2.Y.XEF000.4F0.INX` | M | SA | 1997-01 | with full release | Low | ✅ slice |
| ECB deposit facility rate | ECB `FM` | `FM.B.U2.EUR.4F.KR.DFR.LEV` (dates of change) | Event | n/a | 1999-01-01 | 8 meetings/yr; effective the following Wednesday | Low | ✅ slice |
| 2y / 10y yield (AAA curve) | ECB `YC` | `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y` / `SR_10Y` | Business daily | n/a | 2004-09-06 | next morning (~12:00 CET) | Low | ✅ slice |
| 10y yield (all issuers, all ratings) | ECB `YC` | `YC.B.U2.EUR.4F.G_N_C.SV_C_YM.SR_10Y` | Business daily | n/a | 2004-09-06 | next morning | Low | ✅ slice |
| EUR/USD | ECB reference rate | `EXR.D.USD.EUR.SP00.A` (USD per EUR, 14:15 CET) | Daily | n/a | 1999-01-04 | ~16:00 CET same day | Low | ✅ slice |
| Unemployment rate | ECB `LFSI` (Eurostat) | `LFSI.M.I9.S.UNEHRT.TOTAL0.15_74.T` | M | SA | to confirm | ~t+30 days | Low | ✅ endpoint (6.6% Oct 2026) |
| Real GDP | Eurostat `namq_10_gdp` or ECB `MNA` | `namq_10_gdp/Q.CLV_I20.SCA.B1GQ.EA20`; ECB `MNA.Q.Y.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.N` | Q | SCA | 1995 | preliminary flash t+30, t+45, full t+60 | Low | ✅ endpoints |
| Industrial production | Eurostat `sts_inpr_m` | `M.PRD.B-D.SCA.I21.EA20` | M | SCA | 1953/1991 | ~t+45 | Low | ✅ (ECB `STS` mirror stale at 2025-09: avoid) |
| Country 10y (DE, IT, FR…) | ECB `IRS` (convergence yields) | e.g. `IRS.M.DE.L.L40.CI.0000.EUR.N.Z` | M | n/a | 1990s | ~early month | Low | ✅ endpoint; optional |

Gaps: euro area composition codes (`U2` changing composition, `I9`/`EA20` fixed composition) must be shown in
notes, because mixing them changes country coverage. Market-implied ECB path: none.

### 3.2 United Kingdom

| Indicator | Best official source | Series id | Freq | SA | Release (typical) | Complexity | Status |
|---|---|---|---|---|---|---|---|
| CPI index / annual rate; CPIH | ONS MM23 | CPI index `D7BT` (2015=100; Nov 2026 = 144.5, released 2026-12-16), annual rate `D7G7`, CPIH index `L522` | M | NSA (ONS doesn't publish SA CPI) | ~Wed, mid-month (t+~17) | Low | ✅ |
| Real GDP | ONS QNA / monthly GDP | quarterly CVM SA £m `ABMI` (dataset `qna`: latest 2026 Q2; the first quarterly estimate appears in another dataset, which still needs checking); monthly GVA index CVM SA `ECY2` (`mgdp`, Oct 2026 = 103.3) | Q / M | SA | monthly ~t+40; quarterly first estimate ~t+45 | Low | ✅ ids |
| Unemployment rate (16+) | ONS LMS | `MGSX` (Jul–Sep 2026 = 4.7%, released 2026-12-15) | M (rolling 3-month) | SA | ~mid-month, t+~45 | Low | ✅ |
| Industrial production | ONS DIOP | `K222` (B–E production CVM SA; Oct 2026 = 101.7) | M | SA | with monthly GDP | Low | ✅ |
| Bank Rate | BoE IADB `IUDBEDR` | — | Event | n/a | MPC dates | Blocked | ✖ (403) |
| 2y / 10y gilt | BoE IADB (e.g. `IUDMNZC` 10y nominal zero-coupon) | — | D | n/a | next day | Blocked | ✖ (403) |
| GBP/USD | BoE IADB `XUDLUSS` | — | D | n/a | daily | Blocked; some FX series excluded from OGL | ✖ |

Fallback for GBP/USD: an ECB cross rate (USD/EUR ÷ GBP/EUR reference rates) is permitted under ECB terms but is a
**derived** series and must be labelled as ours. No fallback for gilts or Bank Rate was verified. The UK DMO
publishes gilt data, but its terms weren't checked.

### 3.3 Japan

| Indicator | Best official source | Series id | Freq | SA | Release (typical) | Complexity | Status |
|---|---|---|---|---|---|---|---|
| CPI (all items; ex fresh food "core") | Statistics Bureau via e-Stat file download (API needs registration) | to confirm (toukei `00200573`) | M | NSA and SA tables | national ~t+20 (Friday); Tokyo CPI same month | Medium | ◐ |
| Unemployment rate | Statistics Bureau LFS via e-Stat files | to confirm | M | SA | ~end of following month | Medium | ◐ |
| Real GDP | ESRI (Cabinet Office) QE CSV | to confirm per release | Q | SA (annual rate available) | 1st preliminary ~t+45, 2nd ~t+70 | Medium | ◐ |
| Industrial production | METI IIP (site 403) → e-Stat files | to confirm | M | SA | preliminary ~end of following month | Medium | ◐ |
| Policy rate | BoJ: no guideline series; effective call rate `FM01/STRDCLUCON` | `STRDCLUCON` | D | n/a | next business day | Low (proxy) / Medium (event table) | ✅ proxy |
| 2y / 10y JGB | MOF constant-maturity CSV | `jgbcme(_all).csv` columns `2Y`, `10Y` | D | n/a | same day (Tokyo) | Low | ✅ |
| USD/JPY | BoJ `FM08/FXERD04` (17:00 JST) or `FXERD01` (9:00) | `FXERD04` | D | n/a | next day | Low | ✅ |

### 3.4 China

| Indicator | Best official source | Form | Freq | SA | Release (typical) | Complexity | Status |
|---|---|---|---|---|---|---|---|
| CPI / PPI | NBS press release | y/y, m/m % | M | NSA | ~9th–10th | High (HTML) | ◐ terms ambiguous; DB blocked |
| Industrial production | NBS | y/y growth of value added only | M | NSA | ~15th–17th | High | ◐ |
| Surveyed urban unemployment | NBS | % (from 2018) | M | NSA | ~15th–17th | High | ◐ |
| GDP | NBS | y/y; q/q SA growth | Q | SA q/q | ~t+15–18 days | High | ◐ |
| Policy rate (7-day reverse repo), LPR | PBoC / NIFC announcements | event | Event / M (20th) | n/a | as announced | High | ◐ terms unverified |
| USD/CNY central parity | CFETS (PBoC-authorised) | daily fixing | D | n/a | 09:15 Beijing | — | ✖ written licence required |
| 10y CGB | ChinaBond (CCDC) | daily curve | D | n/a | — | — | ✖ proprietary; PBoC monthly table unverified |

### 3.5 Canada

| Indicator | Best official source | Series id | Freq | SA | Release (typical) | Complexity | Status |
|---|---|---|---|---|---|---|---|
| CPI all-items | StatCan 18-10-0004 (NSA) / 18-10-0006 (SA) | `v41690973` / `v41690914` | M | both | ~3rd Tuesday, 08:30 ET | Low | ✅ |
| Unemployment rate | StatCan LFS 14-10-0287 | `v2062815` | M | SA | ~first Friday, 08:30 ET | Low | ✅ |
| Real GDP (monthly, by industry) | StatCan 36-10-0434 | `v65201210` | M | SAAR | ~t+60 (with advance estimate for the next month) | Low | ✅ id |
| Real GDP (quarterly, expenditure) | StatCan 36-10-0104 | `v62305752` | Q | SAAR | ~t+60 | Low | ✅ id |
| Industrial production | StatCan 36-10-0434 "Industrial production" aggregate | vector to confirm | M | SAAR | with monthly GDP | Low | ◐ |
| Policy rate | BoC Valet | `V39079` (target for the overnight rate) | Business daily step | n/a | 8 fixed dates/yr, 09:45 ET | Low | ✅ |
| USD/CAD | BoC Valet | `FXUSDCAD` | D | n/a | ~16:30 ET | Low | ✅ ("statistical and analytical purposes only") |
| 2y / 10y GoC | BoC Valet `BD.CDN.*.DQ.YLD` | — | D | n/a | — | — | ✖ CanDeal proprietary |

## 4. Implementation notes

- **Adapter pattern:** one module per publisher, with pure `parse_*` functions plus `fetch(store, backfill)`.
  Each module only writes keys the registry assigns to it (inert until registered), validates units and index
  base on every fetch (a rebasing fails loudly rather than turning into whole-history "revisions"), and archives
  the raw payload. The ECB slice follows this.
- **New desk:** `G. International`, so US desks and assessments are unaffected. Assessment rules for
  international series are a methodology change: bump `METHODOLOGY_VERSION` and document thresholds before any
  international series feeds `assessment.py`.
- **Profiles:** existing profiles fit most series: SA price indices → `PRICE_INDEX`; official y/y rates →
  `RATIO`; event policy rates → `POLICY_RATE`; daily yields and FX → `YIELD_DAILY`. Don't use `PRICE_INDEX` on
  NSA indices (UK CPI, JP CPI NSA): their m/m and 3m-annualized rates are seasonal noise. Store the official y/y
  rate instead, or add a y/y-only profile (methodology change). China needs growth-rate-only handling.
- **Future-dated policy observations:** ECB `FM.B...DFR` lists a decided change at its **effective date**,
  which can be days ahead (2.75% effective 2026-12-23 was present on 2026-12-18). That matches the FOMC adapter's
  effective-date convention, but "latest" displays must not present it as already in force.
- **Scheduler:** ECB yields and FX are best fetched after ~16:30 CET; StatCan after 08:30 ET; BoJ the next Tokyo
  morning.
- **`source_published_at`:** StatCan `releaseTime` (real timestamp) and Eurostat `LAST UPDATE` are usable. ECB CSV
  exposes no publication time, so leave it unknown. BoJ `LAST_UPDATE` is a date only.
- **Release calendars:** ECB, Eurostat, ONS, StatCan and BoC publish calendars. Integrating them is a separate
  task.

## 5. Proposed `docs/data-sources.md` row (for the maintainer to add when registering)

| **ECB Data Portal** (HICP, key rates, yield curves, reference FX) | `data-api.ecb.europa.eu/service/data/{flow}/{key}?format=csvdata` | None | [ECB disclaimer & copyright](https://www.ecb.europa.eu/services/disclaimer/html/index.en.html) (verified 2026-12-18): free use of information obtained from the site; must appear accurately; **cite the ECB as source**; **state modifications explicitly**. HICP compiled by Eurostat (reuse with acknowledgement) | No published limit found (API help page 503 at review). 8 GETs/run; daily series incremental (400-day window), monthly/event full. Old `ICP` flow discontinued 2026-02-04 → `HICP` (2025=100). |

## 6. Open questions requiring the user's approval

1. **e-Stat API registration** (Japan) needs an e-Stat account with personal details. Use keyless file
   downloads instead (default), or approve registration?
2. **Bank of England**: the whole site returns 403 to our generic client. Options: (a) leave UK rates and FX as a
   gap; (b) manually save IADB CSVs into `data/manual/` (like the BLS ICS workaround); (c) contact the BoE to ask
   whether a named non-browser client is allowed (would involve contact details). Browser impersonation is ruled
   out.
3. **ONS User-Agent policy** asks for "an organisation URL or a company contact email, but never a personal one".
   Our UA has neither. Approve adding a non-personal URL (e.g. the project's repository URL) to the UA, or
   accept the risk of using the current UA within ONS rate limits?
4. **BoJ API "release of a service"** clause: no action while the tool stays personal. If anything built on BoJ
   data is published, an email notification to the BoJ and the credit line are required, and commercial use
   needs BoJ permission.
5. **China**: NBS terms say nothing on commercial use; the NBS database is WAF-blocked; CFETS requires a written
   licence; ChinaBond is proprietary. Approve HTML parsing of NBS press releases for headline growth rates only,
   or keep China as a documented gap?
6. **Canadian and Chinese bond yields** stay excluded (CanDeal and ChinaBond proprietary). The StatCan
   republication of BoC yields is ambiguous; using it would need explicit approval or written confirmation.
7. **Registering international series and the new desk**, and any assessment thresholds for them, is a
   `METHODOLOGY_VERSION` bump.

## v0.4 implementation: Canada and Japan

Status: **adapters implemented, not yet registered** (inert until `registry.py` assigns the Source values below).
Modules: `sources/boc.py`, `sources/statcan.py`, `sources/boj.py`, `sources/mof_japan.py`, `sources/estat.py`,
`sources/esri.py`; tests in `tests/test_international_ca_jp.py` (offline fixtures plus one `live` test per source).
Every series below was fetched live on **2026-12-19** with the generic `USER_AGENT` (no personal details, no
account, no key). Terms were re-checked on 2026-12-19 unless a different date is given.

### Per-indicator sources

| Key | Indicator | Source / id | Freq | Units | SA | History | Latest (2026-12-19) | Publication (typical) |
|---|---|---|---|---|---|---|---|---|
| CA_GDP_REAL | Real GDP, expenditure-based | StatCan WDS `v62305752` (36-10-0104) | Q | Millions of chained (2017) dollars, SAAR | SAAR | 1961-Q1 | 2026-Q3: 2,547,648 | ~t+60, 08:30 ET (Q3 on 2026-11-30) |
| CA_GDP_REAL_M | Real GDP at basic prices, all industries | StatCan `v65201210` (36-10-0434) | M | Millions of chained (2017) dollars, SAAR | SAAR | 1997-01 | 2026-09: 2,383,264 | ~t+60, 08:30 ET |
| CA_IP | Industrial production (value added) | StatCan `v65201219` (36-10-0434, "Industrial production") | M | Millions of chained (2017) dollars, SAAR | SAAR | 1997-01 | 2026-09: 389,203 | with monthly GDP |
| CA_CPI | CPI all-items | StatCan `v41690914` (18-10-0006) | M | Index 2002=100 | SA | 1992-01 | 2026-11: 169.7 | ~t+15–20, 08:30 ET |
| CA_UNRATE | LFS unemployment rate, 15+ | StatCan `v2062815` (14-10-0287) | M | Percent | SA | 1976-01 | 2026-11: 6.4 | first Friday, ~t+5–10, 08:30 ET |
| CA_CPI_TRIM | CPI-trim | BoC Valet `CPI_TRIM` | M | Percent, 12-month change | SA components | 1995-01 | 2026-11: 1.7 | with CPI (08:30 ET) |
| CA_CPI_MEDIAN | CPI-median | BoC Valet `CPI_MEDIAN` | M | Percent, 12-month change | SA components | 1995-01 | 2026-11: 2.0 | with CPI |
| CA_POLICY_RATE | Target for the overnight rate | BoC Valet `V39079` (business daily) | D (step) | Percent | n/a | 2009-04-21 | 2026-12-17: 2.75 | 8 fixed decision dates, 09:45 ET; new level shows from the next day |
| USDCAD | USD/CAD daily average | BoC Valet `FXUSDCAD` | D | CAD per USD | n/a | 2017-01-03 | 2026-12-18: 1.4426 | ~16:30 ET same day |
| JP_GDP_REAL | Real GDP (expenditure approach) | ESRI QE CSV `gaku-jk*.csv` (Real, SA series), path discovered per release | Q | Billions of chained (2020) yen, annual rate | SA (annualized level) | 1994-Q1 | 2026-Q3: 604,383.0 (release `qe263_2`) | 1st prelim ~t+46, 2nd ~t+70, 08:50 JST |
| JP_CPI | CPI all items, SA | e-Stat file `000040482947` (zmi2025c.csv), code 0901 | M | Index 2025=100 | SA (Statistics Bureau) | 2010-01 | 2026-11: 103.4 | ~t+18–25, 08:30 JST (Friday) |
| JP_CPI_CORE | CPI less fresh food, SA | same file, code 0902 | M | Index 2025=100 | SA | 2010-01 | 2026-11: 103.5 | same |
| JP_CPI_XFE | CPI less fresh food and energy, SA | same file, code 0906 | M | Index 2025=100 | SA | 2010-01 | 2026-11: 103.2 | same |
| JP_CPI_YOY | CPI all items, y/y (official) | e-Stat file `000040482953` (zmy2025s.csv), code 0001 | M | Percent change y/y | NSA | 1971-01 | 2026-11: 2.5 | same |
| JP_CPI_CORE_YOY | CPI less fresh food, y/y (official headline "core") | same file, code 0161 | M | Percent change y/y | NSA | 1971-01 | 2026-11: 2.6 | same |
| JP_UNRATE | LFS unemployment rate | e-Stat file `000031831358` (lt01-a10.xlsx, sheet 季節調整値) | M | Percent | SA | 1953-01 | 2026-10: 2.4 | ~t+30, 08:30 JST |
| JP_IP | Industrial production (mining & manufacturing) | e-Stat file `000040172363` (b2020_gsm1j.xlsx, sheet 生産, item 1000000000) | M | Index 2020=100 | SA | 2018-01 | 2026-10: 102.4 | prelim ~t+30 (08:50 JST), revised ~t+45 |
| JP_CALL_RATE | Uncollateralized overnight call rate (average) | BoJ API `FM01'STRDCLUCON` | D | Percent per annum | n/a | 1998-01-05 | 2026-12-16: 1.228 | ~2 Tokyo business days (LAST_UPDATE date only) |
| JP_GOV_2Y | JGB 2-year constant-maturity yield | MOF `jgbcme_all.csv` + `jgbcme.csv`, column `2Y` | D | Percent | n/a | 1974-09-24 | 2026-12-17: 1.865 | next morning ~08:30 JST (Last-Modified 23:30 UTC) |
| JP_GOV_10Y | JGB 10-year constant-maturity yield | same, column `10Y` | D | Percent | n/a | 1986-07-05 | 2026-12-17: 2.701 | same |
| USDJPY | USD/JPY spot, 17:00 JST, Tokyo market | BoJ API `FM08'FXERD04` | D | Yen per USD | n/a | 1998-01-05 | 2026-12-16: 162.1 | ~2 Tokyo business days |

### Verified terms (quotes, URLs, dates)

- **Bank of Canada** ([Terms of Use](https://www.bankofcanada.ca/terms/), checked 2026-12-18/19, no date on page):
  "the Bank permits you to freely use, copy, distribute and transmit its website content"; "You must attribute the
  Bank of Canada as the source of the content, and indicate if changes were made". Exchange rates "are released for
  statistical and analytical purposes only". No circumventing request limits. Each Valet response embeds the terms
  URL; the adapter fails if it changes. **Bond yields excluded** (CanDeal-proprietary, see §2.3).
- **Statistics Canada** ([Open Licence](https://www.statcan.gc.ca/en/reference/licence), date modified
  2025-07-10, checked 2026-12-18): "worldwide, royalty-free, non-exclusive licence"; notice "Source: Statistics
  Canada, name of product, reference date. Reproduced and distributed on an "as is" basis with the permission of
  Statistics Canada."; derived products "Adapted from Statistics Canada ...". WDS limits: 25 requests/s per IP;
  the adapter makes 2 POSTs per run.
- **Bank of Japan** ([copyright](https://www.boj.or.jp/en/about/copyright.htm), checked 2026-12-18; [API
  notice](https://www.stat-search.boj.or.jp/info/api_notice_en.pdf)): copying allowed except "for commercial
  purposes"; "the source, the Bank of Japan, should be explicitly credited"; no altering without permission;
  releasing a *service* built on the API needs an email notification and the credit line; "Excessive access
  frequency" prohibited. 2 GETs per run.
- **Ministry of Finance Japan** ([site notice](https://www.mof.go.jp/english/about_mof/notice/index.html), checked
  2026-12-19): copyright belongs to MOF "and Public Data License (Version 1.0; PDL 1.0) ... applies unless any rights
  are indicated". The JGB page footer says "All Rights Reserved" (minor ambiguity; the site licence governs).
- **e-Stat** ([Terms of Use](https://www.e-stat.go.jp/en/terms-of-use), established 2016-01-29, checked
  2026-12-19): Content "may be freely used, copied, publicly transmitted, translated or otherwise modified"; "Commercial
  use of Content is also permitted"; "numerical data and data in Simple tables, graphs, and so forth are not subject
  to copyright"; "The user must cite the source", e.g. "Source: Portal Site of Official Statistics of Japan website
  (https://www.e-stat.go.jp/)" / "Source: XX Survey (Ministry A)"; edited content needs a statement that it was
  edited. CC BY 4.0-compatible. `robots.txt` doesn't disallow `/stat-search/`. **Statistics Bureau** terms (PDL 1.0,
  established 2025-03-07) as in §2.7.
- **Cabinet Office / ESRI** ([Notice on Terms of Use](https://www.cao.go.jp/en/notice-e.html), "Last update: June
  9, 2023", checked 2026-12-19; ESRI's [Website Information](https://www.esri.cao.go.jp/en/goriyou-e.html) page
  links to it): Content "may be freely used, copied, publicly transmitted, translated or otherwise modified";
  "Commercial use of Content is also permitted"; numerical data "are not subject to copyright"; cite e.g. "Source:
  XX Survey (the Cabinet Office) (URL of the relevant page)"; state edits.
- **METI**: `www.meti.go.jp` returns **HTTP 403** to our generic client and to the web tool, so METI's own terms page
  couldn't be read. IIP is taken from **e-Stat's file download** under the e-Stat terms above. Not circumvented.

### Access notes

- **e-Stat file ids are stable** within an index base: the 2020-base CPI files (ids `0000321038xx`, created 2021)
  and the LFS files (`0000318313xx`) were still being updated in place in 2026-12. A base revision (CPI 2030 base,
  IIP 2025 base, an LFS table redesign) publishes new ids. The adapter checks the downloaded file name
  (`zmi2025c.csv`, `zmy2025s.csv`, `lt01-a10.xlsx`, `b2020_gsm1j.xlsx`), the column codes and labels, and the
  index base in the sheet title, so a change fails loudly.
- **The e-Stat API isn't used**: it requires account registration (not allowed). The CPI time-series files are CSV
  (Shift_JIS); LFS and IIP are xlsx (parsed with `openpyxl`, already a dependency).
- **ESRI** CSV paths change every release (`.../files/2026/qe263_2/tables/gaku-jk2632.csv`). The adapter follows
  the English QE top page's "Time series table" link to the release menu and takes its single `gaku-jk*.csv` link
  (3 GETs per run). The CSV's `Last-Modified` is recorded as `source_published_at`.
- **MOF**: the history file runs to the end of the previous month; the current-month file has the rest. The
  history file (~1.2 MB) is fetched on first run/backfill and during days 1–7 of each month, otherwise only the
  ~1.5 KB current file. "-" is skipped before a tenor starts and stored as NULL inside it (2Y has 361 such days in
  1978–80s).
- **StatCan** `releaseTime` (ET) is converted to UTC. One run records only one `source_published_at`, so it's set
  only when every fetched series shares the same latest release time; otherwise it's left unknown and each series'
  release time goes in the run notes.
- **BoJ** daily series include nulls for weekends and Tokyo holidays; those aren't stored. `LAST_UPDATE` is a date
  only, so `source_published_at` stays unknown.
- **Footnotes kept:** StatCan preliminary/revised symbols and status codes; IIP "P" (preliminary) months; LFS
  Okinawa exclusion (to June 1972 in the SA sheet), the 1953 sampling-frame revision and 2011 Mar–Aug supplementary
  estimates (Great East Japan Earthquake).
- **Scheduler windows (ET, suggested):** StatCan 08:45; BoC 17:00 (FX ~16:30 ET; CPI-trim/median and policy-rate
  updates come earlier the same day); MOF 19:00 (file refreshed ~08:30 JST = 18:30 ET); BoJ 21:00 (Tokyo morning);
  e-Stat 20:00 and ESRI 20:00 (Japanese releases at 08:30/08:50 JST = 18:30/18:50 ET the previous evening).

### Comparability caveats

- **Japan CPI**: the official "core" is **less fresh food** (`JP_CPI_CORE`, includes energy); "core-core" is
  **less fresh food and energy** (`JP_CPI_XFE`, still includes processed food and alcohol), which is the closest
  match to US CPI less food and energy. The y/y rates (`JP_CPI_YOY`, `JP_CPI_CORE_YOY`) are the officially
  published NSA rates: the Statistics Bureau doesn't recompute past rates from the linked index, so our y/y from
  the SA index can differ slightly. 2025-base CPI started in Aug 2026 (589 items, weights from 2025
  household spending); indices before Dec 2024 are linked. Japan's CPI includes imputed rent of owner-occupied
  housing, as US CPI does (owners' equivalent rent), but the weights and methods differ.
- **Canada CPI**: `CA_CPI` is StatCan's SA all-items index (our y/y from it is close to, but not identical to, the
  official NSA headline rate). CPI-trim and CPI-median are the Bank of Canada's preferred core measures. They're
  12-month rates computed from the distribution of component price changes, so they aren't exclusion-based like US
  core; there's no Canadian "ex food and energy" index here.
- **GDP SA conventions**: Canada (SAAR level, chained 2017 dollars) and Japan (SA level shown at annual rates,
  chained 2020 yen) both give levels, so `LEVEL_Q` computes q/q SAAR and y/y. Japan's official headline is the
  annualized q/q rate, which our calculation reproduces from the level (2026-Q3: -0.77%). Japan revises the full
  history at each release and at annual benchmark revisions. Canada's monthly GDP (`CA_GDP_REAL_M`) is GDP at
  basic prices by industry, not market prices.
- **Industrial production**: Canada's series is a **value-added chained-dollar level** (mining, quarrying, oil and
  gas, utilities and manufacturing), not an index; Japan's IIP is a **value-added index of mining and
  manufacturing** (no utilities), 2020=100, with history only from 2018-01 in the 2020-base file. The 2015-base
  series aren't spliced in (no synthetic linking).
- **Unemployment**: both are LFS-based ILO-style rates, SA. Japan's LFS uses the last week of the month as
  its reference week; definitions and benchmark population revisions differ (see the
  LFS notes). Levels aren't directly comparable with the US; changes are more comparable.
- **Policy rates**: `CA_POLICY_RATE` is the official target. **`JP_CALL_RATE` is the effective uncollateralized
  overnight call rate, not the BoJ policy target**: a market rate that can sit a few bp away from the guideline
  (1.228% on 2026-12-16). No machine-readable official series for the BoJ guideline was found (BoJ API databases
  FM01, IR01–IR03 checked). Statement-based targets would need a hand-checked event table (not built).
- **Yields**: JGB yields are MOF's constant-maturity series. ECB (Svensson spot) and US Treasury (par) curves use
  different methods, so compare changes rather than precise levels. **No Canadian yields** (see below).
- **FX quoting**: both are quoted as local currency per USD (USD/CAD daily average of LSEG data; USD/JPY 17:00 JST
  Tokyo interbank central rate). `EURUSD` is USD per EUR, the opposite direction. Higher USDCAD/USDJPY = a weaker
  local currency.

### Blocked or not implemented

| Item | Status | Specific prerequisite |
|---|---|---|
| Canada 2y/10y GoC yields | **Gap** | BoC Valet `BD.CDN.*.DQ.YLD` are CanDeal-proprietary ("Commercial use, redistribution, or other reuse is not authorized by the Bank"). StatCan 10-10-0122/0139 republishes the same CanDeal feed; licence coverage is ambiguous. Needs written permission from CanDeal (or StatCan confirmation that the Open Licence covers those vectors). |
| BoJ policy-rate guideline | **Proxy only** (`JP_CALL_RATE`) | No official machine-readable series. Option: a hand-maintained event table from BoJ MPM statement pages (HTML; manual verification each meeting). |
| Japan IIP before 2018 | **Not stored** | Only in 2015-base and older e-Stat files (different base). Linking them would be a synthetic splice: not done. |
| METI website (IIP release pages, terms) | **HTTP 403** | Not circumvented. If METI's own files are wanted, ask METI whether a named non-browser client is allowed. |
| e-Stat API | **Not used** | Requires account registration, which is not allowed. File downloads cover everything needed. |
| BoJ "service" use | No action while personal | If anything built on BoJ data is published: email the BoJ Research and Statistics Department (address in the API notice) and show the credit line. Commercial use needs BoJ permission. |
| BIS/OECD/Eurostat/IMF cross-checks | Out of scope here | Handled by the separate BIS/OECD/Eurostat work. |

## v0.4 implementation: Eurostat, BIS, OECD (UK, China, euro area)

Status: three adapters, **inert until registered** (no `Source` enum values yet): `src/macro_lab/sources/eurostat.py`,
`bis.py`, `oecd.py`; offline tests in `tests/test_international_global.py` (one `@pytest.mark.live` per source).
Every series below was live-verified on 2026-12-19 with the generic `USER_AGENT` (no personal details, no account),
and written end-to-end into a scratch copy of the DB (append-only writes; a second run was all `unchanged`). IMF was
skipped (optional; not needed once BIS/OECD covered the gaps).

### Verified terms (2026-12-19)

- **Eurostat** ([copyright notice](https://ec.europa.eu/eurostat/web/main/help/copyright-notice), re-fetched): reuse
  for any purpose "provided you acknowledge the source and indicate any changes you have made" (Commission Decision
  2011/833/EU). Exceptions (third-party data; non-EU/EFTA/candidate country data) don't affect euro area aggregates.
  No key, no published rate limit. 3 GETs per run (full history; payloads are 128-430 rows).
- **BIS** ([Terms of permitted use of BIS statistics](https://data.bis.org/help/legal), no date shown): "The use of the
  statistics is unrestricted, provided that: if the statistics are reproduced, the BIS must be cited [...] as the
  source", use is not misleading (no implied endorsement), and inclusion in a commercial product carries no extra
  charge. API terms (same page): "as-is"; users "agree, for each API, to use the most up-to-date version available"
  (so we use **API v2**, not v1); the BIS may "limit or suspend any User's IP address access". No numeric rate limit
  in the [v2.1.0 API spec](https://stats.bis.org/api-doc/v2/). The [general BIS terms](https://www.bis.org/about/terms-conditions)
  defer to the Data Portal terms for statistics. The BIS republishes national data (BoE, PBoC, BoJ, BoC, ECB) as BIS
  statistics; we rely on the BIS terms for those copies.
- **OECD**: `www.oecd.org` returns **HTTP 403 (Cloudflare)** to our client *and* to the web-fetch tool, so the
  [Terms and Conditions](https://www.oecd.org/en/about/terms-conditions.html) were read via search-engine excerpts of
  the official page. **Confirmed in a browser on 2026-12-28**: the quoted data terms match, and the API section adds
  that APIs are as-is, limits and IP blocks are at the OECD's discretion, the latest API version should be used, and
  registration is voluntary. Data: "You can extract from, download,
  copy, adapt, print, distribute, share and embed Data for any purpose, even for commercial use. You must give
  appropriate credit to the OECD by using the citation associated with the relevant Data, or, if no specific citation
  is available, [...] OECD (year), (dataset name), (data source) DOI or URL (accessed on (date))"; third-party data
  may carry restrictions the user must check. Per the OECD Open Access policy, content from 1 July 2024 is generally
  **CC BY 4.0**. The API itself (`sdmx.oecd.org`) is reachable without a key.
  **Rate limits** ([API best practices](https://www.oecd.org/en/data/insights/data-explainers/2024/11/Api-best-practices-and-recommendations.html),
  also via excerpts): current page "60 data downloads per hour"; an older copy says "20 queries per minute and 20
  data downloads per hour". The adapter assumes the stricter one: **5 requests per run** (one per dataflow, series
  batched with `+`), a 4 s pause between requests, and **no retry on HTTP 429** (it would extend the block). Don't
  run OECD more than ~3 times per hour (e.g. avoid tight `--backfill` loops).

### Per-indicator detail

Units are as published; we never rescale or invert. "Lag" = typical days from end of reference period to
availability in that API (observed 2026-12-19), not an official release time.

| Key | Source / id | Freq | Units | SA | History | Latest (2026-12-19) | Lag |
|---|---|---|---|---|---|---|---|
| `EA_GDP_REAL` | Eurostat `namq_10_gdp/Q.CLV_I20.SCA.B1GQ.EA21` | Q | Index 2020=100, chain-linked volumes | SCA | 1995-Q1 | 115.382 (2026-Q3) | ~45 |
| `EA_UNRATE` | Eurostat `une_rt_m/M.SA.TOTAL.PC_ACT.T.EA21` | M | % of labour force, 15-74 | SA | 2000-01 | 6.6 (2026-10) | ~32 |
| `EA_IP` | Eurostat `sts_inpr_m/M.PRD.B-D.SCA.I21.EA21` | M | Index 2021=100 (B-D, excl. construction) | SCA | 1991-01 | 97.9 (2026-10, flag `i`) | ~46 |
| `BIS_POLICY_GB` | BIS `WS_CBPOL/D.GB` | Event (dates of change) | % p.a. | n/a | 1946-01-01 | 4.00 since 2026-11-05 | ~5-7 |
| `BIS_POLICY_CN` | BIS `WS_CBPOL/D.CN` | Event | % p.a. | n/a | 1996-01-01 | 3.00 since 2025-05-20 | ~5-7 |
| `BIS_POLICY_JP` | BIS `WS_CBPOL/D.JP` | Event | % p.a. | n/a | 1946-01-01 | 1.25 since 2026-09-24 | ~5-7 |
| `BIS_POLICY_CA` | BIS `WS_CBPOL/D.CA` (cross-check) | Event | % p.a. | n/a | 1960-07-27 | 2.75 since 2026-12-10 | ~5-7 |
| `BIS_POLICY_XM` | BIS `WS_CBPOL/D.XM` (cross-check) | Event | % p.a. | n/a | 1999-01-01 | 2.50 since 2026-09-16 | ~5-7 |
| `BIS_USDGBP` | BIS `WS_XRU/D.GB.GBP.A` | Business daily | GBP per USD | n/a | 1953-08-10 | 0.779698 (2026-12-15) | ~4-7 |
| `BIS_USDCNY` | BIS `WS_XRU/D.CN.CNY.A` | Business daily | CNY per USD | n/a | 1981-01-02 | 6.698593 (2026-12-15) | ~4-7 |
| `BIS_USDJPY` | BIS `WS_XRU/D.JP.JPY.A` (cross-check) | Business daily | JPY per USD | n/a | 1969-12-01 | 162.042299 (2026-12-15) | ~4-7 |
| `BIS_USDCAD` | BIS `WS_XRU/D.CA.CAD.A` (cross-check) | Business daily | CAD per USD | n/a | 1945-01-01 | 1.443213 (2026-12-15) | ~4-7 |
| `BIS_CPI_GB_YOY` | BIS `WS_LONG_CPI/M.GB.771` | M | % y/y | NSA (y/y) | 1916-01 | 3.65 (2026-10) | ~50 |
| `BIS_CPI_CN_YOY` | BIS `WS_LONG_CPI/M.CN.771` | M | % y/y | NSA (y/y) | 1996-01 | 0.7 (2026-10) | ~50 |
| `OECD_GB_GDP_REAL` | OECD `DSD_NAMAIN1@DF_QNA,1.1/Q.Y.GBR.S1.S1.B1GQ._Z._Z._Z.XDC.L.N.T0102` | Q | GBP millions, chained volumes, reference year 2024 (not annualised) | SA | 1955-Q1 | 749,999 (2026-Q3) | ~60-80 |
| `OECD_GB_CPI_YOY` | OECD `DSD_PRICES@DF_PRICES_ALL,1.0/GBR.M.N.CPI.PA._T.N.GY` | M | % y/y | NSA | 1956-01 | 3.6 (2026-11) | ~20 |
| `OECD_GB_CPI_CORE_YOY` | OECD `.../GBR.M.N.CPI.PA._TXCP01_NRG.N.GY` | M | % y/y, CPI excl. food and energy | NSA | 1971-01 | 3.0 (2026-11) | ~20 |
| `OECD_GB_UNRATE` | OECD `DSD_LFS@DF_IALFS_UNE_M,1.0/GBR.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M` | M | % of labour force, 15+ | SA | 1983-01 | 4.6 (2026-08) | ~80-110 |
| `OECD_GB_IRLT` | OECD `DSD_STES@DF_FINMARK,4.0/GBR.M.IRLT.PA._Z._Z._Z._Z.N` | M (monthly average) | % p.a. | n/a | 1960-01 | 5.1974 (2026-11) | ~20 |
| `OECD_GB_IP` | OECD `DSD_STES@DF_INDSERV,4.3/GBR.M.PRVM.IX.BTE.Y._Z._Z.N` | M | Index 2015=100 (B-E) | SA | 1948-01 | 101.98 (2026-09) | ~75 |
| `OECD_CN_GDP_YOY` | OECD `DF_QNA/Q.Y.CHN.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102` | Q | % y/y, real | see caveat | 1993-Q1 | 4.5 (2026-Q3) | ~30 |
| `OECD_CN_GDP_QOQ` | OECD `DF_QNA/Q.Y.CHN.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102` | Q | % q/q, real (not annualised) | SA | 2011-Q1 | 1.2 (2026-Q3) | ~30 |
| `OECD_CN_CPI_YOY` | OECD `DF_PRICES_ALL/CHN.M.N.CPI.PA._T.N.GY` | M | % y/y | NSA | 1987-01 | 0.6 (2026-11) | ~20 |
| `OECD_CN_IRLT` | OECD `DF_FINMARK/CHN.M.IRLT.PA._Z._Z._Z._Z.N` | M | % p.a. | n/a | 2014-01 | 1.65 (2026-10) | ~50 |

### Comparability caveats

- **Euro area composition:** Eurostat series use `EA21` (fixed composition incl. Bulgaria, back-calculated over the
  whole history); ECB HICP series use `U2` (changing composition). `une_rt_m` no longer accepts `EA20`, which was the
  "gap" noted in §2.2. `EA_UNRATE` (Eurostat, 15-74, SA) should match ECB `LFSI` (also Eurostat-sourced).
- **Eurostat `i` flag** ("value imputed by Eurostat or other receiving agencies") marks recent EA IP months where
  some national data were estimated; kept as the footnote. `LAST UPDATE` is a dataset update time (Luxembourg local,
  converted to UTC); it is stored as `source_published_at` only when a run saw one distinct value, otherwise unknown.
- **BIS policy-rate definitions** (from each series' `COMPILATION` note, validated on every row): **GB** official Bank
  Rate since 3 Aug 2006 (repo rate 1997-2006, earlier MLR/Band 1 dealing rate/bank rate); **CN** the **1-year Loan
  Prime Rate** since 20 Aug 2019 (official 1-year lending rate 1996-2019). It is **not** the PBoC's 7-day reverse repo
  rate, which has been the main policy rate since 2024; no permitted source for the 7-day rate was found. **JP**
  the BoJ's guideline for the uncollateralized overnight call rate (BoJ's own API has no guideline series, see §2.5,
  so this fills that gap); **CA** target for the overnight rate since 1994 (bank rate before); **XM** ECB deposit
  facility rate since 18 Sep 2024 (MRO rate 1999-2024), so it differs from `ECB_DFR` before Sep 2024. A change of
  instrument wording fails the fetch loudly rather than silently splicing a new definition.
- **BIS policy storage:** BIS publishes calendar-daily step series; we keep only change dates (plus the first
  value). Values are as published; `POLICY_RATE` transforms rebuild the step. BIS dates are effective dates as
  compiled by the BIS. If the BIS ever moved a change date inside the 400-day incremental window, the old change
  point would remain stored (append-only); a `--backfill` run re-derives the full set.
- **BIS FX:** units of **national currency per US dollar** (USD base), stored as published and never inverted. Keys
  follow `BIS_USD{CCY}` = CCY per 1 USD. That is the opposite convention to ECB `EURUSD` (USD per EUR) and to the
  market quote for sterling (GBP/USD = USD per GBP): **`BIS_USDGBP` rising = sterling weakening**. BIS daily rates
  are "average of observations through period" as compiled by the BIS (`COLLECTION=A`); they are not the BoE 16:00 London rate, the CFETS central parity, or the ECB 14:15 CET reference rate, so
  levels differ slightly from those benchmarks. CNY is published here under BIS terms; the CFETS fixing itself still
  needs a CFETS licence (§2.9). Updates are roughly weekly with a few days' lag, so FX is not same-day.
- **BIS long CPI:** y/y rates compiled by the BIS from national sources (CN = NBS y/y from 1996; the GB history back
  to 1916 necessarily splices older national price indices, see the BIS long-series documentation before relying on
  pre-war data). We store y/y only, not the BIS indices (2010=100), which for China can only be a construction from
  the y/y rates.
- **OECD UK unemployment** is the OECD *harmonised* monthly rate (ILO definitions, ages 15+), built from the ONS
  Labour Force Survey's rolling three-month data. It is close to ONS `MGSX` (16+, rolling three months) but not
  identical (OECD Aug 2026 = 4.6 vs ONS Jul-Sep 2026 = 4.7), and the OECD refreshes after the ONS, so it lags.
- **OECD UK GDP** is the ONS chained-volume series as transmitted to the OECD (reference year 2024; quarterly
  levels, not annualised). A reference-year change (`REF_YEAR_PRICE`) fails the fetch so the rebasing isn't
  recorded as a revision of the whole history; update the expected value in `oecd.py` then. It typically lags the
  ONS first estimate by a few weeks.
- **OECD UK IP** is B-E (production industries, incl. mining, utilities and water), SA, 2015=100 as published by the
  OECD; check the base against ONS `K222` before comparing levels (growth rates should match).
- **OECD UK CPI / core** are NSA y/y; the ONS doesn't publish SA CPI. "Core" here is the OECD's "all items less food
  and energy", which is close to but not the same as ONS's headline core (excl. energy, food, alcohol and tobacco).
- **China CPI is y/y only and NSA.** The NBS publishes y/y and m/m rates, not a fixed-base index; OECD/BIS indices
  are derived. NBS core CPI is not in the OECD or BIS flows.
- **China GDP:** NBS publishes no official real level index. `OECD_CN_GDP_YOY` is labelled "SA" (`ADJUSTMENT=Y`) by
  the OECD, but the NBS computes y/y growth on unadjusted data; treat it as the official y/y rate. `OECD_CN_GDP_QOQ`
  is the NBS seasonally adjusted q/q rate (from 2011). Use `RATIO_Q`-style handling (no level transforms).
- **China long-term rate (`OECD_CN_IRLT`)**: monthly 10-year government bond yield in the OECD MEI; the OECD doesn't
  name the original provider in the data, and the underlying curve is most likely ChinaBond (proprietary, §2.9).
  OECD terms allow reuse but warn that third-party data may carry restrictions. **Register only with approval**, and
  label it as OECD-published.
- **China IP:** no index or growth series in the OECD (INDSERV/KEI only have construction for China) or BIS. Gap.

### Blocked / not available, with prerequisites

| Item | Status | Prerequisite |
|---|---|---|
| UK Bank Rate, gilts, GBP/USD direct from BoE | BoE site 403 (§2.8) | Covered by `BIS_POLICY_GB`, `OECD_GB_IRLT` (monthly only), `BIS_USDGBP`. Daily gilts still a gap: needs BoE access decision (§6.2) |
| UK data direct from ONS (monthly GDP, timelier unemployment/IP) | Not used: ONS UA policy | User approval of an organisation URL/company email in the UA (§6.3) |
| UK 2y gilt | No permitted source found | BoE access or UK DMO terms check |
| China 7-day reverse repo (current PBoC policy rate) | Not in BIS (BIS uses 1y LPR); PBoC terms unverified | PBoC terms + parsing announcements, or user acceptance of LPR as proxy |
| China surveyed urban unemployment | Not in OECD/BIS; NBS database 403 | NBS press-release parsing approval (§6.5) |
| China IP (value-added growth) | Not in OECD/BIS; NBS database 403 | NBS press-release parsing approval (§6.5) |
| China core CPI, PPI | Not in OECD/BIS flows used here | NBS press-release parsing approval |
| China daily 10y CGB / USD-CNY fixing | ChinaBond proprietary; CFETS licence | Licence; `BIS_USDCNY` (BIS daily average) is the permitted substitute |
| OECD terms page | 403 to client and web-fetch | **Resolved 2026-12-28:** read in a browser; reuse for any purpose with citation (see DATA_SOURCES.md) |
| IMF (IFS/SDMX) | Skipped (optional) | Only if a gap remains; check IMF terms first |

### Registration notes (for the maintainer)

- New `Source` values `eurostat`, `bis`, `oecd`, a `docs/data-sources.md` row each, and the attribution strings in
  the final report; scheduler windows: Eurostat 06:00 ET (releases 11:00 CET), BIS 10:00 ET, OECD 09:00 ET (daily
  is plenty; OECD refreshes irregularly and limits downloads).
- Suggested profiles: EA GDP `LEVEL_Q`, EA unemployment `RATE`, EA IP `LEVEL_M`; BIS policy `POLICY_RATE` (frequency
  `event`); BIS FX `FX_DAILY`; all y/y CPI and monthly long rates `RATIO`; UK GDP `LEVEL_Q`; UK IP `LEVEL_M`; UK
  unemployment `RATE`; China GDP growth `RATIO_Q`. Registering international series, or using them in assessments,
  needs a `METHODOLOGY_VERSION` bump (§6.7).

## v0.4 registration status and prerequisites (integrated 2026-12-20)

**Registered and loaded** (live store, 2026-12-20): Eurostat (3 series), BIS (11: policy rates GB/CN/JP plus CA/XM
cross-checks, USD FX for GBP/CNY plus JPY/CAD cross-checks, UK/China long CPI), OECD (9: UK GDP, CPI, core CPI,
unemployment, monthly long-term yield, IP; China GDP y/y, GDP q/q, CPI), Bank of Canada (4), Statistics Canada (5),
Bank of Japan (2), MOF Japan (2), e-Stat (7), ESRI (1). They feed `macro global` (methodology `global-comparison-v1`)
and the export's `international_assessment` records. They do **not** feed the US desk assessment rules.

**Not registered, deliberately:** `OECD_CN_IRLT`. The OECD doesn't name the original provider (likely ChinaBond,
proprietary), and it warns that third-party data may be restricted.

**Prerequisites the user would have to resolve (nothing done without approval):**

| Gap | Prerequisite | Status |
|---|---|---|
| UK daily gilts, 2y gilt, BoE series | bankofengland.co.uk returns HTTP 403 to our generic client | Unavailable; Bank Rate, sterling and the monthly 10y yield come from BIS/OECD |
| ONS direct data | ONS asks automated clients to put an organisation contact in the User-Agent | Not sent (personal contact details need approval) |
| OECD terms and rate limit | oecd.org returns 403 to our client | **Resolved 2026-12-28:** terms read in a browser. Limits are at the OECD's discretion |
| Japan e-Stat API (wider coverage) | Requires an account | Not registered; keyless file downloads only |
| METI IIP before 2018 | meti.go.jp returns 403 | IIP from e-Stat, 2020 base, from 2018-01 only |
| Canadian government bond yields | Bank of Canada publishes CanDeal data; reuse not authorized | Unavailable |
| China IP, unemployment, core CPI, PPI | NBS database returns 403; parsing press releases would need approval | Unavailable |
| China 7-day reverse repo, CFETS fixing, daily CGB yields | PBoC terms unverified; CFETS licence; ChinaBond proprietary | Unavailable; 1-year LPR (BIS) and BIS CNY daily average used, labelled |

**Comparability rules used in the global report.**
- Economies always appear in the order US, euro area, UK, Japan, Canada, China. There is no ranking and no composite score.
- Each concept has a note on definitional differences.
- FX changes are shown as currency appreciation against the USD; quotes per USD are inverted.
- Real policy rates use backward-looking headline inflation.
