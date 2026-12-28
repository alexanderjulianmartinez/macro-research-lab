# AGENTS.md: guidance for coding agents and contributors

These are the engineering rules for this repository. They apply to people as well as to AI coding agents
(Claude Code, Codex, Cursor and others). Read `ARCHITECTURE.md` for how the parts fit together.

## What this project is

- A local-first Python platform for macroeconomic data and research.
- It ingests official statistics directly from the publishers into a local DuckDB file. Every revision is kept,
  along with when each value was published and when it was seen.
- On top of that it runs deterministic assessments, reproducible studies and reports.
- It is research software. It does not give investment advice, make recommendations or execute transactions.

## Commands

```bash
uv sync                                   # Python 3.12 + locked dependencies
uv run pytest                             # offline tests (default; no network)
uv run pytest -m live                     # live checks against real sources (uses BLS quota; run sparingly)
uv run ruff check . && uv run ruff format --check .
uv run macro --help                       # CLI
uv run macro refresh -s treasury          # one source; `macro refresh` alone fetches every source
uv run macro web                          # Streamlit dashboard on :8501
```

CI runs `uv sync --locked`, ruff (check and format) and the offline tests. A change is ready when all of these
pass locally.

## Layout

| Path | What lives there |
|---|---|
| `src/macro_lab/registry.py` | Indicator definitions, sources and attributions. The single source of truth for what is collected. |
| `src/macro_lab/sources/` | One adapter per publisher. Pure `parse_*` functions plus a `fetch(store, backfill)` that does the I/O. |
| `src/macro_lab/ingest.py` | `FETCHERS` map and the refresh loop. A failing source is recorded and the next one still runs. |
| `src/macro_lab/store.py` | DuckDB schema and the append-only write path. |
| `src/macro_lab/transforms.py` | Transformation profiles: m/m, annualized, y/y, bp changes, Sahm rule, percentiles. |
| `src/macro_lab/vintages.py`, `sources/bea_archive.py` | Historical release vintages (`release_vintages` table). |
| `src/macro_lab/research/` | Study framework (`framework.py`), helpers (`tools.py`), studies. |
| `src/macro_lab/assessment.py`, `signals.py`, `scenarios.py`, `shocks.py`, `sensitivities.py` | Rule-based research layers. |
| `src/macro_lab/scheduler.py`, `release_calendar.py`, `launchd.py` | Source-aware scheduling and the official release calendar. |
| `src/macro_lab/export.py` | Advisory JSON export (strict pydantic schema). |
| `src/macro_lab/dashboard/app.py` | Streamlit dashboard. |
| `tests/` | Offline tests use parsers on small inline fixtures and temporary stores. `test_live.py` is marked `live`. |

## Data integrity rules (non-negotiable)

1. **Observations are append-only.**
   - Never `UPDATE` or `DELETE` rows in `observations`.
   - A changed value is a new `revision` row, and the old value stays queryable via `Store.series(key, as_of=…)`.
2. **Keep the three times apart.**
   - Reference period: `period`.
   - Publication time: `source_published_at`, which is `NULL` when unknown.
   - Ingestion time: `observed_at`.
   - Never infer a historical publication time. Unknown stays unknown.
3. **Backfill is not point-in-time.**
   - History loaded at first contact is `change_kind = 'backfill'`: latest vintage.
   - Only values first seen later are forward-observed.
4. **Historical vintages live in `release_vintages`**, never in `observations`.
5. **Missing stays missing.**
   - A missing observation is stored as `NULL` with a footnote.
   - Never as zero, never interpolated, never carried forward.
6. **No synthetic data outside tests.**
   - Tests use temporary data directories (`tests/conftest.py` enforces this).
   - Nothing synthetic may reach `data/`, reports or exports.
7. **Reports, studies and exports are timestamped and never overwritten.** New results are new files.

## Source and licensing rules

- **Before adding a source**, read its terms of use. Record them in `docs/data-sources.md` and `DATA_SOURCES.md`, together with:
  - the terms URL and review date
  - access limits
  - the required attribution
  - any restriction on storage, redistribution or commercial use
- **Publicly reachable does not mean freely reusable.**
  - Do not ingest third-party series through an aggregator; for example, ICE BofA spreads via FRED.
  - Do not ingest where the terms are ambiguous.
- **FRED/ALFRED is excluded from persistent ingestion**: its terms prohibit storing or caching without written
  consent. The Philadelphia Fed Real-Time Data Set is excluded until its terms are clarified.
- **No scraping workarounds.**
  - If a site blocks automated clients, treat it as unavailable and document it.
  - Do not impersonate browsers and do not rotate user agents.
- **Send the generic user agent** in `config.USER_AGENT`. Never add personal contact details to requests.
- **Do not commit data.**
  - `data/` is ignored.
  - Test fixtures are a few rows typed inline, with their source noted.
- **$0 data budget.** Sources must be free to use without registration where possible (the BLS key is optional).

## Sources with extra conditions (read before enabling, publishing or building a service)

This repository ships code, not data. Whoever runs it is responsible for following each publisher's terms. Full
details are in `DATA_SOURCES.md` ("Notes on restricted sources" and "What this means for you").

| Source | Default | Conditions | What an agent should do |
|---|---|---|---|
| **Freddie Mac PMMS** (`freddie`) | **Off.** Runs only with `MACRO_ENABLE_FREDDIE_PMMS=1` | Freddie Mac's site terms restrict automated retrieval, caching and redistribution without written authorization; the PMMS page allows use with attribution | If a user asks to enable it, point them to the terms and let **them** set the variable in their own `.env`. Never enable it by default in code, never commit PMMS values, and use synthetic test fixtures only |
| **Bank of Japan** (`boj`) | On | Non-commercial use with the credit "Source: Bank of Japan" plus the API credit text. Commercial use or altering BoJ content needs prior permission. Anyone who **releases a service** using the API (public website, app, API) is asked to notify the Bank by email and display the credit | If a user builds a public-facing service or commercial product on BoJ data, tell them about the notification and permission requirements before they ship. Keep the credit in reports; label transforms as this software's calculations |
| **OECD** (`oecd`) | On | Any use, including commercial, with the OECD citation `OECD (year), (dataset name), (data source) DOI or URL (accessed on (date))`, unless a dataset states extra (third-party) restrictions. Derived work that is shared must pass the acknowledgment requirement on to sub-licensees. Limits are at the OECD's discretion | Keep requests low (the adapter does 5 per run, 4 s apart, no retry on 429). Don't register or add contact details on the user's behalf |
| **ECB** (`ecb`) | On | Cite "Source: ECB statistics"; state modifications | Keep raw values verbatim; label derived figures as calculations |
| **FRED/ALFRED, Philadelphia Fed real-time data, ICE BofA, NY Fed household debt** | **Not implemented** | Storage or redistribution is prohibited or unresolved | Do not add adapters for these, including through aggregators |

## Research rules

- **Every study states its vintage mode**: latest-vintage, real-time, mixed or partially point-in-time.
- **Signals are evaluated against simple baselines**: base rate, persistence and mean reversion.
  - Descriptive history is not evidence of predictive power.
  - Do not tune many thresholds against the same outcomes and present the best as validated.
- **No probabilities without a calibrated methodology.**
  - Scenario shocks report counts of supporting, non-supporting and invalidating conditions.
  - Do not add composite "health scores" or country rankings.
- **Revision ranges are empirical ranges, not confidence intervals.** Report their out-of-sample coverage.
- **Sensitivities are labelled as arithmetic** on stated inputs, not return forecasts. Never invent prices or returns.
- **Frozen definitions stay frozen.**
  - Hypotheses in `hypotheses.py` are hash-pinned by tests.
  - Add new hypotheses rather than editing existing ones.
  - Changing assessment rules means bumping `METHODOLOGY_VERSION` and updating `docs/methodology.md`.
- **Exports are advisory.** The schema forbids allocation, weight, order or policy fields; tests assert this.

## How to add a data source (checklist)

1. Verify terms (above).
2. Create `src/macro_lab/sources/<name>.py`:
   - a pure `parse_*(payload) -> list[Obs]` that raises `SourceError` on any unexpected shape (header, unit, frequency)
   - `fetch(store, backfill) -> FetchResult` using `http.client()` / `http.request()`
   - `archive_raw()` for the payload
   - conditional GET (`store.cache_get/put`) where the server supports ETag or Last-Modified
3. In `registry.py`:
   - add a `Source` member and its `SOURCE_NAMES` and `ATTRIBUTION` entries
   - add the indicators: units, seasonal adjustment, transform `Profile`, release lag, meaning and limitations
4. Register the fetcher in `ingest.FETCHERS`, and add a publication window in `scheduler.DAILY_WINDOW` (ET).
5. Tests:
   - parse a small inline excerpt of a real response
   - assert that malformed input is refused
   - assert that the registry entries resolve
   - no network in offline tests
6. Docs:
   - row in `docs/data-sources.md` and `DATA_SOURCES.md`
   - regenerate `docs/indicators.md` with `uv run macro indicators --markdown > docs/indicators.md`

A worked example is in `docs/extending.md`.

## Things to avoid

- Broad refactors mixed with feature work.
- New dependencies without a clear need: prefer the standard library, pandas, httpx and DuckDB.
- Claims of predictive power, alpha or investment performance in code, docs, reports or commit messages.
- Writing outside the repository, or into other projects.
- Changing scheduled jobs you did not create.
- Stopping processes by port number.
