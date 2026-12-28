# Contributing

Thanks for your interest in contributing. This is a personal research project that I maintain in my spare time:
- Reviews happen when I can get to them.
- There is no support schedule.
- I may decline changes that don't fit the project's scope.

## Before you start

- Read [AGENTS.md](AGENTS.md). It covers the data-integrity, licensing and research rules, and they apply to every
  change.
- For anything bigger than a fix, open an issue first and describe the change. This matters most for a new data
  source or a new research method.

## Development setup

```bash
uv sync
uv run pytest                     # offline; must pass
uv run ruff check . && uv run ruff format --check .
```

Live tests (`uv run pytest -m live`) call real sources and spend BLS quota. Run only the ones your change touches,
for example `uv run pytest -m live -k ecb`.

## What a good pull request includes

- **One focused change**, with tests. Parsers need a small inline fixture plus a test that malformed input is
  refused.
- **For a new source:**
  - a terms review recorded in `docs/data-sources.md` and `DATA_SOURCES.md`, giving the URL, date, limits,
    attribution and any redistribution limits
  - no data files committed
- **For a research change:**
  - the vintage mode
  - comparison against baselines where relevant
  - a new methodology version if existing rules change
  - no claims of predictive power or investment performance
- **Documentation updates** when behavior changes.

## Good places to start

Issues labelled `good first issue` are small and self-contained. Some areas that would help:
- Linux scheduling helpers (a systemd timer unit generator)
- parser hardening for publishers' format changes
- documentation fixes
- dashboard usability improvements

## Licensing of contributions

By contributing, you agree that your contribution is licensed under the repository's license. Do not submit:
- code you do not have the right to share (for example, employer-owned code)
- data copied from sources whose terms do not allow it
