"""Latest-reading snapshots with provenance and freshness: shared by CLI, dashboard and assessment."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime

import numpy as np
import pandas as pd

from macro_lab.registry import INDICATORS, SOURCE_NAMES, Frequency, Indicator
from macro_lab.store import Store
from macro_lab.transforms import (
    MEASURES,
    compute,
    missing_periods,
    percentile_rank,
    period_end,
    period_label,
)

GRACE_DAYS = 10


@dataclass
class Snapshot:
    key: str
    name: str
    desk: str
    source: str
    source_name: str
    source_series_id: str
    units: str
    seasonal_adjustment: str
    frequency: str
    available: bool
    latest_period: str | None = None
    latest_period_start: date | None = None
    value: float | None = None
    measures: dict[str, float | None] = field(default_factory=dict)
    previous: dict[str, float | None] = field(default_factory=dict)
    percentile_value: float | None = None
    percentile_yoy: float | None = None
    history_start: str | None = None
    n_periods: int = 0
    missing_recent: list[str] = field(default_factory=list)
    first_seen_at: datetime | None = None
    latest_change_kind: str | None = None
    source_published_at: datetime | None = None
    n_revised_periods: int = 0
    checked_at: datetime | None = None
    freshness: str = "no data"
    next_expected: date | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _f(x) -> float | None:
    if x is None:
        return None
    x = float(x)
    return None if np.isnan(x) else x


def freshness(ind: Indicator, latest_start: pd.Timestamp, today: date) -> tuple[str, date | None]:
    if ind.frequency == Frequency.EVENT:
        return "event-driven", None
    if ind.frequency in (Frequency.DAILY, Frequency.WEEKLY):
        age = (pd.Timestamp(today) - latest_start).days
        limit = 5 if ind.frequency == Frequency.DAILY else 7 + ind.typical_release_lag_days + 4
        return ("current" if age <= limit else f"stale ({age} days old)"), None
    step = pd.DateOffset(months=3 if ind.frequency == Frequency.QUARTERLY else 1)
    next_end = period_end(ind, latest_start + step)
    expected = (next_end + pd.Timedelta(days=ind.typical_release_lag_days)).date()
    if today <= expected + pd.Timedelta(days=GRACE_DAYS).to_pytimedelta():
        return "current", expected
    return f"overdue (next release typically by ~{expected})", expected


def build(
    ind: Indicator, store: Store, as_of: datetime | None = None, today: date | None = None
) -> tuple[Snapshot, pd.DataFrame]:
    today = today or (as_of.date() if as_of else date.today())
    df = store.series(ind.key, as_of=as_of)
    snap = Snapshot(
        key=ind.key,
        name=ind.name,
        desk=ind.desk.value,
        source=ind.source.value,
        source_name=SOURCE_NAMES[ind.source],
        source_series_id=ind.source_series_id,
        units=ind.units,
        seasonal_adjustment=ind.seasonal_adjustment,
        frequency=ind.frequency.value,
        available=not df.empty,
    )
    run = store.last_successful_run(ind.source.value)
    snap.checked_at = None if run is None else run["finished_at"].to_pydatetime()
    if df.empty:
        return snap, pd.DataFrame()
    t = compute(ind, df)
    valid = df.dropna(subset=["value"])
    last = valid.iloc[-1]
    last_ts = pd.Timestamp(last["period"])
    snap.latest_period_start = last_ts.date()
    snap.latest_period = period_label(ind, last_ts)
    snap.value = _f(last["value"])
    snap.first_seen_at = pd.Timestamp(last["observed_at"]).to_pydatetime()
    snap.latest_change_kind = last["change_kind"]
    sp = last["source_published_at"]
    snap.source_published_at = None if pd.isna(sp) else pd.Timestamp(sp).to_pydatetime()
    snap.n_periods = int(valid.shape[0])
    snap.n_revised_periods = int((df["n_vintages"] > 1).sum())
    snap.history_start = period_label(ind, pd.Timestamp(df["period"].iloc[0]))
    # Measures at the latest observed period (for event data: the current step value as of today).
    row_ts = t.index[-1] if ind.frequency == Frequency.EVENT else last_ts
    if row_ts in t.index:
        row = t.loc[row_ts]
        snap.measures = {m.name: _f(row[m.name]) for m in MEASURES[ind.profile]}
        pos = t.index.get_loc(row_ts)
        if pos > 0 and ind.frequency in (Frequency.MONTHLY, Frequency.QUARTERLY):
            prev = t.iloc[pos - 1]
            snap.previous = {
                "value": _f(prev["value"]),
                **{m.name: _f(prev[m.name]) for m in MEASURES[ind.profile]},
            }
    snap.percentile_value = percentile_rank(t["value"], snap.value)
    if "yoy_pct" in t:
        snap.percentile_yoy = percentile_rank(t["yoy_pct"], snap.measures.get("yoy_pct"))
    gaps = missing_periods(ind, df)
    cutoff = (last_ts - pd.DateOffset(months=36)).strftime("%Y-%m")
    snap.missing_recent = [g for g in gaps if g[:7] >= cutoff]
    snap.freshness, snap.next_expected = freshness(ind, last_ts, today)
    return snap, t


def build_all(
    store: Store, as_of: datetime | None = None, today: date | None = None
) -> dict[str, tuple[Snapshot, pd.DataFrame]]:
    return {i.key: build(i, store, as_of, today) for i in INDICATORS}
