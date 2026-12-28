# Installation notes and troubleshooting

## Measured first run (2026-12-28)

Both runs started from a fresh checkout of the public tree, with no existing database, no credentials and an empty
uv cache.

| Step | macOS 27.2 (Apple Silicon), fresh `HOME` | Linux (Debian bookworm container, `uv:python3.12`) |
|---|---|---|
| `uv sync` (downloads Python packages) | 48 s | 42 s |
| `macro refresh -s treasury -s fed -s nyfed -s bea` | ~80 s | 115 s |
| Remaining sources except BLS (21 sources) | not run | ~6 min (20 of 21 ok; BIS returned HTTP 503 that day and was isolated) |
| `macro vintages --load --since-year 2026` | 91 s | not run |
| Offline test suite | ~4–5 min | ~20 min (container with limited CPU) |
| Dashboard starts and answers `/_stcore/health` | yes | yes |

Disk use:
- **Virtual environment:** about 480 MB (macOS) to 560 MB (Linux).
- **Database:** about 14 MB after the small refresh, 23 MB after every source except BLS and the vintages. About 125 MB with every source and the full BEA archive
  vintages (the author's installation).

Some steps take longer:
- **BLS first load.** About 6 of the 25 daily API queries without a key. With `BLS_API_KEY` set, the limit is
  500 a day.
- **`macro vintages --load` (full archive).** Around 1,000 requests (about 290 folders and 750 files) at least
  1.2 s apart. Expect 20 minutes or more.

## Supported environments

| Platform | Status |
|---|---|
| macOS (Apple Silicon), Python 3.12 via uv | Tested: install, CLI, dashboard, tests; launchd scheduling in daily use on the author's machine |
| Linux (Debian bookworm container on arm64; Ubuntu x86-64 in CI), Python 3.12 via uv | Tested: install, CLI, dashboard health, tests (CI: tests and lint). Scheduling via cron, not tested end to end |
| Windows | Not tested. The CLI may work; `macro schedule` does not (launchd only) |
| Python 3.13+ | Not tested; `requires-python = ">=3.12"` |

## Common issues

**`No observations stored. Run macro refresh first.`** This is expected on a fresh install. Run a refresh. A
desk without data says so instead of guessing.

**A source shows `error` in `macro refresh` output.** Sources run independently, so the others are still stored.
Common causes:
- The publisher is temporarily down. HTTP 5xx and 429 responses are retried 3 times.
- The publisher changed its format. The adapter refuses to guess and raises `SourceError`; open an issue with the
  message.
- Your network blocks the host.

`macro jobs` and `macro status` show the latest runs.

**BLS: `daily threshold` or the source is skipped.** The v1 API allows 25 queries per day per IP. Wait until the
next day, or set `BLS_API_KEY` in `.env`. Avoid `macro refresh --backfill` in loops.

**The BLS release calendar is empty.** bls.gov blocks automated clients. Save
https://www.bls.gov/schedule/news_release/bls.ics from a browser to `data/calendars/bls.ics`, or run
`macro import-bls-calendar PATH`.

**Freddie Mac shows `skipped`.** It is disabled by default (DATA_SOURCES.md explains why). Set
`MACRO_ENABLE_FREDDIE_PMMS=1` only after reviewing Freddie Mac's terms yourself.

**`macro study all` prints `could not run`.** Each study needs specific inputs. For example, `revisions`,
`A-pit` and `uncertainty` need `macro vintages --load`. The other studies still run.

**`Cannot open database … lock`.** DuckDB allows one writer. The scheduler retries for about 2.5 minutes, and the
dashboard opens the file read-only. Don't run two `macro refresh` commands at once.

**Dashboard port in use.** Use `uv run macro web --port 8502`. Stop the dashboard from its terminal (Ctrl-C) or by
the PID you started. Don't kill unknown processes by port.

**Scheduler times look wrong.** The launchd slots are in machine local time and assume America/New_York. The
scheduler's own decisions use US Eastern time. See docs/operations.md.

**`macro schedule install` says another agent exists.** An agent for this project is already installed under a
different label. Set `MACRO_LAUNCHD_LABEL` to that label to manage it, or uninstall it first.
