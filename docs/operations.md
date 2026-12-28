# Operations

## Scheduled operation

Scheduling is optional: every command also works by hand. The scheduler decides internally what is due (release
calendar, source publication windows in US Eastern time, rate-limit guards), so whatever runs it only needs to call
`uv run --frozen macro run-scheduled` a few times a day from the repository root.

### macOS (launchd)

`uv run macro schedule install` writes `~/Library/LaunchAgents/<label>.plist` and loads it. The label defaults to
`local.macro-research-lab`; set `MACRO_LAUNCHD_LABEL` (environment or `.env`) to use another. It replaces only that
label and refuses to install if an agent for this project already exists under a different label (two agents
would run every job twice). `macro schedule status` shows the loaded job and `macro schedule uninstall` removes
it. Logs: `data/logs/scheduler.log`.

launchd slots are in machine local time: **weekdays 08:45, 10:15, 16:50, 18:30** and **Saturday 10:00**, chosen
for a machine on America/New_York. On another timezone the runs still work (decisions use ET internally) but may
land at less useful moments; edit `SLOTS` in `src/macro_lab/launchd.py`.

### Linux (cron or systemd)

`macro schedule` is macOS-only. With cron (times in the machine's zone; this example assumes UTC and maps to the
same ET slots during standard time):

```cron
45 13 * * 1-5  cd /path/to/macro-research-lab && uv run --frozen macro run-scheduled >> data/logs/scheduler.log 2>&1
15 15 * * 1-5  cd /path/to/macro-research-lab && uv run --frozen macro run-scheduled >> data/logs/scheduler.log 2>&1
50 21 * * 1-5  cd /path/to/macro-research-lab && uv run --frozen macro run-scheduled >> data/logs/scheduler.log 2>&1
30 23 * * 1-5  cd /path/to/macro-research-lab && uv run --frozen macro run-scheduled >> data/logs/scheduler.log 2>&1
0  15 * * 6    cd /path/to/macro-research-lab && uv run --frozen macro run-scheduled >> data/logs/scheduler.log 2>&1
```

Windows: not tested. There is no Task Scheduler integration; running `macro run-scheduled` from Task Scheduler
should work in principle but is unverified.

### What each run does
Each run executes `macro run-scheduled`:

1. Refresh the official release calendar (once per ET day).
2. Decide per source (`scheduler.plan`, all decisions logged):
   - a linked release scheduled earlier today (ET) that is not yet observed → fetch;
   - otherwise at most one routine fetch per business day, after the source's usual publication time
     (NY Fed 08:30, BLS/DOL 08:40, Freddie Thursdays 12:15, FOMC page 14:30, ECB 11:00, Treasury 18:00);
   - BEA and Board release XML (`fed_board`) every run (conditional GETs: unchanged files are not re-downloaded);
   - BLS is skipped for the rest of the ET day once BLS reports its daily threshold (its counter may not reset at
     ET midnight, and each refused request may count);
   - Census only when a Census release is due or the last fetch is older than 7 days (large files);
   - BLS is skipped when fewer than 2 queries remain under the daily guard (v1: 25/day minus a margin of 3).
     Because the BLS calendar cannot be fetched automatically, BLS is checked once per business morning.
3. Evaluate hypotheses H1–H3 (a row is appended only when status or evidence changes).
4. On business days, write the daily briefing at the first run at or after 18:00 ET.
5. Evaluate signals every run (new states and forward evaluations appended to `signal_observations` /
   `signal_evaluations`).
6. Write the weekly report, assessment, advisory export (schema v3) and the signals, scenario and cross-asset
   reports at the first run on or after Friday 18:00 ET.
7. Record the run in `job_runs` (`ok`, `partial` if any source failed, `error`, or `skipped` for dry runs).

Reports are timestamped (`research/reports/{daily,weekly,assessments,tensions}/<UTC>-<kind>.md`), never
overwritten, and registered in the `reports` table with a SHA-256. The store is append-only.

Checks: `uv run macro jobs` (recent runs), `uv run macro run-scheduled --dry-run` (decisions without fetching),
`uv run macro status`, and the dashboard's Coverage & provenance page.

## Processes

- The dashboard runs only when started (`uv run macro web`, default port 8501; `--port` to change it). Stop it
  from its own terminal, or by the PID you started.
- The scheduler retries opening the DuckDB file for up to ~2.5 minutes if another process holds it.
- Never stop processes by port number alone; confirm ownership first.

## Rate limits and costs

All sources are free. BLS v1: 25 queries/day (counted per ET day in `api_calls`). A first load of a new BLS
series costs about 6 queries; routine refreshes cost 1. Setting `BLS_API_KEY` (free registration) raises the
limit to 500/day. Avoid `macro refresh --backfill` in loops.

## Manual inputs

- BLS release schedule: save https://www.bls.gov/schedule/news_release/bls.ics from a browser to
  `data/calendars/bls.ics`. It is imported on the next calendar refresh.

## Known deadlines

- **2027-03-31**: the Fed retires DDP preformatted packages. Done in v0.3: the nine series come from the Board's
  release XML files (docs/fed-ddp-migration.md). Remove `sources/fed_ddp.py` and its tests after 2027-07-01.
- **Branch discipline**: the scheduler runs whatever is checked out in this directory, so if you schedule it, keep
  that checkout on a stable branch and develop in a separate clone or worktree.
