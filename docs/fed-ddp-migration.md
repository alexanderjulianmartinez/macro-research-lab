# Fed Data Download Program (DDP) migration

Status as of **2026-12-18**. Scope: the nine registry series that use `Source.FED_DDP` (EFFR, FED_ASSETS,
RESERVES, TGA, ON_RRP, INDPRO, CONSUMER_CREDIT, SLOOS_CI, DELINQ_CONSUMER). FRED/ALFRED are **not**
acceptable replacements: their terms prohibit storing data without written consent (`docs/data-sources.md`).

## 1. The Board's notice

From the DDP landing page and every affected release page (read 2026-12-18):

> As announced on July 16, the Build Your Package function in the Data Download Program has been retired.
> On **March 31, 2027**, the preformatted data package feature in the Data Download Program (DDP) will be
> retired in preparation for the **July 1, 2027, DDP page removal**. Users can access data and expanded download
> options through the Federal Reserve Bank of St. Louis's Federal Reserve Economic Data (FRED). [...]
> The XML format is still available on Board statistical release pages for users who wish to manually download
> Board data from the Board's website.

From [Updates to the DDP](https://www.federalreserve.gov/data/data-download-fred-information.htm)
(November 12, 2026): "Historical data will remain available for download as XML files on Board statistical
release pages. Bookmarked URLs will no longer be operational once the functionality is removed on March 31,
2027."

From the [DDP retirement FAQ](https://www.federalreserve.gov/data/ddp-retirement-frequently-asked-questions.htm)
(last update November 12, 2026):

> Q: Will the current DDP URLs (e.g., `datadownload/Choose.aspx?rel=...` or
> `datadownload/Output.aspx?rel=...&filetype=zip`) continue to work?
> A: No. These URLs will no longer be operational once the functionality is removed on March 31, 2027. To
> continue accessing release data on the Board's site, use the XML file linked from the release landing page
> (for example, https://www.federalreserve.gov/releases/h41/data/FRB_h41_xml.zip for the H.4.1).

> Q: Will XML files for individual releases continue to be available after the BYP functionality is removed?
> A: Yes, the plan is to continue publishing XML files [...]. The XML files provide machine-readable access to
> historical time series data. Note that the XML files are overwritten as the release updates, so the XML always
> reflects the current/latest version of the release and all available data observations; archived versions
> from previous dates will not be available.

**Conclusion.** The Board names one non-FRED successor: the **release-page XML zip files**. No new Board data
API is announced. The XML files contain the same series identifiers as DDP and full history. Terms are the
Board [disclaimer](https://www.federalreserve.gov/disclaimer.htm): "Unless otherwise indicated, information
on Board's website is in the public domain and may be copied and distributed without permission. Please cite
to the Board as the source of the information." The site publishes no robots.txt. The notice says "manually
download", but the FAQ calls the files "machine-readable access", and nothing in the terms restricts automated
retrieval. We fetch each file at most once per run, with conditional GET.

## 2. Per-series status

| Key | DDP series | Replacement | Status | Concept |
|---|---|---|---|---|
| EFFR | H15 `RIFSPFF_N.D` | Board `releases/h15/data/FRB_h15_xml.zip`, same id | **Implemented** (`board_release.py`) | Identical |
| FED_ASSETS | H41 `RESPPA_N.WW` | Board `releases/h41/data/FRB_h41_xml.zip` | **Implemented** | Identical |
| RESERVES | H41 `RESH4R_N.WW` | same H.4.1 zip | **Implemented** | Identical |
| TGA | H41 `RESPPLLDT_N.WW` | same H.4.1 zip | **Implemented** | Identical |
| ON_RRP | H41 `RESPPLLRD_N.WW` | same H.4.1 zip | **Implemented** | Identical |
| INDPRO | G17 `IP.B50001.S` | Board `releases/g17/data/FRB_g17_xml.zip` | **Implemented** | Identical |
| CONSUMER_CREDIT | G19 `DTCTL.M` | Board `releases/g19/data/FRB_g19_xml.zip` | **Implemented** | Identical |
| SLOOS_CI | SLOOS `SUBLPDCILS_N.Q` | Board `releases/sloos/data/FRB_SLOOS_xml.zip` | **Implemented** | Identical |
| DELINQ_CONSUMER | CHGDEL `STFBQDC%STFBAILC_XEOP_MA.Q` | Board `releases/chargeoff/data/FRB_CHGDEL_xml.zip` | **Implemented** | Identical |

Optional sources, adapters written (new keys, because the concept differs):

| Proposed key | Source | Status | Relation to existing key |
|---|---|---|---|
| TGA_DAILY | Treasury Fiscal Data, Daily Treasury Statement, operating cash balance (`fiscaldata.py`) | **Implemented**, not registered | Daily TGA close. The H.4.1 TGA is the Wednesday level; values match on every Wednesday in the overlap |
| ON_RRP_DAILY | NY Fed Markets API, reverse repo operation results (`nyfed_markets.py`) | **Implemented**, not registered | Daily overnight RRP accepted. Not the same as the H.4.1 "RRP: others" level, which also includes term RRP |
| (EFFR from NY Fed) | NY Fed Markets API `rates/unsecured/effr` (`nyfed_markets.parse_effr`) | **Available, not recommended** for key EFFR | Same rate but business days only. H.15 is 7-day; see §4 |

No series is left without a permitted replacement.

## 3. Source details

### Board release XML (all nine series)
- **Endpoint:** `https://www.federalreserve.gov/releases/{h15,h41,g17,g19}/data/FRB_*_xml.zip`,
  `.../releases/sloos/data/FRB_SLOOS_xml.zip`, `.../releases/chargeoff/data/FRB_CHGDEL_xml.zip`. No auth.
  ETag and Last-Modified are served, so we use conditional GET.
- **Format:** SDMX-ML 1.0 compact. Each `<Series>` carries `SERIES_NAME` (the DDP id), `UNIT`, `UNIT_MULT` and
  `FREQ` (8 daily, 19 weekly, 129 monthly, 162 quarterly). Each `<Obs>` carries `OBS_STATUS` (A, or
  ND/NA/NC with value -9999) and `TIME_PERIOD`. Units and multipliers match DDP (`Currency`/`1000000` =
  millions of dollars for H.4.1 and G.19; `Percent:_Per_Year`; `Index:_2022_100`; `Percentage`). The adapter
  checks unit, multiplier and frequency on every fetch.
- **Periods:** monthly and quarterly observations are dated at period **end** in the XML (`2026-10-31`,
  `2026-12-31`). The adapter converts them to period **start**, which is the store's DDP convention.
  Weekly H.4.1 observations are Wednesday dates. H.15 daily observations include weekends and holidays.
- **Sizes (2026-12-18):** H.15 4.3 MB zip (71 MB XML, parses in about 2.5 s), H.4.1 9.1 MB (128 MB XML, about
  5 s), G.17 8.6 MB, G.19 0.6 MB, SLOOS 0.25 MB, CHGDEL 0.28 MB. The adapter streams the XML. G.17 repeats
  `IP.B50001.S` in three datasets; the adapter requires the copies to agree.
- **History:** EFFR from 1954-07-01, INDPRO from 1919-01, CONSUMER_CREDIT from 1943-01, SLOOS_CI from 1990Q2,
  DELINQ_CONSUMER from 1987Q1. H.4.1 series start 2002-12-18 in the XML, but the store holds them only from
  2021-12-22. The first XML fetch will add 992 earlier weeks per H.4.1 series as `backfill` rows.
- **Timing (Last-Modified seen):** H.15 Thu 2026-12-17 16:15 ET; H.4.1 16:30 ET Thursday; G.17 09:15 ET
  release day; G.19 15:00 ET; SLOOS and CHGDEL afternoon or evening of release day. Last-Modified is when the
  file was written, which can be later than the release time. Like the BEA adapter, we record it as
  `source_published_at` only when a run changes exactly one release file. Otherwise it stays unknown, and the
  per-file timestamps are kept in the run notes and in the archived extract header.
- **Vintages:** the files are overwritten in place, and the Board keeps no archive. Our vintages therefore come
  from archiving our own extract on every changed download (`data/raw/fed_board/`), the same as with DDP.

### NY Fed Markets API (EFFR, ON RRP operations)
- **Terms:** already verified in `docs/data-sources.md`: the NY Fed Terms of Use (2023-06-09) allow
  automated access, use and redistribution, with attribution. EFFR carries the reference-rate disclaimers.
- **EFFR:** `markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate=&endDate=` (full) or
  `/last/30.json`. Business days only, from 2000-07-03, percent. Published about 09:00 ET for the prior
  business day (H.15 posts the same rate about 16:15 ET). `revisionIndicator` is "r" on 35 dates.
- **ON RRP:** `markets.newyorkfed.org/api/rp/results/search.json?startDate=&endDate=&operationTypes=reverserepo`.
  (`/api/rp/reverserepo/all/results/search.json` returns HTTP 400. `/api/rp/reverserepo/all/results/last/N.json`
  works.) Operation-level JSON. ON_RRP_DAILY is the sum of `totalAmtAccepted` over `operationType = "Reverse Repo"`,
  `term = "Overnight"`, `auctionStatus = "Results"`, by settlement date, divided by 1e6 (millions of dollars).
  Results post about 13:15 ET the same day. Overnight RRPs go back to 2003 but are sparse before the ON RRP
  facility's daily fixed-rate operations began on 2013-09-23. Some days have more than one operation
  (18 days, e.g. 2024-10-16), and those are summed. Term RRPs, mostly at 2014–2015 quarter-ends, are excluded.

### Treasury Fiscal Data, Daily Treasury Statement (TGA daily)
- **Endpoint:** `api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance`.
  No key ("does not require a user account or registration for a token"). Paginated, up to 10,000 rows a page.
- **Terms:** API documentation, "License and Authorization": "The data is offered free, without restriction,
  and available to copy, adapt, redistribute, or otherwise use for non-commercial or commercial purposes." The
  About page says the same.
- **Concept:** closing balance of the Treasury General Account at the Fed, millions of dollars, DTS business
  days from 2005-10-03. The row label changes over time: "Federal Reserve Account" until 2021-09-30, "Treasury
  General Account (TGA)" from 2021-10-01, and "TGA Closing Balance" from 2022-04-18. From 2022-04-18 the value is
  in `open_today_bal` (the API's "Today" column) and `close_today_bal` is "null". The parser refuses the data if
  that layout changes. Tax and Loan Note balances held at commercial banks before 2008 are excluded. A DTS is
  posted about 16:00 ET the next business day, and the API gives no publication timestamp, so publication time
  stays unknown. There is no DTS on federal holidays.

## 4. Overlap comparison (live downloads 2026-12-18 vs snapshot of stored DDP data)

Method: read the snapshot (read-only) and take the latest value per period (max `observed_at`). Parse the live
downloads with the new adapters' parse functions and compare on overlapping periods. Script:
`/private/tmp/claude-501/s/153215939519/scratchpad/ddpmig/overlap.py`.

| Stored key | Replacement | Overlap n | Range | Max abs diff | Mismatches | Coverage notes |
|---|---|---|---|---|---|---|
| EFFR | Board H.15 XML | 26,467 | 1954-07-01..2026-12-16 | 0 | 0 | identical period set |
| FED_ASSETS | Board H.4.1 XML | 261 | 2021-12-22..2026-12-16 | 0 | 0 | XML adds 992 weeks from 2002-12-18 |
| RESERVES | Board H.4.1 XML | 261 | same | 0 | 0 | same |
| TGA | Board H.4.1 XML | 261 | same | 0 | 0 | same |
| ON_RRP | Board H.4.1 XML | 261 | same | 0 | 0 | same |
| INDPRO | Board G.17 XML | 1,295 | 1919-01..2026-11 | 0 | 0 | identical period set |
| CONSUMER_CREDIT | Board G.19 XML | 1,006 | 1943-01..2026-10 | 0 | 0 | identical |
| SLOOS_CI | Board SLOOS XML | 147 | 1990Q2..2026Q4 | 0 | 0 | identical |
| DELINQ_CONSUMER | Board CHGDEL XML | 159 | 1987Q1..2026Q3 | 0 | 0 | identical |
| EFFR | NY Fed EFFR API | 6,648 | 2000-07-03..2026-12-16 | 0.03 | 1 (2003-07-20: stored 0.99, NY Fed 1.02) | 19,819 stored periods absent from NY Fed: pre-2000 history and every weekend/holiday (H.15 carries the prior business day's rate). Since 2016-03-01: 2,712 overlap, 0 mismatches |
| ON_RRP (Wed level) | NY Fed ON RRP daily | 257 Wednesdays | 2021-12-22..2026-12-16 | 1.0 | 1 (2024-10-16: 272,071 vs 272,072, two operations summed, rounding) | 4 holiday Wednesdays have no operation (2024-06-19, 2024-12-25, 2025-01-01, 2026-11-11) |
| TGA (Wed level) | Treasury DTS TGA close | 257 Wednesdays | 2021-12-22..2026-12-16 | 0 | 0 | same 4 holiday Wednesdays have no DTS |

Findings:
- The Board XML reproduces every stored DDP value exactly, on identical period sets. Switching the nine keys
  to it creates **no revisions** in the store. The only effect is the H.4.1 backfill before 2021-12-22.
- The NY Fed EFFR is the same rate, but the API publishes business days only. Feeding it into key `EFFR`
  would stop the weekend and holiday observations that H.15 publishes, which changes the shape of the
  series. Keep `EFFR` on H.15. The NY Fed API is the better choice only if next-morning timeliness ever matters,
  and then it should get a separate key.
- DTS TGA and NY Fed ON RRP match the H.4.1 Wednesday levels to within rounding. They are good daily
  companions under new keys and should not replace the H.4.1 keys.

## 5. Required follow-ups and dates

1. **Before 2027-03-31** (DDP packages and URLs stop working): apply the registry, ingest and scheduler
   changes below, run `uv run macro refresh` once for the Board source, and confirm the run reports
   0 revisions. Expect the H.4.1 backfill.
2. Record the Board XML endpoints, plus Fiscal Data if TGA_DAILY is adopted, in `docs/data-sources.md`, and
   update `docs/operations.md` and `docs/release-calendar.md` (whose DDP notes say "points users to FRED").
   Regenerate `docs/indicators.md` source URLs.
3. After the switch, retire `sources/fed_ddp.py` and its test (`tests/test_v02.py::test_ddp_parse_*`).
   Remove `Source.FED_DDP` no later than **2027-07-01**. Stored runs keep the string `fed_ddp`.
4. Watch for Board XML layout changes. The Board has said it will keep publishing XML files, but has given no
   long-term guarantee. The adapter fails loudly on missing series, unit, multiplier or frequency changes,
   and on non-zip responses.
5. Optional: register TGA_DAILY and ON_RRP_DAILY. They are new indicators outside `LIQ_KEYS`, so assessment
   rules are unchanged and no `METHODOLOGY_VERSION` bump is needed. Using them in the liquidity assessment
   would require a bump.
6. Separate from the migration: the EFFR registry text says "Daily (business days)", but the stored H.15
   series is 7-day.

## 6. Proposed code changes (not applied)

`registry.py`:

```python
class Source(StrEnum):
    ...
    FED_BOARD = "fed_board"  # Board statistical-release XML files (H.15, H.4.1, G.17, G.19, SLOOS, CHGDEL)
    FISCALDATA = "fiscaldata"  # only if TGA_DAILY is adopted

SOURCE_NAMES[Source.FED_BOARD] = "Board of Governors of the Federal Reserve System (statistical release XML files)"
ATTRIBUTION[Source.FED_BOARD] = "Source: Board of Governors of the Federal Reserve System."
SOURCE_NAMES[Source.FISCALDATA] = "U.S. Department of the Treasury, Bureau of the Fiscal Service (Daily Treasury Statement)"
ATTRIBUTION[Source.FISCALDATA] = "Source: U.S. Department of the Treasury, Bureau of the Fiscal Service."
Source.NYFED name -> "Federal Reserve Bank of New York (Markets Data API)"  # no longer only reference rates
```

For all nine indicators, change `Source.FED_DDP` to `Source.FED_BOARD` and keep `source_series_id` unchanged
(`board_release.py` reads the same `REL:SERIES_ID` form). Replace `_DDP + "<REL>"` source URLs with the
release landing pages: H15 `https://www.federalreserve.gov/releases/h15/`, H41 `.../releases/h41/`, G17
`.../releases/g17/`, G19 `.../releases/g19/current/default.htm`, SLOOS `https://www.federalreserve.gov/data/sloos.htm`,
CHGDEL `https://www.federalreserve.gov/releases/chargeoff/`.

Optional new indicators (Desk.LIQUIDITY):

```python
(
    _i(
        "TGA_DAILY",
        "U.S. Treasury General Account, daily closing balance (DTS)",
        Desk.LIQUIDITY,
        Source.FISCALDATA,
        "DTS:operating_cash_balance:TGA_close",
        D,
        "Millions of dollars",
        NSA,
        Profile.WEEKLY_BALANCE,
        1,
        "https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/operating-cash-balance",
        release="Daily (business days), ~4:00pm ET next business day",
        notes="Treasury's statement, not the Fed balance sheet; equals the H.4.1 TGA on Wednesdays. No DTS on holidays.",
        meaning="Daily Treasury cash at the Fed; rises drain reserves.",
        research_questions=["How are reserves evolving as QT, the TGA and RRP shift?"],
    ),
)
(
    _i(
        "ON_RRP_DAILY",
        "Overnight reverse repo operations, total accepted (NY Fed)",
        Desk.LIQUIDITY,
        Source.NYFED,
        "RP:reverserepo:overnight:accepted",
        D,
        "Millions of dollars",
        NA,
        Profile.WEEKLY_BALANCE,
        0,
        "https://www.newyorkfed.org/markets/desk-operations/reverse-repo",
        release="Daily (business days), ~1:15pm ET same day",
        notes="Operation results dated by settlement; excludes term RRP and foreign official RRP; not the H.4.1 "
        "'RRP: others' balance (key ON_RRP), though equal on ordinary Wednesdays.",
        meaning="Daily cash placed at the ON RRP facility; excess liquidity buffer.",
        research_questions=["How are reserves evolving as QT, the TGA and RRP shift?"],
    ),
)
```

`ingest.py`:

```python
from macro_lab.sources import board_release, fiscaldata, nyfed_markets

FETCHERS[Source.FED_BOARD] = board_release.fetch  # replaces Source.FED_DDP: fed_ddp.fetch
FETCHERS[Source.FISCALDATA] = fiscaldata.fetch  # if adopted
FETCHERS[Source.NYFED] = _nyfed  # only if ON_RRP_DAILY is adopted


def _nyfed(store, backfill):
    res = nyfed.fetch(store, backfill)  # SOFR
    try:
        extra = nyfed_markets.fetch(
            store, backfill
        )  # ON_RRP_DAILY (and EFFR only if ever registered under NYFED)
    except SourceError as e:
        res.errors.append(f"markets: {e}")
        return res
    res.observations += extra.observations
    res.raw_paths += extra.raw_paths
    res.notes += extra.notes
    return res
```

`scheduler.py`: replace `Source.FED_DDP: dtime(16, 45)` with `Source.FED_BOARD: dtime(16, 45)`. Every Source
needs a `DAILY_WINDOW` entry or `plan()` raises KeyError. Better still, treat FED_BOARD like BEA, with a
conditional GET every run, since unchanged files cost a 304 and G.17 at 09:15 and G.19 at 15:00 ET then
arrive without waiting for the 16:45 window. If adopted, add `Source.FISCALDATA: dtime(16, 30)`.
`sources/schedules.py`: map `"h41"`, `"g17"` and `"g19"` to `"fed_board"`.
