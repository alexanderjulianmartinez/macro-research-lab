# Data sources, terms and attribution

**Terms reviewed: 2026-12-28.** Access details were first verified 2026-12-17 to 2026-12-19; see
[docs/data-sources.md](docs/data-sources.md) for endpoints and limits. Terms change, so recheck them before relying
on this page.

**The software license does not cover the data.**
- This repository contains no data snapshots.
- When you run `macro refresh`, your machine downloads data directly from each publisher. Each publisher's terms
  then apply to you.
- Where this page says something is permitted, that is the author's reading of the publisher's terms, not legal
  advice.

## Summary

Legend:
- **PD**: U.S. federal public domain.
- **Yes w/ attr.**: permitted with the attribution below.
- **Unclear**: the terms conflict or are ambiguous.
- **No**: needs written permission.

None of the publishers' terms mention AI or machine-learning processing, except FRED, which is excluded.

| Source | Adapter | Key? | Limits | Store locally | Redistribute raw | Publish derived results/charts | Commercial | Terms |
|---|---|---|---|---|---|---|---|---|
| BLS Public Data API | `bls` | Optional | v1 25 queries/day; v2 500/day with a free key | Yes (PD) | Yes w/ attr. | Yes w/ attr. + BLS disclaimer | Yes | [ToS](https://www.bls.gov/developers/termsOfService.htm) |
| BEA NIPA files | `bea` | No | ~35 MB files, conditional GET | Yes (PD) | Yes w/ attr. | Yes w/ attr. | Yes | [FAQ](https://www.bea.gov/help/faq/145) |
| BEA Data Archive (vintages) | `bea_archive` | No | ≥1.2 s between requests (self-imposed) | Yes | Unclear: PD, labelled "provided for research only". Not redistributed here | Yes w/ attr. | Unclear | [FAQ](https://www.bea.gov/help/faq/145) |
| U.S. Treasury yield curves | `treasury` | No | none stated | Yes (PD) | Yes | Yes | Yes | [Site policies](https://home.treasury.gov/subfooter/site-policies-and-notices) |
| Federal Reserve Board (H.15, H.4.1, G.17, G.19, H.8, SLOOS, charge-offs, Z.1, DSR, DFA, FOMC history) | `fed`, `fed_board`, `fed_board_h8`, `fed_z1`, `fed_dsr`, `fed_dfa` | No | conditional GET | Yes | Yes w/ attr. | Yes w/ attr. | Yes | [Disclaimer](https://www.federalreserve.gov/disclaimer.htm) |
| Fed Board staff research: GZ spread / EBP, Kim–Wright | `fed_board_ebp`, `fed_board_kw` | No | small files | Yes | Yes w/ attr. | Yes w/ attr., labelled "staff research product / model estimate" | Yes | [Disclaimer](https://www.federalreserve.gov/disclaimer.htm) |
| NY Fed: SOFR, ACM term premia | `nyfed`, `nyfed_acm` | No | ACM ~10 MB, at most daily | Yes | Yes w/ NY Fed notice | Yes w/ notice; label modifications as ours | Yes | [Terms of Use](https://www.newyorkfed.org/privacy/termsofuse) |
| OFR Financial Stress Index | `ofr` | No | none stated | Yes (PD) | Yes w/ credit | Yes w/ credit | Yes | [Legal notices](https://www.financialresearch.gov/legal-notices/) |
| U.S. Department of Labor (ETA 539 claims) | `dol` | No | none stated | Yes (PD) | Yes | Yes (no implied endorsement) | Yes | [Copyright](https://www.dol.gov/general/aboutdol/copyright) |
| U.S. Census Bureau (MARTS, RESCONST files) | `census` | No | few-MB zips | Yes (PD) | Yes w/ attr. | Yes w/ attr. | Yes | [Citation policy](https://www.census.gov/about/policies/citation.html) |
| **Freddie Mac PMMS** | `freddie` (**opt-in**) | No | — | **Unclear** | **No** | **Unclear** | No | [Site terms](https://www.freddiemac.com/terms), [PMMS](https://www.freddiemac.com/pmms) |
| ECB Data Portal | `ecb` | No | none stated | Yes | Yes w/ attr., verbatim | Yes w/ attr., modifications stated | Yes | [Disclaimer](https://www.ecb.europa.eu/services/disclaimer/html/index.en.html), [reuse policy](https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html) |
| Eurostat | `eurostat` | No | none stated | Yes | Yes (CC BY 4.0) | Yes w/ attr., changes indicated | Yes | [Copyright](https://ec.europa.eu/eurostat/web/main/help/copyright-notice) |
| BIS Data Portal | `bis` | No | use the newest API version | Yes | Yes w/ attr. | Yes w/ attr. | Yes, without charging users for it | [Legal](https://data.bis.org/help/legal) |
| OECD Data Explorer | `oecd` | No | set by the OECD and may change; ~60 downloads/hour reported; 5 requests/run, 4 s apart | Yes | Yes w/ OECD citation, any purpose (unless the dataset states extra restrictions) | Yes w/ citation; pass the acknowledgment requirement on to sub-licensees | Yes | [Terms](https://www.oecd.org/en/about/terms-conditions.html) (read in a browser 2026-12-28; the site blocks automated clients) |
| Bank of Canada Valet | `boc` | No | don't circumvent limits | Yes | Yes w/ attr. | Yes w/ attr.; FX for statistical/analytical use | Yes | [Terms](https://www.bankofcanada.ca/terms/) |
| Statistics Canada WDS | `statcan` | No | 25 requests/s/IP | Yes | Yes (Open Licence) | Yes ("Adapted from…") | Yes | [Open Licence](https://www.statcan.gc.ca/en/reference/licence) |
| **Bank of Japan** Time-Series API | `boj` | No | no excessive frequency | Silent | Non-commercial w/ credit | Yes w/ credit; see note | **No** without permission | [Copyright](https://www.boj.or.jp/en/about/copyright.htm), [API notice](https://www.stat-search.boj.or.jp/info/api_notice_en.pdf) |
| Ministry of Finance Japan (JGB yields) | `mof_japan` | No | none stated | Yes | Yes (PDL 1.0) | Yes w/ attr. | Yes | [Notice](https://www.mof.go.jp/english/about_mof/notice/index.html) |
| e-Stat (CPI, LFS, IIP files) | `estat` | No | none stated | Yes | Yes w/ attr. | Yes w/ attr., edits indicated | Yes | [Terms](https://www.e-stat.go.jp/en/terms-of-use) |
| Cabinet Office ESRI (GDP) | `esri` | No | none stated | Yes | Yes w/ attr. | Yes w/ attr., edits indicated | Yes | [Terms](https://www.cao.go.jp/en/notice-e.html) |

### Notes on restricted sources

**Freddie Mac PMMS (disabled by default).** The documents conflict:
- The PMMS page allows use "with proper attribution" and prohibits alteration.
- The site Terms of Use (updated 2026-09-11) prohibit automated retrieval, caching and archiving "except to the
  extent expressly authorized in writing". They also prohibit redistributing or publishing "Data" without a written
  licence.
- A separate Content Use Policy licenses publishing PMMS data on a website.

The adapter therefore runs only if you set `MACRO_ENABLE_FREDDIE_PMMS=1` after reading the terms yourself. Tests
use synthetic values only. No PMMS values appear in this repository.

**Bank of Japan.**
- Copying for commercial purposes and altering content need the Bank's prior permission.
- The API notice asks anyone who "releases a service which uses the API" to notify the Bank's Research and
  Statistics Department by email and to display this credit:
  > This service uses the API provided by the "Bank of Japan Time-Series Data Search." The Bank of Japan does not
  > guarantee the content of the service.
- Transforms such as changes and averages are this software's calculations, not BoJ data.

**OECD.** The Terms and Conditions were read in a browser on 2026-12-28, because oecd.org refuses automated clients.
- Data may be extracted, downloaded, copied, adapted, distributed and embedded "for any purpose, even for
  commercial use", **except where additional restrictions apply**. Some datasets include third-party data with
  their own conditions; check the dataset's metadata.
- Credit is required, using the dataset's own citation or this format:
  `OECD (year), (dataset name), (data source) DOI or URL (accessed on (date))`.
- When you share or license work created with the data, include the same acknowledgment requirement in any
  sub-licence, and require further sub-licensees to do the same.
- The APIs are provided as-is. The OECD may change query sizes and rate limits, suspend access, or block IP addresses
  that strain its infrastructure, and expects clients to use the latest API version. Do not modify, redistribute or
  reverse-engineer the APIs themselves; calling them is fine. Registration is voluntary, and this project does not
  register.

**ECB.**
- The disclaimer allows reuse with the source cited and modifications stated.
- The ESCB statistics reuse policy says statistics must not be modified. Raw values are stored verbatim; every
  derived figure is this software's own calculation.
- Reference exchange rates are "for information purposes only".

**BEA Data Archive.** The archive is public domain unless otherwise noted. "Provided for research only" reads as a
notice that the estimates are superseded, not as a licence restriction. Even so, archive files and bulk vintage
extracts are not redistributed here; each user's installation downloads them.

## Not used, and why

| Source | Reason |
|---|---|
| FRED / ALFRED (St. Louis Fed) | Terms prohibit storing, caching or archiving data without written consent, and prohibit use in developing or training machine-learning models. |
| Philadelphia Fed Real-Time Data Set | Use limited to "informational, educational, and research purposes"; storage terms unresolved. |
| ICE BofA corporate spreads (also via FRED) | Licensed; reproduction needs ICE's written permission. The Board's GZ spread / EBP is the only credit measure here and is not a substitute for rating-bucket spreads. |
| NY Fed Household Debt and Credit | Built on Equifax data (third-party content). |
| Bank of England, ONS | bankofengland.co.uk refuses automated clients; ONS asks for an organisational contact in the User-Agent. UK data comes from BIS and OECD. |
| China NBS, PBoC, CFETS, ChinaBond | Blocked, unverified terms, or licensed. China coverage: GDP, CPI, 1-year LPR, CNY (BIS/OECD). |
| Canadian bond yields | CanDeal data; reuse not authorized. |
| Census Data API | Requires a key tied to personal contact details; the keyless program files are used instead. |
| BLS CES vintage file (`cesvin`) | bls.gov refuses automated clients. It can be imported from a manual download (`macro import-vintages`). |

## Required attribution

Reports, the dashboard and any material you publish from this software should carry the attributions for the
sources they use:

- **BLS:** "Source: U.S. Bureau of Labor Statistics, retrieved <date>. BLS.gov cannot vouch for the data or analyses
  derived from these data after the data have been retrieved from BLS.gov." Do not use the BLS logo.
- **BEA:** "Source: U.S. Bureau of Economic Analysis." For vintages, add "BEA Data Archive (superseded estimates)".
- **Treasury:** "Source: U.S. Department of the Treasury."
- **Federal Reserve Board:** "Source: Board of Governors of the Federal Reserve System." Label GZ/EBP and Kim–Wright
  as staff research products / model estimates.
- **NY Fed:** "© <year> Federal Reserve Bank of New York. Content from the New York Fed subject to the Terms of Use
  at newyorkfed.org." Label modified content as yours, and do not imply endorsement.
- **OFR:** "Source: Office of Financial Research."
- **DOL and Census:** "Source: U.S. Department of Labor"; "Source: U.S. Census Bureau" (the original data only).
- **ECB:** "Source: ECB statistics." State modifications.
- **Eurostat:** "Source: Eurostat (<dataset>), accessed <date>." Indicate changes.
- **BIS:** "Source: BIS." No implied endorsement.
- **OECD:** "OECD (year), (dataset name), (data source) DOI or URL (accessed on (date))." Add an adaptation notice for
  derived figures, and carry the acknowledgment requirement into any sub-licence.
- **Bank of Canada:** "Source: Bank of Canada." Indicate changes.
- **Statistics Canada:** "Adapted from Statistics Canada, <product>, <reference date>. This does not constitute an
  endorsement by Statistics Canada of this product."
- **Bank of Japan:** "Source: Bank of Japan," plus the API credit quoted above.
- **Japan, MOF / e-Stat / Cabinet Office:** "Source: <publisher> (<page URL>)", with a statement that the figures
  were edited or processed where they were.

## Test fixtures

Offline tests use small inline payloads. Most are synthetic and shaped like the publishers' formats. A few contain
a handful of real values from U.S. public-domain or openly licensed sources. No fixture comes from Freddie Mac,
FRED/ALFRED, the Philadelphia Fed or ICE. Bank of Japan fixtures are synthetic.

## What this means for you

This repository ships code, not data, so these conditions apply to whoever runs it and to what they publish.

1. **Freddie Mac:** the adapter stays off unless you enable it. Enable it only if you are satisfied that your use
   fits Freddie Mac's terms, or you have their written authorization. Do not commit or republish PMMS values.
2. **Bank of Japan:** use it non-commercially, with the credit above. If you **release a service** (for example a
   public website, app or API) that uses the Bank of Japan API, the Bank asks you to notify its Research and
   Statistics Department by email (address in the API notice) and to display the credit. Commercial use or altering
   BoJ content needs the Bank's prior permission.
3. **OECD:** cite it, check datasets for extra third-party restrictions, and pass the acknowledgment requirement on
   when you share derived work.
