# Macro Research Lab

**A local-first macroeconomic research workbench.** It pulls official statistics straight from roughly 25
publishers into a local DuckDB file. Every revision is kept, along with when each value was published and when it
was seen. On top of that sit reproducible studies, rule-based assessments and reports.

No API keys are required, no paid data, no FRED dependency and no hosted service.

> This is research and education software. It is not investment advice, it makes no recommendations and it never
> executes transactions. See the [disclaimer](#disclaimer).

![Overview page of the dashboard](docs/images/overview.png)

## Why this exists

Most macro workflows start from an aggregator's latest-vintage series, and two things get lost along the way.

**History quietly changes.** GDP, payrolls and income are revised for years after first publication. A chart or
backtest built on today's numbers shows a past nobody saw at the time. Rerunning an analysis next month can give a
different answer, with no record of why.

**Provenance gets lost.** It becomes unclear which publisher produced a number, under what terms, and when it first
appeared.

Macro Research Lab treats both as data-modeling problems:

- **Observations are append-only.** A revised value becomes a new row next to the old one, so `--as-of` can
  reproduce any earlier state of the database.
- **Three times are stored separately:**
  - the reference period
  - the publisher's release time, or `NULL` when it is unknown (never guessed)
  - the time this installation first saw the value
- **Historical vintages are kept apart from latest data.** GDP, PCE and personal income as originally published
  since 2003 come from the BEA Data Archive. They support genuine point-in-time studies of the past.
- **Studies are reproducible.** Each one records its inputs hash, its methodology version, and whether it used
  latest-vintage, real-time or mixed data.

I built it as a personal research platform. I am publishing the engineering foundation so others can run it,
extend it, or take the parts they need instead of rebuilding them.

## What is in this release (v0.5.0)

| Area | Status | Notes |
|---|---|---|
| **Ingestion** | Implemented | 183 series from 27 source adapters: US federal statistical agencies and the Federal Reserve, plus official sources for the euro area, UK, Japan, Canada and China. Conditional GET, retries, failure isolation per source, BLS quota guard. |
| **Revision history** | Implemented | Append-only `observations` table with `backfill`, `new` and `revision` rows, plus as-of queries. Forward-observed revisions start when you first run it. |
| **Historical vintages** | Implemented, US only | `release_vintages` table from the BEA Data Archive: GDP, PCE prices, real PCE, real disposable income and the saving rate. |
| **Release calendar** | Implemented, partial | Official calendars for BEA, Census, the Fed and others. BLS needs a manually downloaded ICS file because bls.gov blocks automated clients. |
| **Assessments and reports** | Implemented | Rule-based US assessment across seven desks, daily and weekly reports, a comparative global report (no ranking or score), and financial conditions by dimension. |
| **Studies** | Implemented | Revision study, observation uncertainty, a partially point-in-time growth/employment study, inflation persistence against baselines, and household and real-yield studies. |
| **Signals** | Experimental | Five transparent signals, each evaluated forward and validated against naive baselines. None has been promoted to "validated". |
| **Scenarios and sensitivities** | Experimental | Scenario shocks report counts of observable conditions, never probabilities. Bond and equity sensitivities are deterministic arithmetic on stated inputs. |
| **Dashboard** | Implemented | Streamlit pages: overview, the seven desks, research, global, financial conditions, calendar, reports, and coverage and provenance. |
| **Export** | Implemented | Versioned advisory JSON with a published JSON Schema (`docs/schemas/`). The schema forbids trade and allocation fields. |
| **Scheduling** | macOS only | Source-aware scheduler driven by launchd. A cron example is provided for Linux. Windows is untested. |

Not included:
- market-implied expectations or consensus forecasts
- corporate credit spreads by rating (licensed data)
- FRED/ALFRED data (its terms prohibit storage without consent)
- nowcasting models or backtesting

## Quick start

You need macOS or Linux (both tested) and [uv](https://docs.astral.sh/uv/). uv fetches Python 3.12 if needed.

```bash
git clone https://github.com/alexanderjulianmartinez/macro-research-lab.git
cd macro-research-lab
uv sync

# A small first refresh: Treasury curves, FOMC decisions, SOFR, BEA national accounts
uv run macro refresh -s treasury -s fed -s nyfed -s bea

uv run macro status                 # latest values, freshness and provenance per indicator
uv run macro report --no-save       # rule-based assessment; desks without data say so
uv run macro web                    # dashboard on http://localhost:8501
```

When you are ready, load everything:

```bash
uv run macro refresh                # every source
uv run macro calendar --refresh     # official release calendar
uv run macro vintages --load        # BEA archive vintages: hundreds of files, deliberately rate-limited
```

No credentials are needed. One source, Freddie Mac's mortgage survey, is **off by default** because its site terms
restrict scripted downloads (see DATA_SOURCES.md). Optionally, copy `.env.example` to `.env` and set `BLS_API_KEY`. A
[free BLS key](https://data.bls.gov/registrationEngine/) raises the limit from 25 to 500 queries a day.

Measured install and load times, disk use and common problems are in
[docs/troubleshooting.md](docs/troubleshooting.md).

## Example workflows

### How much does GDP change after first publication?

```bash
uv run macro vintages --load && uv run macro study revisions
```

On the author's data, the archive covered 92 quarters first published since 2003:
- The latest estimate differed from the first by **1.07 pp** on average (absolute).
- Within two quarters of an NBER turning point, the gap was **1.75 pp**, against **0.92 pp** elsewhere.
- In **25%** of quarters, the first estimate put growth in a different band (contraction, below 2%, or 2% or more).

Study: [research/studies/2026-12-18-gdp-pce-revisions.md](research/studies/2026-12-18-gdp-pce-revisions.md)

### Does a finding survive real-time data?

`macro study A-pit` repeats a growth/employment divergence study using GDP as first published. It is labelled
*partially point-in-time* because payroll vintages are not available.

- Revisions changed the classification of 3 to 5 of 76 quarters.
- The larger correction came from choosing a like-for-like comparison group. That shrank the headline payroll
  contrast from +1.41 pp to +0.90 pp.

Study: [research/studies/2026-12-20-growth-employment-divergence-pit.md](research/studies/2026-12-20-growth-employment-divergence-pit.md)

### How uncertain is the latest print?

`macro uncertainty` attaches empirical revision ranges to the latest observations. `macro study uncertainty` also
reports how often those ranges contained later revisions out of sample: between 25% and 81%, depending on the
series. That is why they are not called confidence intervals.

Study: [research/studies/2026-12-20-observation-uncertainty.md](research/studies/2026-12-20-observation-uncertainty.md)

### Other commands

```bash
uv run macro series GDP --as-of 2026-12-20T00:00   # a series as the database knew it then
uv run macro revisions PAYROLLS                   # observed revisions
uv run macro global                               # euro area / UK / Japan / Canada / China, with comparability notes
uv run macro financial-conditions                 # costs, availability, borrower quality, stress vs own history
uv run macro export                               # advisory JSON export
uv run macro --help                               # everything else
```

Studies, reports and exports are written with timestamps and never overwritten.

## Screenshots

| | |
|---|---|
| ![Inflation charts: PCE and CPI, core PCE momentum](docs/images/inflation-chart.png) | ![Fed funds target range vs 2y and 10y Treasury yields](docs/images/rates-chart.png) |
| ![Global comparison table with comparability notes](docs/images/global.png) | ![Coverage and provenance: periods, revisions, forward-observed values](docs/images/coverage.png) |

Screenshots use the author's local data as of 2026-12-28 (sources: BEA, BLS, U.S. Treasury, Federal Reserve Board,
ECB, Eurostat, BIS, OECD, Statistics Canada, Bank of Japan, MOF, e-Stat, ESRI).

## Data sources

**US:** BLS, BEA, U.S. Treasury, the Federal Reserve Board, the New York Fed, OFR, the Department of Labor, the
Census Bureau and (opt-in) Freddie Mac.

**International:** the ECB, Eurostat, BIS, OECD, Bank of Canada, Statistics Canada, Bank of Japan, Japan's Ministry
of Finance, e-Stat and the Cabinet Office (ESRI).

[DATA_SOURCES.md](DATA_SOURCES.md) lists each source's access method, limits, required attribution, redistribution
terms and review date. The software license does not cover the data: you download the data yourself, and each
publisher's terms apply to it. This repository ships no data snapshots. Freddie Mac (off by default), the Bank of
Japan and the OECD have extra conditions; see "What this means for you" in DATA_SOURCES.md.

## How it works

```mermaid
flowchart LR
  P[Official publishers] -->|adapters: parse + validate| I[ingest]
  I -->|append-only| O[(observations)]
  A[BEA Data Archive] --> V[(release_vintages)]
  C[Official calendars] --> K[(release calendar)]
  K --> S[scheduler]
  S --> I
  O --> T[transforms]
  V --> R[studies]
  T --> R
  T --> AS[assessment / signals / scenarios]
  AS --> REP[reports + export]
  R --> REP
  T --> D[dashboard]
```

[ARCHITECTURE.md](ARCHITECTURE.md) covers the temporal data model, idempotent ingestion, partial failures, rate
limits, and why a local DuckDB file fits this workload. [RESEARCH_METHODOLOGY.md](RESEARCH_METHODOLOGY.md) covers
the research rules: vintage modes, baselines, uncertainty, and why there are no probabilities or scores.

## Known limitations

- **Revision history is shallow.**
  - Forward-observed revisions start the day you first run it.
  - Before that, there is latest-vintage history (`backfill`) plus the BEA archive vintages for a few US series.
  - ALFRED has much deeper history but cannot be stored under its terms.
- **Coverage is narrower than aggregators** such as [OpenBB](https://github.com/OpenBB-finance/OpenBB) or
  [DBnomics](https://db.nomics.world/). If you need breadth, use them.
- **Some publishers block automated clients:** bls.gov web pages (the API works), the Bank of England, and some ONS
  and oecd.org web pages (the OECD data API works). They are documented as unavailable, not worked around.
- **BLS API v1 allows 25 queries a day per IP** without a key.
- **Scheduling** is launchd on macOS. Use cron or a systemd timer on Linux. Windows is untested.
- **Timezones.** The scheduler and release calendar reason in US Eastern time.
- **Pre-1.0.** CLI options, tables and export fields may change between minor versions.

## Extending it

[docs/extending.md](docs/extending.md) shows how to add an indicator, a source adapter, a geography, a transform, a
study, a signal, a dashboard section and an export record, with a worked example. [AGENTS.md](AGENTS.md) holds the
rules for contributors and AI coding agents.

## Roadmap and contributing

See [ROADMAP.md](ROADMAP.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Issues and pull requests are welcome. This is a
personal project maintained in spare time, with no support schedule.

## License and data use

- **Code:** [MIT License](LICENSE).
- **Data:** none is included. Each publisher's terms govern what you download; see [DATA_SOURCES.md](DATA_SOURCES.md).
- **Example studies and screenshots:** they contain derived figures from official sources, attributed below.

## Disclaimer

Macro Research Lab is for research and education.
- Economic data can be delayed, incomplete or revised, and some methods here are experimental.
- Historical relationships do not guarantee future outcomes.
- Nothing here is personalized financial advice, and you are responsible for your own investment decisions.
- The software does not execute transactions.
- Data source terms of use apply.

**Attribution.**
- Source: U.S. Bureau of Labor Statistics. BLS.gov cannot vouch for the data or analyses derived from these data
  after the data have been retrieved from BLS.gov.
- Source: U.S. Bureau of Economic Analysis; Board of Governors of the Federal Reserve System; U.S. Department of
  the Treasury; Federal Reserve Bank of New York.
- Further attributions are in [DATA_SOURCES.md](DATA_SOURCES.md).
