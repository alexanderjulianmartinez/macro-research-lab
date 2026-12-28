# CLAUDE.md

Follow `AGENTS.md`. It holds the shared engineering, data-integrity, licensing and research rules for this
repository. Architecture: `ARCHITECTURE.md`.

Quick reference:
- Tests are offline by default (`uv run pytest`). `uv run pytest -m live` calls real sources and spends BLS API
  quota (25 queries/day without a key), so run it sparingly.
- Observations are append-only. Never infer publication times. Never store synthetic data outside temporary test
  directories.
- Verify a source's terms before adding it, and record them in `docs/data-sources.md` and `DATA_SOURCES.md`.
- Make no claims of predictive power and give no probabilities without calibration. This is research software,
  not investment advice.
