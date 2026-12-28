# Official US release calendar

Module: `src/macro_lab/release_calendar.py` (store, status, refresh) · parsers: `src/macro_lab/sources/schedules.py`.
Terms and endpoints checked **2026-12-17**.

## What each field means

| Field | Meaning |
|---|---|
| `scheduled_at_utc`, `scheduled_local_et` | The agency's planned release time. **Not proof of publication.** |
| `schedule_basis` | `official_calendar` = date published by the agency; `official_rule` = an agency's standing rule (H.4.1, DOL claims) projected forward ≤ 8 weeks |
| `reference_period` | Only as the agency states it (`YYYY-MM`, `YYYY-Qn`); NULL otherwise — never inferred |
| `previous_scheduled_at` + `release_schedule_history` | Revised dates: every distinct scheduled time is kept with the time we first saw it |
| `withdrawn_at` | A future entry that disappeared from its feed (kept, not deleted) |
| `actual_published_at` | NULL unless a source explicitly states the publication time (none of the current feeds do) |
| `first_observed_at` (computed) | First time we stored a `new`/`revision` observation for a linked indicator at/after the scheduled time (for the stated reference period when known, else within 7 days). An upper bound on availability, **not** the publication time |
| `status` (computed as of `now`) | `scheduled` (future) · `due` (time passed, nothing observed yet) · `observed` · `unlinked` (past, no linked indicators) · `withdrawn` |

Only current/upcoming schedules are stored (from 35 days back). Past schedules are not reconstructed and modern
schedules are never used to infer historical publication times.

## Feeds

| Feed | Releases | Source | Basis | Terms |
|---|---|---|---|---|
| `bea_ics` | GDP (advance/second/third, incl. corporate profits), Personal Income and Outlays | [BEA calendar ICS](https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics) (UTC times) | official_calendar | BEA: public domain ([FAQ](https://www.bea.gov/help/faq/145)) |
| `census_calendar` | Advance Monthly Retail Sales; New Residential Construction | [Census economic indicator calendar](https://www.census.gov/economic-indicators/calendar-listview.html) | official_calendar | U.S. Government work (17 U.S.C. §105). No explicit license statement found on census.gov policy pages. |
| `fomc_calendar` | FOMC policy statements (last meeting day; SEP meetings marked) | [Board FOMC calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) | official_calendar for dates; 2:00 p.m. ET is the Committee's standing practice (not stated on the page) | Board: public domain ([disclaimer](https://www.federalreserve.gov/disclaimer.htm)) |
| `fed_statcal` | H.4.1, G.17, G.19 | [Board statistical release calendar](https://www.federalreserve.gov/data/statcalendar.json) (feeds the Board's calendar page; currently through Dec 2026) | official_calendar | Board: public domain |
| `fed_g17_dates` | G.17 Industrial Production (2027 dates) | [G.17 release dates](https://www.federalreserve.gov/releases/g17/release_dates.htm); 9:15 a.m. time from the statistical calendar | official_calendar | Board: public domain |
| `fed_h41_rule` | H.4.1 for months the Board calendar does not yet cover | Board text: "released each Thursday, generally at 4:30 p.m. Publication may be shifted to the next business day when the regular publication date falls on a federal holiday." | official_rule (statutory holidays only; ad hoc closures not anticipated) | Board: public domain |
| `dol_rule` | Unemployment Insurance Weekly Claims | DOL standing practice: Thursdays 8:30 a.m. ET ([weekly release](https://www.dol.gov/ui/data.pdf) states its own embargo time). No forward schedule found. | official_rule; **not** holiday-shifted (a Thursday holiday is flagged "unverified") | DOL: public domain, no implied endorsement ([copyright page](https://www.dol.gov/general/aboutdol/copyright)) |
| `treasurydirect` | Announced coupon auctions (notes, bonds, TIPS, FRNs; bills excluded) | [TreasuryDirect upcoming securities](https://www.treasurydirect.gov/TA_WS/securities/upcoming?format=json) | official_calendar (announced auctions only, ~1 week ahead) | U.S. Government work (17 U.S.C. §105); no explicit TreasuryDirect web-service license page found |
| `bls_ics_import` | CPI, PPI, Employment Situation, JOLTS, Productivity and Costs | BLS schedule ICS **saved manually** to `data/calendars/bls.ics` | official_calendar | BLS terms as in data-sources.md |

Treasury auctions are informational catalysts with no linked indicators (status `unlinked` once past), because
daily yields change regardless of any single auction.

## Gaps and decisions

- **BLS schedules are not fetched automatically.** bls.gov answers automated clients with HTTP 403 and asks bots
  to conform to its usage policy. We do not impersonate a browser or send personal contact details. To include
  BLS releases, download https://www.bls.gov/schedule/news_release/bls.ics in a browser and save it to
  `data/calendars/bls.ics`; `refresh_calendar` imports it on every run. Until then CPI/PPI/jobs/JOLTS/productivity
  dates are missing from the calendar and `due_sources` never returns `bls`.
- **FiscalData `upcoming_auctions`** was stale (latest record 2026-10-16) when checked; TreasuryDirect is used instead.
- **Treasury quarterly refunding** dates: not in a parseable official feed we found — gap.
- **G.19 Consumer Credit 2027 dates**: the Board says only "around the fifth business day"; no 2027 dates are
  published yet, so none are stored until the statistical calendar lists them.
- **Fed Data Download Program notice** (on Board release pages): preformatted DDP packages retire 2027-03-31 and
  DDP pages are removed 2027-07-01; the Board points users to FRED. Relevant to any Board-data ingestion adapter.
- **DOL claims holiday shifts** (e.g. Thanksgiving) are not applied because no official statement was found.

## Use

```python
from macro_lab import release_calendar as rc

rc.refresh_calendar(store)  # fetch all feeds (each independent); returns notes
rc.upcoming(store, days=14)  # DataFrame with status
rc.due_sources(store, now_utc)  # e.g. {'bea', 'census'}: released earlier today (ET), not yet observed
rc.history(store, release_id)  # every scheduled time seen for a release
```
