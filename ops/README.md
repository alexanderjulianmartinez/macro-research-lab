# ops

The launchd agent is generated, not copied: `uv run macro schedule install` (macOS; see `docs/operations.md`).
It uses the label from `MACRO_LAUNCHD_LABEL` (default `local.macro-research-lab`), runs
`uv run --frozen macro run-scheduled` from the repo root on weekdays 08:45/10:15/16:50/18:30 and Saturday 10:00
(local time; the slots assume America/New_York), and logs to `data/logs/scheduler.log`. Linux users can use the
cron example in `docs/operations.md`.
