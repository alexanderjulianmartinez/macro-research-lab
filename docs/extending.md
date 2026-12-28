# Extending Macro Research Lab

Every extension follows the same path: **registry → adapter → ingest → transforms → research → output**. Read
`AGENTS.md` first. The integrity and licensing rules there apply to every change.

## Add an indicator from a source that is already supported

Most new series are a single registry entry. For example, a BLS series:

```python
# src/macro_lab/registry.py: append to the INDICATORS list
Indicator(
    key="CPI_FOOD_HOME",
    name="CPI: food at home",
    desk=Desk.INFLATION,
    source=Source.BLS,
    source_series_id="CUSR0000SAF11",  # the publisher's own ID
    frequency=Frequency.MONTHLY,
    units="Index 1982-84=100",
    seasonal_adjustment="Seasonally adjusted",
    profile=Profile.PRICE_INDEX,  # m/m, 3m/6m annualized, y/y
    typical_release_lag_days=12,  # only used to flag overdue releases
    source_url="https://data.bls.gov/timeseries/CUSR0000SAF11",
    meaning="Grocery prices paid by urban consumers.",
    notes="Volatile; weather and commodity driven.",
)
```

Then:
- run `uv run macro refresh -s bls`
- check the series with `uv run macro series CPI_FOOD_HOME`
- regenerate the catalogue with `uv run macro indicators --markdown > docs/indicators.md`

A new BLS series costs about 6 of the 25 daily v1 queries on its first load.

The assessment rules use fixed key lists, so a new indicator does not change any assessment. Add it to a desk rule
only on purpose, and bump `METHODOLOGY_VERSION` when you do.

## Add a data source (worked example: Treasury Fiscal Data)

`src/macro_lab/sources/fiscaldata.py` is a complete adapter that has not been registered. It reads the Daily
Treasury Statement's Treasury General Account balance. It shows each step:

1. **Terms first.** The module docstring quotes the licence ("offered free, without restriction…"), says no key is
   needed, and gives the attribution text. Record the same facts in `docs/data-sources.md` and `DATA_SOURCES.md`.
2. **A pure parser that refuses surprises.** `parse_operating_cash(rows)` maps three historical account labels to
   the right column. It raises `SourceError` in each of these cases:
   - the layout changes
   - a value is missing
   - two rows for the same day disagree

   It returns `Obs(series_key, period, value)` and does no I/O.
3. **`fetch(store, backfill)`.** It does the following:
   - Picks a start date: full history on first contact, otherwise the last stored period minus 14 days, so recent
     revisions are seen.
   - Uses `http.client()` / `http.request()`, which send the generic user agent and retry with bounds.
   - Archives each raw page with `archive_raw()`.
   - Returns a `FetchResult`.
4. **Register it:**
   - add `Source.FISCALDATA = "fiscaldata"` with entries in `SOURCE_NAMES` and `ATTRIBUTION`
   - add the indicator (`TGA_DAILY`, millions of dollars, daily)
   - add `Source.FISCALDATA: fiscaldata.fetch` to `ingest.FETCHERS`
   - add a publication window to `scheduler.DAILY_WINDOW` (DTS data appear around 16:00 ET the next business day)
5. **Tests** (see `tests/test_fed_migration.py` for the existing DTS tests):
   - parse a few inline rows in each historical layout
   - assert that a conflicting duplicate raises
   - assert the registry entry resolves
   - mark any network check `@pytest.mark.live`

`store.write_observations` handles idempotency and revisions, so adapters never decide what is new or revised.

If a publisher supports `ETag` or `Last-Modified`, use `store.cache_get(url)` / `store.cache_put(...)` and set
`FetchResult.not_modified` on a 304 (see `sources/bea.py` and `sources/board_files.py`). If a source has several files and one fails,
append to `FetchResult.errors`: the good parts are stored and the run is marked `partial`.

## Add a geography

International series are ordinary indicators on the `G. International` desk, with the publisher's code in
`source_series_id`. To add a country to the comparative global view, add a column to `ECONOMIES` in
`global_view.py`, and fill one `Cell` for each concept in `CONCEPTS`. A concept without a permitted source gets an
`unavailable` reason instead of a substitute. Read the comparability note on each concept before mapping a series
to it. Similar-looking measures, for example unemployment definitions or core inflation, often differ.

## Add a transformation

Transforms are chosen per series through `Profile`. To add one:
- add a member to `Profile` in `registry.py`
- list its measures in `transforms.MEASURES` (name, label, unit)
- add a branch in `transforms.compute()`

For example, `INDEX_DAILY` was added for the OFR stress index, so changes are reported in index points rather than
basis points. Test the new profile on a short synthetic series where you can work out the expected numbers by hand.

## Add a study

A study is a function `Store -> StudyResult` (`research/framework.py`):

```python
from macro_lab.research import tools as T
from macro_lab.research.framework import Finding, Study, StudyResult

STUDY = Study(
    study_id="claims-vs-unemployment",
    title="Initial claims around unemployment turning points",
    question="How do 4-week average claims move in the 6 months before unemployment turns up?",
    window=("1967-01-01", "latest"),
    vintage_mode="latest",  # say so: this is revised history, not real-time
    methodology_version="claims-study-v1",
    indicators=("CLAIMS_INITIAL", "UNRATE"),
)


def study_claims(store) -> StudyResult:
    claims = T.frame(store, "CLAIMS_INITIAL")  # empty frame with the same columns if not loaded
    ...
    return StudyResult(
        STUDY,
        summary="...",
        findings=[Finding("...", ["table:episodes"])],
        tables={"episodes": df},
        limitations=["Latest-vintage data; claims revise little."],
    )
```

Register it in `research/studies.ALL` and run `uv run macro study <id> --no-save` while iterating. Persisting
writes a timestamped file and never overwrites an earlier result.

Fix thresholds before looking at outcomes, compare against a simple baseline, and report sample sizes and the
number of independent episodes.

## Add a signal

Signals live in `signals.py`. Each one needs:
- a `SignalDef`: rule, rationale, horizon, invalidation condition, validation status
- an evaluator decorated with `@_register(defn)` that returns a `SignalReading` with evidence and contradictions
- optionally, an outcome function in `OUTCOMES` for forward evaluation

New signals start as `experimental` or `descriptive` with status `unvalidated`. Only evaluation against baselines
on later data can change that.

## Add a dashboard section

`dashboard/app.py` is a single Streamlit script:
- To add a section, add its name to `PAGES` and an `elif page == "...":` branch.
- Read data through the cached `load()` function, which opens the store read-only.
- Reuse the renderers in `report.py` and `research_reports.py` rather than formatting numbers in the page.

## Add an export record

`export.py` is a strict pydantic model (`extra="forbid"`). A new record type is a new builder function that
returns records with:
- `content_class`
- evidence references
- freshness and expiry
- `allocation_use` (`never_direct` or `context_only`)

Adding a field is a schema change:
1. Bump `SCHEMA_VERSION`.
2. Regenerate the JSON Schema under `docs/schemas/`.
3. Keep the tests that assert there are no trade or allocation fields.

## Tests to run

```bash
uv run pytest                          # everything offline
uv run pytest -k fiscaldata            # one area
uv run pytest -m live -k <source>      # one live source, sparingly
uv run ruff check . && uv run ruff format --check .
```
