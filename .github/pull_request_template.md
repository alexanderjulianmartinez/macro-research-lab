## What and why

## Checks
- [ ] `uv run pytest` and `uv run ruff check . && uv run ruff format --check .` pass
- [ ] Observations stay append-only; no inferred publication times; no synthetic data outside tests
- [ ] New source: terms reviewed and recorded in `docs/data-sources.md` and `DATA_SOURCES.md`; no data files committed
- [ ] Research change: vintage mode stated; baselines where relevant; methodology version bumped if rules changed
- [ ] No claims of predictive power, probabilities without calibration, or investment advice
