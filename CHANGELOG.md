# Changelog

All notable changes to this project. Versions are pre-1.0: CLI options, database tables and export fields may
change between minor versions.

## 0.5.0 (unreleased): first public release

- **Fix.** `macro daily` (and the scheduled daily and weekly runs) no longer fail with `KeyError: fx_daily` when
  exchange-rate or daily index series receive new observations.
- **License.** Released under the MIT License (`LICENSE`). The license covers the code only, not data
  downloaded from publishers.
- **Public documentation.** New README, `ARCHITECTURE.md`, `RESEARCH_METHODOLOGY.md`, `DATA_SOURCES.md`
  (redistribution matrix and required attributions), `AGENTS.md`, contribution guides, issue and PR templates.
- **Freddie Mac PMMS is opt-in** (`MACRO_ENABLE_FREDDIE_PMMS=1`). Freddie Mac's site terms restrict automated
  retrieval and caching without written authorization.
- **Portability.**
  - The launchd label is configurable (`MACRO_LAUNCHD_LABEL`, default `local.macro-research-lab`).
  - `macro schedule install` refuses to install a second agent for the project.
  - `macro schedule` explains how to use cron on Linux.
  - A `.env` file is read when present (`.env.example`).
- **Fresh installs degrade gracefully.**
  - Read-only commands work before the first refresh.
  - Research functions return empty frames for series that are not loaded.
  - `macro study all` reports studies it cannot run and keeps going.
  - The export works on a partly loaded store.
- **Removed** the private integration notes and planning documents from the public tree.

## 0.4.0: global expansion and applied research

- Official international sources: ECB, Eurostat, BIS, OECD, Bank of Canada, Statistics Canada, Bank of Japan, MOF
  Japan, e-Stat, Cabinet Office ESRI. A comparative global report with comparability notes (no ranking or score).
- Household balance sheets, debt service and distributional accounts (Fed Z.1, DSR, DFA).
- Financial conditions by dimension: H.8, SLOOS and charge-off detail, GZ spread/EBP, Kim–Wright and ACM term
  premia, OFR FSI.
- Observation uncertainty: empirical revision ranges with out-of-sample coverage. A partially point-in-time
  growth/employment study. Inflation persistence against baselines on a chronological split. Signal validation
  against base rate, persistence and mean reversion.
- Deterministic sensitivity arithmetic and nine scenario shocks (condition counts, no probabilities). Export schema
  3.0.0. Manual imports of the official BLS calendar and vintage files.

## 0.3.0: historical research

- Historical release vintages from the BEA Data Archive in a separate `release_vintages` table, and a revision
  study.
- Study framework and Studies A–D. Signals with forward evaluation. Scenarios. A cross-asset transmission
  framework.
- Fed series from the Board's release XML files (the Data Download Program retires 2027-03-31). Euro area slice
  from the ECB.

## 0.2.0: US economic intelligence

- Source-aware scheduler, official release calendar, 57 series from 9 providers, a seven-desk assessment, frozen
  hypotheses, research tensions, daily and weekly reports, and an advisory export.

## 0.1.0: US observatory

- Append-only DuckDB store with backfill / new / revision rows, primary-source adapters, transforms, the first
  assessment, and the dashboard.
