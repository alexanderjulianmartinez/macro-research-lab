# Historical vintages: licensing and feasibility

Evaluated **2026-12-17**. Scope: getting archived historical vintages (real-time data) for the BLS series
(CPI, payrolls, unemployment rate) and BEA series (real GDP, core PCE price index) that the repo already
ingests. Intended use: local persistent storage (DuckDB, append-only, raw payload archive), personal
research and backtesting, processing by deterministic code and by LLM summarisation. No redistribution
and no commercial use.

Tags: **[V]** = verified on the cited page on 2026-12-17. **[I]** = inferred by me, not stated by the
source. None of this is legal advice.

## Summary and recommendation

| Source | Persistence | Historical research | AI processing (LLM summarisation) | Verdict |
|---|---|---|---|---|
| **ALFRED / FRED API** | **Prohibited without the Bank's prior written consent** [V] | Permitted for personal use if the data is not stored [V] | **Ambiguous** [I] | **Do not implement** without written consent from St. Louis Fed and the owner's approval |
| **BEA Data Archive** (`apps.bea.gov/histdata`) | Permitted: public domain [V] | Permitted: "provided for research only" [V] | No restriction found [V] | **Recommended** for real GDP (A191RX) and core PCE prices (DPCCRG) |
| **BLS** (CES vintage files, CPI) | Permitted: public domain [V] | Permitted [V] | No restriction found [V] | **Recommended** for PAYEMS. CPI NSA needs no vintages. UNRATE is a gap |
| **Philadelphia Fed RTDSM** | Not addressed [V] | Permitted: "informational, educational, and research purposes only" [V] | Not addressed [V] | **Mildly ambiguous**. Use only for validation, and only with the owner's approval |

**Recommendation.** Do not ingest from ALFRED. Build vintages from the agencies' own archives instead:
BEA histdata for GDP and PCE, and BLS CES vintage files for payrolls. CPI NSA is final when issued, so the
latest NSA value is also the as-first-published value. The unemployment rate has no direct vintage file;
that gap stays open. RTDSM is a useful cross-check, but it needs the owner's approval first because its
terms do not address storage or AI processing.

## ALFRED / FRED terms

Sources:
- Legal page: <https://fred.stlouisfed.org/legal/>. It contains the FAQ, the summarized terms and the full
  terms, with API terms at `#api`. The page shows no "last updated" date, and it says "The Bank reserves the
  right to update, modify or change the Terms of Use from time to time without notice." [V]
- API terms page: <https://fred.stlouisfed.org/docs/api/terms_of_use.html> [V]
- Rate limits: <https://fred.stlouisfed.org/docs/api/fred/errors.html> [V]

**How I read the pages.** `curl` to `*.stlouisfed.org` failed: HTTP/2 stream errors, then timeouts. I read
all three pages through a web fetcher that returns short quotes (no more than about 125 characters). The
quotes below were returned as verbatim excerpts. Where a clause spans several excerpts, I joined them.
Re-read the clauses in a browser before relying on the exact wording.

**Scope.** The terms cover ALFRED: "These terms of use apply to all of the “FRED® Services,” which include
but are not limited to FRED®, ALFRED®, GeoFRED®, … the FRED® API, …" [V]. ALFRED pages have no separate
terms; the footer links to the same legal page [V, `alfred.stlouisfed.org/series?seid=PCEPILFE`].

"FRED® Content" means "All content on and available through the FRED® Services, including … information,
data, charts, … compilations, … and their selection and arrangement, …". It is "the proprietary
intellectual property of the Bank, its users or its licensors, with all rights reserved." [V] Nothing on the
page says public-domain data is exempt from the prohibitions [V].

**(a) Storage, caching and persistence**
- Full terms, Prohibitions. Lead-in: "You may not, without the Bank's prior written consent:". Item (p):
  "Store, cache, or archive any portion of the FRED® Services or FRED® Content; provide any stored, cached,
  or archived portion of the FRED® Services or FRED® Content to any third party; or incorporate any FRED®
  Content in any database, compilation, archive, cache, or other medium." [V]
- API Prohibitions (lead-in "You may not:"), item (l): "Use the FRED® API in connection with storing,
  caching, or archiving any portion of the FRED® Services or FRED® Content; … or incorporating any FRED®
  Content in any database, compilation, archive, cache, or other medium." [V]
- The general license is narrower. It allows you "to download or print a copy of any portion of the FRED®
  Content to which you have properly gained access solely for your personal, non-commercial use, provided
  that you keep all copyright or other proprietary notices intact." [V]
- FAQ: "Don't do any data mining, scraping or extraction of FRED data." [V]

**(b) Third-party rights, and how a series shows them**
- "Copyright status can be found directly beneath each graph and map on FRED, and the notes below the graph
  and map provide more information." [V] Also: "Copyrighted series contain the word 'Copyright' in their
  notes." [V, both pages]
- There are three labels [V]:
  - "Copyrighted: Pre-approval required": "These series are under copyright by a third party."
  - "Copyrighted: Citation required"
  - "Public Domain: Citation requested": "These series may be under copyright or in the public domain and
    may be used without permission, provided you do not engage in any prohibited use."
- "BEFORE USING DATA SERIES OWNED BY THIRD PARTIES FOR ANYTHING OTHER THAN YOUR OWN PERSONAL USE, YOU MUST
  CONTACT THE DATA OWNER TO OBTAIN PERMISSION." [V]
- The series pages for CPIAUCSL, PAYEMS, GDPC1 and PCEPILFE carry the tag **"Public Domain: Citation
  Requested"**, and their notes do not contain "Copyright" [V]. Each page's text also contains the generic
  line "Data in this graph are copyrighted. Please review the copyright information in the series notes
  before sharing." [V] I expect this is a template element that the extracted page text shows whether or not
  it applies [I]. I did not verify that.
- In the API, rights appear as a tag. The `fred/series/tags` endpoint returns tags, but its documentation
  does not define a rights `group_id` [V]. Calling it needs an API key, which I did not use.

**(c) AI, machine learning and automated processing**
- Summarized terms, "You may NOT…": "Use the FRED® Services or FRED® Content in connection with the
  development or training of any software program or system or machine learning, including, but not limited
  to, large language models, deep learning, generative artificial intelligence, or any other program or
  process commonly known as artificial intelligence." [V]
- API Prohibitions, item (k), says the same for "Use the FRED® API to access …" [V]
- Full terms, item (g), bars "scripts, spiders, scrapers, bots, or any manual or automatic technology … in
  any manner that is excessive, disruptive, or adversely impacts the stability, performance, or availability
  of the FRED® Services." [V]

**(d) API key and rate limits**
- "In order to use the FRED® API, you must have register for an API Key." [V; the typo is FRED's]
- "Up to 120 requests per minute are allowed before being served a 429 error code." [V, errors page]
- The Bank "may impose or adjust the limit on the amount of bandwidth you may use or the number of
  transactions … at any time, at the Bank's discretion." [V]

**(e) Attribution**
- Data: "please cite the source of the data and note that it was accessed via FRED" [V]
- API applications: "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve
  Bank of St. Louis." [V]

**Verdicts for ALFRED vintages of CPIAUCSL, PAYEMS, UNRATE, GDPC1 and PCEPILFE**
- **Persistence: prohibited without written consent** [V wording, I application]. Our DuckDB store and
  `data/raw/` payload archive match "incorporate any FRED® Content in any database, compilation, archive"
  exactly. The "Public Domain" label does not lift the prohibitions; it explicitly says "provided you do not
  engage in any prohibited use".
  - The underlying numbers are public domain at BLS and BEA. That does not override FRED's terms of service,
    which govern use of the FRED Services [I]. The "selection and arrangement" of ALFRED's vintage
    compilation is claimed as FRED Content [V].
  - The personal-use "download … a copy" license creates some tension [I]: a single downloaded spreadsheet
    is arguably allowed. Systematic API ingestion into a database is not.
- **Historical research without storage: permitted** for personal, non-commercial use [V]. Our architecture
  does not support that mode, and API item (l) also covers use "in connection with storing".
- **AI processing: ambiguous** [I]. LLM summarisation is inference, not training, so the "training" prong
  arguably does not apply. But "in connection with the development … of any software program or system"
  is broad enough to cover building this pipeline and its tests on FRED data.

**Open questions that need the owner's approval (do not implement until they are resolved)**
1. Ask St. Louis Fed (FRED help) for **written consent** to store ALFRED vintages locally, for personal,
   non-commercial research and backtesting with no redistribution. Prohibition (p) explicitly allows
   consent. This is the only clean way to use ALFRED.
2. Should one-off, non-persisted ALFRED lookups be allowed to validate our BEA/BLS-derived vintages, for
   example a manual check in the browser? I consider this low risk, but it is still a use of FRED Content.
3. Does LLM summarisation of FRED-derived data count as use "in connection with the development … of any
   software program or system"? Only St. Louis Fed can settle this.

## BEA Data Archive (`apps.bea.gov/histdata`)

**Terms.** "Unless stated otherwise, the information posted on the BEA web site is in the public domain and
may be used or reproduced without specific permission. A citation such as "Source: U.S. Bureau of Economic
Analysis" would be appreciated." [V, <https://www.bea.gov/help/faq/145>] The archive itself says "Please
note that this archive is provided for research only" and that its estimates "may not reflect the most
recent revision for a particular period." [V, histdata JSON description]

**Structure** [V, inspected 2026-12-17]
- The index page is a JavaScript app. It is backed by unauthenticated JSON endpoints under
  `https://apps.bea.gov/histdata/core/data/`:
  - `Fea_DisplayChildrenC/?HistMainId=7&getDirs=true&getFiles=false` lists every NIPA release folder
    (`HistMainId=7` is "National Accounts (NIPA)").
  - The same endpoint with `&thePath=<folder>&getFiles=true` lists that release's files.
- Folder pattern: `GDP_and_PI\<year>\<Qn>\<Estimate>_<Month-DD-YYYY>`, for example
  `2026\Q3\Second_November-25-2026`. Estimate names changed over time:
  - `1. Advance` / `2. Preliminary` / `3. Final` until 2009 Q1
  - `Advance` / `Second` / `Third` after that
  - `Initial` / `Updated` during the 2025 shutdown
- Files are served at
  `https://apps.bea.gov/HistData/Files/Releases/GDP_and_PI/<year>/<Qn>/<folder>/Section{1..8}all_xls.xlsx`.
  Underlying-detail tables are in `UND/`.
  - **Format.** `.xls` (BIFF) runs from 2002 through 2017. In 2010–2017 each section is split into
    `SectionNall_xls.xls` (recent data) and `SectionNALL_Hist.xls` (early history). Releases from 2018 Q1
    onward are single `.xlsx` workbooks of about 4–5 MB each. They are not zip/CSV.
  - **Sheets.** There is one sheet per table and frequency, for example `T10106-Q`, `T20804-M` and
    `T20806-M`. Each sheet has a title, units, the data range, **"Data published <date>"**, then rows of
    `Line | description | series code | values…`. Series codes match our flat-file codes: `A191RX` is line 1
    of T10106; `DPCCRG` is line 25 of T20804-M ("PCE excluding food and energy").
- **Coverage.** There are **328 release folders**, from 2002 Q2 "Final" (27 Sep 2002) to 2026 Q3 "Second"
  (25 Nov 2026), about 12 per year.
  - Each recent `.xlsx` holds full history: T10106-Q from 1947Q1 and T20804-M from 1959M01.
  - Older files are truncated. The 2009 Section 2 file has monthly data only from 1995.
  - Releases before December 2003 use the old NIPA table numbering (for example "Table 2.3. Real Personal
    Consumption Expenditures…"). In the 2002 file I found no "excluding food and energy" row.
- **Vintage date caveat.** The folder date is **not always the GDP release date**. In
  `2024\Q1\Advance_April-26-2024`, T10106 says "Data published April 25, 2024" (the GDP release), while
  T20804-M says "Data published April 26, 2024" (Personal Income and Outlays) [V].
  - The vintage date must therefore come from each sheet's "Data published" line, not the folder name.
  - Each archive appears to be taken after the following PIO release [I]. If so, it captures roughly one
    monthly PCE vintage per month, but I have not verified that no PIO vintage is skipped.

**Effort estimate** [I]
- About 2–3 days for A191RX and DPCCRG from December 2003 onward:
  - crawler on the two JSON endpoints, with polite rate limiting and conditional caching
  - downloads of Section 1 and 2 only (about 600 files, about 1.5–2.5 GB raw; keep SHA-256 and extracted
    rows, per the existing raw-archive practice)
  - sheet locator by table ID and series code
  - parsing of "Data published"
  - provenance kind `archived_vintage`
- Two new parser dependencies: `openpyxl` (.xlsx) and `xlrd` (.xls). Both are permissively licensed.
- Add 1–2 days to handle the `_Hist` splits and to validate against first-release values.
- Releases before December 2003 need manual table mapping. Defer them, or skip DPCCRG there if the row is
  absent.

**Recommendation:** implement first. The source is public domain and direct, and the terms clearly fit our use.

## Philadelphia Fed RTDSM

- Page: <https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/real-time-data-set-for-macroeconomists>.
  It is updated monthly; the series pages are dated 27 Nov ’26 [V].
- Each variable has an `.xlsx` with one column per vintage. The `ROUTPUT` (real GDP) monthly-vintage file has
  vintages from 1965:M11, with column headers like `ROUTPUT65M11` [V].
- `PCONX` (core PCE prices) has monthly vintages from 1996:M2 but **quarterly observations**, and "Base period
  varies across vintages" [V]. It also covers `PCPI` (CPI), `EMPLOY` (payrolls) and `RUC` (unemployment
  rate) [V].
- Vintages are labelled by month only, not by release date. My understanding is that the RTDSM convention is
  data as of mid-month [I, not checked].
- **Terms** [V, <https://www.philadelphiafed.org/about-us/privacy-notice>, "Last Update: 4/1/26"]: "The content
  provided on this website may be used for informational, educational, and research purposes only. Some of
  the content on this website may be copyrighted. Permission to use such copyrighted material must be
  obtained from the owner." The terms do not mention storage, automated access or AI.
  - **Verdict:** research use is permitted [V]. Persistence and AI processing are **not addressed**, so they
    are mildly ambiguous [I].
  - It is useful mainly as an **independent validation set**, and for the unemployment-rate vintages (`RUC`)
    that BLS does not publish directly. Owner approval is needed before ingesting it.

## BLS

- **Terms:** "everything that we publish, both in hard copy and electronically, is in the public domain";
  BLS asks to be cited [V, <https://www.bls.gov/opub/copyright-information.htm>].
- **CPI.** Unadjusted indexes "are final when issued"; the only exception is error corrections [V,
  <https://www.bls.gov/cpi/questions-and-answers.htm>].
  - Seasonally adjusted (SA) indexes are revised each February "for the previous 5 years" [V,
    <https://www.bls.gov/cpi/seasonal-adjustment/>].
  - Archived revised SA indexes and factors exist from 2008 [V,
    <https://www.bls.gov/cpi/tables/seasonal-adjustment/home.htm>]. They are in TXT for 2008–2013 and XLSX
    from 2014 onward, in overlapping 5-year windows. They give SA vintages at annual-revision granularity.
  - The current NSA series already serves as point-in-time data [I].
- **CES (payrolls).**
  - BLS publishes **CES vintage files** [V, <https://www.bls.gov/web/empsit/cesvininfo.htm>,
    <https://www.bls.gov/web/empsit/cesvindata.htm>]: `cesvin00.xlsx` covers total nonfarm, seasonally
    adjusted. Each row is an Employment Situation release and each column a reference month.
  - Values are available "since the first preliminary estimates for May 2003". Both levels and
    over-the-month changes are included.
  - The 1st/2nd/3rd-estimate revision tables cover 1979 onward, in HTML only [V,
    <https://www.bls.gov/web/empsit/cesnaicsrev.htm>].
  - **This is a direct, public-domain source for PAYEMS vintages**, and it needs no `api.bls.gov` calls.
- **Unemployment rate (CPS).** I found no BLS vintage file [I, not searched exhaustively]. SA values are
  revised each January for 5 years [I]. The options are reconstructing from archived Employment Situation
  releases, which is laborious, or RTDSM `RUC`, which needs approval.

## Recommended implementation order

1. **BEA histdata → A191RX and DPCCRG vintages from December 2003.** Use the `.xlsx` releases first
   (2018 onward), then the `.xls` releases (2004–2017). Take the vintage date from each sheet's "Data
   published" line. Record the source and terms in `docs/data-sources.md`.
2. **BLS CES vintage file (`cesvin00.xlsx`) → PAYEMS vintages from May 2003.**
3. **CPI:** treat NSA as final when issued. Optionally add SA vintages from the archived revised-SA files
   (2008 onward).
4. **Owner decisions:**
   - approve or reject RTDSM for validation and for `RUC`
   - decide whether to request written consent from St. Louis Fed for ALFRED
   - until both are approved, **no ALFRED or RTDSM ingestion**
5. Pre-December-2003 BEA vintages and UNRATE vintages: defer them, and record them as known gaps.

## Implementation (v0.3)

Source adapter `src/macro_lab/sources/bea_archive.py` (list, download, parse) and module
`src/macro_lab/vintages.py` (tables, loader, derived views). Tests: `tests/test_vintages.py` (synthetic
workbooks built in the test; no network). Parsers: `openpyxl` (.xlsx, 2018 onward) and `xlrd` (.xls,
2003-2017).

**Series.** Located by series code inside the expected table; if the preferred table lacks the code, any
other sheet of the same frequency containing it is used and the sheet is flagged `fallback_sheet`.
Legacy codes with a one-digit suffix (`A191RX1`, `DPCCRG3`, used before the 2013 comprehensive update) are
matched and flagged `legacy_code`; the printed code is kept in `source_series_code`.

| series_key | Code | Table (preferred sheet) |
|---|---|---|
| GDP | A191RX | 1.1.6 quarterly (`T10106-Q` / `10106 Qtr`) |
| GDP_GROWTH_SAAR_PUBLISHED | A191RL | 1.1.1 line 1 quarterly: published % change, SAAR (vintage-only key, not in the registry) |
| GDP_NOMINAL | A191RC | 1.1.5 quarterly |
| PCE_REAL | DPCERX | 2.8.6 monthly (`T20806-M`) |
| DPI_REAL | A067RX | 2.6 monthly line 37 (`T20600-M`) |
| PCE_CORE | DPCCRG | 2.8.4 monthly line 25 (`T20804-M`) |
| PCE_PRICE | DPCERG | 2.8.4 monthly line 1 |
| SAVING_RATE | A072RC | 2.6 monthly line 35 |

**Tables** (created by `vintages.ensure_schema`, separate from `observations`, which is not touched):
- `release_vintages`: one row per (series_key, period, vintage_id), the value as printed. `vintage_id` is
  `<published_date>@<archive folder>` (`unknown-date@...` if the sheet has no date line). Non-numeric cells
  (`.....`, `---`) are stored as `raw_value` with NULL `value`. Append-only: a re-parse that disagrees with a
  stored row is counted as a conflict in `release_vintage_files.detail`, never written.
- `release_vintage_sheets`: per file x series extraction log with the sheet's verbatim title, units line,
  "Data published" line, "File created" line, period range and flags.
- `release_vintage_files`: per downloaded workbook: URL, SHA-256 of the full file, size, status, rows
  inserted, conflicts, path of the gzip CSV of extracted cells under `data/raw/bea_archive/`.
- `release_vintage_folders`: stored file listing of each release folder (archived folders are static, so
  re-runs do not re-list them unless `refresh_listing=True`).

**Dates.** `published_date` is parsed only from the sheet's own "Data published <date>" line. The folder
date (`folder_date` in the adapter) is never used as a publication date: monthly tables in a GDP folder
usually carry the Personal Income and Outlays date (e.g. folder `Advance_July-27-2012`, T20804 "published
July 31, 2012"). Sheets without a parseable line get NULL and a `published_date_missing`/`_unparsed` flag
and are excluded from the views below (`vintages.undated_sheets`).

**Derived views** (`macro_lab.vintages`):
- `releases(store, key, period=None)`: one row per distinct publication date per period, with
  `release_number`. Copies of the same publication in several folders collapse to one (`n_folders`;
  `values_disagree` flags any differing copy).
- `release_table(store, key)`: per period, first/second/third/latest archived value and dates.
  `complete_history` is True only for periods later than the last period of the series' earliest stored
  vintage; otherwise "first" means first *archived*, not first published.
- `as_published_on(store, key, date)`: the whole latest release published on or before the date. Periods
  absent from that release stay absent; nothing is filled from older releases.
- `summary(store)`: rows, publications, folders, vintage and period ranges per series.

**Loading.** `vintages.load_archive(store, since_year=2018, until_year=None, series=None,
include_hist=False, keep_files=False)` or the CLI-ready `vintages.cli_load(...)`, which returns a printable
summary. At least 1.2 s between requests; generic `config.USER_AGENT`. Files already parsed OK are skipped
on re-runs without downloading. By default only extracted cells are archived (each workbook is 3-9 MB);
`keep_files=True` keeps full workbooks under `data/raw/bea_archive/`. `include_hist=True` also reads the
2010-2017 `SectionNALL_Hist.xls` files (early history; they overlap the main files in 1969 and overlapping cells must be equal, otherwise they are counted as conflicts and not written).

**Caveats.**
- Units and bases are as printed. Dollar levels are billions through September 2017 and millions from the
  October 27, 2017 files on. Reference years for chained dollars and price indexes: 2000 until June 2009,
  2005 from July 2009, 2009 from July 2013, 2012 from July 2018, 2017 from September 2023. Do not compare
  levels across a rebasing; use `GDP_GROWTH_SAAR_PUBLISHED` or within-vintage growth.
- The archive has one folder per GDP release (about 12 a year; 291 folders from September 2002 through
  November 2026). Monthly series are captured only as of each GDP folder. A PIO vintage superseded before
  the next folder is missing, so monthly release numbers count *archived* publications.
- There are gaps between consecutive publications longer than 40 days around the 2013, 2018-19 and 2025
  shutdowns, and at some year-end and January releases. Folders `2014\q3\...` use a lower-case `q`; the
  parser accepts it.
- 2010-2017 `_Hist` workbooks carry the "Data published" date of their last update (for example July 27,
  2012 in 12 consecutive folders). Their rows keep that older date, so `releases()` correctly counts them
  as one publication. `as_published_on()` returns the folder's whole snapshot, so it includes those rows.
- Section 2 coverage follows the files:
  - The monthly 2.6 sheet (DPI_REAL, SAVING_RATE) exists from the January 2004 folder. It is missing in 6
    folders between 2004 and 2008.
  - The monthly 2.8.4 and 2.8.6 sheets (PCE_CORE, PCE_PRICE, PCE_REAL) exist only from August 2009.
  - Monthly real PCE starts in 1995 (2009-2017 files), 1999 (2018 files) or 2007 (current files).
- Annual and comprehensive updates appear as ordinary later releases, usually in the July-September folders.
- The 15 folders before December 2003 use the old table numbering. None of the series is found there, so
  they contribute no rows.
- Two 2008 Q1 releases appear in two folders each (`2. Preliminary` / `3. Preliminary`, `2. Final` /
  `3. Final`). In the views each pair collapses to one publication. The copies' values agree.
