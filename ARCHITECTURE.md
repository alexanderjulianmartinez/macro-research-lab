# Architecture

Macro Research Lab is a single Python package (`src/macro_lab`) running against a single local DuckDB file
(`data/macro.duckdb`). There are no servers to run apart from the optional Streamlit dashboard. It has no cloud
components and collects no telemetry.

```mermaid
flowchart TB
  subgraph Publishers
    US[BLS · BEA · Treasury · Fed Board · NY Fed · OFR · DOL · Census · Freddie Mac]
    INTL[ECB · Eurostat · BIS · OECD · BoC · StatCan · BoJ · MOF · e-Stat · ESRI]
    ARCH[BEA Data Archive]
    CAL[Official release calendars]
  end
  subgraph Ingestion
    AD[sources/*: fetch + pure parse_* + validation]
    HTTP[http.py: generic UA, timeouts, bounded retries]
    ING[ingest.py: per-source runs, failure isolation]
    VIN[vintages.py: archive crawler + sheet parser]
    RC[release_calendar.py]
    SCH[scheduler.py: what is due, quota guards]
  end
  subgraph Store[DuckDB: store.py]
    OBS[(observations: append-only)]
    RUNS[(ingest_runs · job_runs · api_calls · http_cache)]
    RV[(release_vintages + sheets/files/folders)]
    RS[(release_schedule + history)]
    RES[(reports · assessments · research_results · hypothesis/signal evaluations)]
  end
  subgraph Research
    REG[registry.py: 183 indicators]
    TR[transforms.py: profiles]
    AS[assessment · tensions · signals · scenarios · shocks · sensitivities]
    ST[research/: framework + studies]
  end
  subgraph Outputs
    REP[Markdown reports + studies, timestamped]
    EXP[JSON export, strict schema]
    DASH[Streamlit dashboard]
    CLI[Typer CLI]
  end
  US --> HTTP
  INTL --> HTTP
  HTTP --> AD --> ING --> OBS
  ING --> RUNS
  ARCH --> VIN --> RV
  CAL --> RC --> RS --> SCH --> ING
  REG --> AD
  REG --> TR
  OBS --> TR --> AS --> REP
  TR --> ST
  RV --> ST --> REP
  AS --> EXP
  TR --> DASH
  REP --> RES
```

## Components

| Component | Module | Responsibility |
|---|---|---|
| Indicator registry | `registry.py` | Every series is declared once: key, source and source series ID, frequency, units, seasonal adjustment, transform profile, typical release lag, meaning, limitations. Desks, reports and the catalogue (`docs/indicators.md`) are generated from it. |
| Source adapters | `sources/*.py` | One module per publisher. Pure `parse_*` functions turn a payload into `Obs(series_key, period, value, footnote)` and refuse unexpected shapes (headers, units, multipliers, frequencies) by raising `SourceError`. `fetch()` does the I/O and archives the raw payload under `data/raw/<source>/`. |
| HTTP | `http.py` | Shared `httpx` client: one generic user agent, timeouts, up to 3 attempts on transport errors, 429 and 5xx. |
| Ingestion | `ingest.py` | `FETCHERS` maps each `Source` to its adapter. Each source runs on its own: an exception is recorded on that source's `ingest_runs` row and the next source still runs. |
| Store | `store.py` | Schema, the append-only write path, as-of reads, HTTP cache, API-call counters, job and report registries. |
| Vintages | `vintages.py`, `sources/bea_archive.py` | Crawls the BEA Data Archive, parses archived NIPA sheets and stores each value as printed, with its sheet's own publication date. |
| Release calendar | `release_calendar.py`, `sources/schedules.py` | Official release calendars, with scheduled times in ET. A schedule change is kept in a history table. |
| Scheduler | `scheduler.py`, `launchd.py` | Decides per source whether a fetch is due (a release today that has not yet been observed, or a routine window after the usual publication time) and respects quota guards. launchd triggers it on macOS. |
| Transforms | `transforms.py` | Profile-specific measures (m/m, 3m/6m annualized, y/y, q/q SAAR, bp changes, Sahm indicator, as-of changes for daily data, percentiles). Chosen per series, never generically. |
| Research layers | `assessment.py`, `tensions.py`, `signals.py`, `scenarios.py`, `shocks.py`, `sensitivities.py`, `financial_conditions.py`, `global_view.py`, `uncertainty.py` | Deterministic rules over transformed data. Each carries a methodology version. |
| Studies | `research/framework.py`, `research/*.py` | A `StudyResult` (question, findings with evidence references, tables, sensitivity, limitations, vintage mode). `persist()` writes Markdown + JSON and a `research_results` row. Nothing is overwritten. |
| Outputs | `report.py`, `briefing.py`, `research_reports.py`, `export.py`, `dashboard/app.py`, `cli.py` | Timestamped Markdown reports registered with a SHA-256; a strict pydantic export; Streamlit pages; the CLI. |

## The temporal data model

Each observation carries three different times.

| Time | Column | Meaning | Known for |
|---|---|---|---|
| Reference period | `period` | The month, quarter or day the value describes, as the first day of the period | Always |
| Publication time | `source_published_at` | When the publisher released it: an HTTP `Last-Modified`, a file's "data updated" stamp, or a release time | Sometimes. `NULL` when unknown; historical publication times are never inferred |
| Ingestion time | `observed_at` | When this installation first saw this value | Always |

`observations` has the primary key `(series_key, period, observed_at)`. On every fetch, `Store.write_observations`
compares each incoming value with the latest stored value for the same `(series_key, period)`:

- If the value is the same, nothing is written, so re-running a fetch is idempotent.
- If the value is different, a `revision` row is appended. The old row stays.
- If the period is new and later than anything stored, it is written as `new`, a forward-observed first release.
- If the period is new but not later (history seen at first contact), it is written as `backfill`. That data is
  latest-vintage and **not** point-in-time.

`Store.series(key, as_of=ts)` returns the latest row per period with `observed_at <= ts`, which reproduces what the
database knew at any moment. Reports and studies record `data_as_of` and an inputs hash, so a result can be traced
back to the exact state of the data behind it.

A missing value (for example, a month a statistical agency did not publish) is stored as `NULL` with a footnote. It
is never stored as zero and never interpolated.

### Why historical vintages are a separate table

`observations` can only know revisions it has witnessed. Real-time history before the first run comes from the BEA
Data Archive, which holds the NIPA tables as they were published. These rows go to `release_vintages`:
`(series_key, period, vintage_id, published_date, value, raw_value, …)`, plus tables describing the archived
folders, files and sheets.

- `published_date` comes only from the sheet's own "Data published …" line. A sheet without one is flagged and
  left out of as-of views.
- Values are stored exactly as printed, without rebasing across benchmark revisions.
- Rows are append-only. A re-parse that disagrees with a stored row is logged as a conflict and not written.

Keeping the two tables apart stops archive data from being mistaken for forward observation, and the reverse.
Studies declare which table they used through their vintage mode.

## Ingestion behaviour

**Idempotent.** Repeating a fetch writes only changed values. Conditional GET (`ETag` / `If-Modified-Since`,
stored in `http_cache`) means an unchanged BEA, Fed Board or Census file costs a `304` and is not downloaded again.

**Partial failures.** A failing source is recorded as `error` and the run moves on. A multi-file source where some
files fail is recorded as `partial`, so it is retried later, but its successful parts are still stored. Scheduled
runs record `ok`, `partial`, `error` or `skipped` in `job_runs`.

**Rate limits.**
- BLS API v1 allows 25 queries a day. Calls are counted per ET day in `api_calls`, and the scheduler stops two
  queries short of the limit.
- OECD requests are spaced 4 s apart and capped per run.
- The BEA archive crawl waits at least 1.2 s between requests.
- Retries are bounded, at 3 attempts with linear backoff.

**Validation before storage.** Adapters check units, multipliers, frequencies and expected series IDs. A source
that changes its format raises an error instead of storing misread values.

**Source-aware scheduling.** The scheduler fetches a source when one of its releases was scheduled earlier today
(ET) and is not yet observed. Otherwise it does at most one routine fetch per business day, after that source's
usual publication time. Every decision is logged.

## Why DuckDB, locally

The workload is analytical and small:
- a few hundred thousand observations
- about a million archive vintage cells
- writes in batches a few times a day by one writer
- reads that are mostly scans and window functions over one series at a time

An embedded columnar database fits:
- no server to operate
- the whole state is one file you can copy or back up
- SQL window functions express as-of queries directly
- pandas interoperates without copies

The trade-offs:
- **Single writer.** The scheduler retries opening the file for up to ~2.5 minutes while another process holds it.
  The dashboard opens it read-only.
- **No multi-user access or remote serving.** Neither is a goal.

## Scheduling

`macro run-scheduled` is the single entry point. It does the following:
1. Refreshes the release calendar.
2. Decides and runs each source fetch.
3. Evaluates hypotheses and signals.
4. Writes the daily briefing after 18:00 ET on business days, and the weekly report and export after Friday 18:00 ET.
5. Records the run.

launchd (macOS) runs it five times on weekdays and once on Saturday. On Linux, cron does the same job
(`docs/operations.md`).

## Outputs and reproducibility

- Reports, studies and exports are written to timestamped paths and never overwritten. Each is registered with a
  SHA-256, `data_as_of` and methodology version.
- Assessment rules carry `METHODOLOGY_VERSION`. Changing a threshold means a new version, so old and new outputs
  stay comparable.
- The export is a strict pydantic model (`extra="forbid"`) with a published JSON Schema. Allocation, weight, order
  or policy fields cannot be added without a schema change, and tests assert that none exist.

## What this architecture does not attempt

It is not a distributed pipeline, a multi-user service, a real-time market data system, a backtesting engine or a
forecasting model. The scale is one person's research machine, and nothing here has been tested beyond that.
