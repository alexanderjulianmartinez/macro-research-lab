"""Deterministic indicator transformations.

Rules:
- Rates of change are computed on a full calendar (monthly/quarterly), never by row offset, so a missing
  observation yields a missing change instead of silently spanning two periods.
- Which measures exist depends on the indicator's profile (units, frequency, seasonal adjustment).
- Percentages are expressed in percent (2.5 = 2.5%), rate changes in percentage points or basis points.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from macro_lab.registry import Frequency, Indicator, Profile


@dataclass(frozen=True)
class Measure:
    name: str
    label: str
    unit: str


M_VALUE = Measure("value", "Level", "")
MEASURES: dict[Profile, list[Measure]] = {
    Profile.PRICE_INDEX: [
        Measure("mom_pct", "m/m % change", "%"),
        Measure("ann3m_pct", "3-month annualized %", "%"),
        Measure("ann6m_pct", "6-month annualized %", "%"),
        Measure("yoy_pct", "y/y % change", "%"),
    ],
    Profile.LEVEL_M: [
        Measure("mom_pct", "m/m % change", "%"),
        Measure("ann3m_pct", "3-month annualized %", "%"),
        Measure("yoy_pct", "y/y % change", "%"),
    ],
    Profile.LEVEL_Q: [
        Measure("qoq_saar_pct", "q/q % change, annualized", "%"),
        Measure("yoy_pct", "y/y % change (4 quarters)", "%"),
    ],
    Profile.EMPLOYMENT_COUNT: [
        Measure("mom_chg", "m/m net change (thousands)", "k"),
        Measure("avg3m_chg", "3-month average net change (thousands)", "k"),
        Measure("yoy_pct", "y/y % change", "%"),
    ],
    Profile.WAGE: [
        Measure("mom_pct", "m/m % change", "%"),
        Measure("ann3m_pct", "3-month annualized %", "%"),
        Measure("yoy_pct", "y/y % change", "%"),
    ],
    Profile.RATE: [
        Measure("chg_1m_pp", "1-month change (pp)", "pp"),
        Measure("chg_3m_pp", "3-month change (pp)", "pp"),
        Measure("chg_12m_pp", "12-month change (pp)", "pp"),
        Measure("avg3m", "3-month average", "%"),
        Measure("sahm_pp", "Sahm rule indicator (pp; uses available months across gaps)", "pp"),
    ],
    Profile.ACTIVITY_COUNT: [
        Measure("mom_pct", "m/m % change", "%"),
        Measure("avg3m", "3-month average level", ""),
        Measure("yoy_pct", "y/y % change of 3-month average", "%"),
    ],
    Profile.RATIO: [
        Measure("chg_1m_pp", "1-month change", "pp"),
        Measure("chg_3m_pp", "3-month change", "pp"),
        Measure("chg_12m_pp", "12-month change", "pp"),
        Measure("avg3m", "3-month average", ""),
    ],
    Profile.RATIO_Q: [
        Measure("chg_1q_pp", "Change vs prior quarter", "pp"),
        Measure("chg_4q_pp", "Change vs 4 quarters earlier", "pp"),
    ],
    Profile.CONTRIBUTION_Q: [
        Measure("avg4q", "4-quarter average contribution", "pp"),
    ],
    Profile.WEEKLY_COUNT: [
        Measure("avg4w", "4-week average", ""),
        Measure("chg_13w_pct", "4-week average vs 13 weeks earlier, %", "%"),
        Measure("yoy_pct", "4-week average y/y %", "%"),
    ],
    Profile.WEEKLY_BALANCE: [
        Measure("chg_4w", "Change over 4 weeks", "$mn"),
        Measure("chg_13w", "Change over 13 weeks", "$mn"),
        Measure("chg_52w", "Change over 52 weeks", "$mn"),
        Measure("yoy_pct", "y/y % change", "%"),
    ],
    Profile.YIELD_DAILY: [
        Measure("chg_1m_bp", "Change vs 1 month earlier (bp)", "bp"),
        Measure("chg_3m_bp", "Change vs 3 months earlier (bp)", "bp"),
        Measure("chg_12m_bp", "Change vs 12 months earlier (bp)", "bp"),
        Measure("avg_1m", "Trailing 1-month average", "%"),
    ],
    Profile.INDEX_DAILY: [
        Measure("chg_1m", "Change vs 1 month earlier (index points)", "pts"),
        Measure("chg_3m", "Change vs 3 months earlier (index points)", "pts"),
        Measure("chg_12m", "Change vs 12 months earlier (index points)", "pts"),
        Measure("avg_1m", "Trailing 1-month average", "level"),
    ],
    Profile.FX_DAILY: [
        Measure("chg_1m_pct", "% change vs 1 month earlier", "%"),
        Measure("chg_3m_pct", "% change vs 3 months earlier", "%"),
        Measure("chg_12m_pct", "% change vs 12 months earlier", "%"),
        Measure("avg_1m", "Trailing 1-month average", "level"),
    ],
    Profile.POLICY_RATE: [
        Measure("chg_3m_bp", "Change vs 3 months earlier (bp)", "bp"),
        Measure("chg_12m_bp", "Change vs 12 months earlier (bp)", "bp"),
    ],
}


def measures_for(ind: Indicator) -> list[Measure]:
    return [M_VALUE, *MEASURES[ind.profile]]


def to_series(df: pd.DataFrame) -> pd.Series:
    """Store frame (period, value) -> float Series on a DatetimeIndex. NULL values stay NaN."""
    if df.empty:
        return pd.Series(dtype=float)
    s = pd.Series(df["value"].astype(float).to_numpy(), index=pd.DatetimeIndex(pd.to_datetime(df["period"])))
    return s.sort_index()


def on_calendar(s: pd.Series, freq: Frequency) -> pd.Series:
    """Reindex a monthly/quarterly series to every period between first and last observation."""
    if s.empty:
        return s
    rule = {Frequency.MONTHLY: "MS", Frequency.QUARTERLY: "QS"}[freq]
    return s.reindex(pd.date_range(s.index.min(), s.index.max(), freq=rule))


def _pct(s: pd.Series, n: int) -> pd.Series:
    return (s / s.shift(n) - 1.0) * 100.0


def _annualized(s: pd.Series, n: int, periods_per_year: int) -> pd.Series:
    return ((s / s.shift(n)) ** (periods_per_year / n) - 1.0) * 100.0


def _asof_change(s: pd.Series, months: int, scale: float) -> pd.Series:
    """Change vs. the last available value on or before the same date `months` earlier."""
    s = s.dropna()
    past = s.reindex(s.index - pd.DateOffset(months=months), method="ffill")
    out = (s.to_numpy() - past.to_numpy()) * scale
    out[s.index - pd.DateOffset(months=months) < s.index.min()] = np.nan
    return pd.Series(out, index=s.index)


def _asof_past(s: pd.Series, weeks: int, tolerance_days: int = 3) -> pd.Series:
    """Value on the same weekday `weeks` earlier (within a few days), NaN if not observed."""
    s = s.dropna()
    target = s.index - pd.Timedelta(weeks=weeks)
    past = s.reindex(target, method="nearest", tolerance=pd.Timedelta(days=tolerance_days))
    return pd.Series(past.to_numpy(), index=s.index)


def _asof_diff(s: pd.Series, weeks: int) -> pd.Series:
    return (s.dropna() - _asof_past(s, weeks)).reindex(s.index)


def _asof_pct(s: pd.Series, weeks: int) -> pd.Series:
    return ((s.dropna() / _asof_past(s, weeks) - 1.0) * 100.0).reindex(s.index)


def sahm(unrate_monthly: pd.Series) -> pd.Series:
    """Sahm (2019): 3-month average unemployment rate minus its minimum over the prior 12 months.

    Gap tolerance: where a month is missing (e.g. October 2025, not collected during the federal funding lapse)
    the 3-month average uses the available months (min 2 of 3) and the prior-12-month minimum needs 9 of 12.
    Reports flag series with missing months so this approximation is visible.
    """
    avg3 = unrate_monthly.rolling(3, min_periods=2).mean()
    prior_min = avg3.shift(1).rolling(12, min_periods=9).min()
    return avg3 - prior_min


def policy_step(s: pd.Series, end: pd.Timestamp | None = None) -> pd.Series:
    """Decision events -> daily step series (a target applies from its effective date until changed)."""
    if s.empty:
        return s
    end = end or pd.Timestamp.today().normalize()
    idx = pd.date_range(s.index.min(), max(end, s.index.max()), freq="D")
    return s.reindex(idx, method="ffill")


def compute(ind: Indicator, df: pd.DataFrame) -> pd.DataFrame:
    """All measures for an indicator, indexed by period. Column `value` is the stored level."""
    raw = to_series(df)
    p = ind.profile
    if p in (
        Profile.PRICE_INDEX,
        Profile.LEVEL_M,
        Profile.WAGE,
        Profile.EMPLOYMENT_COUNT,
        Profile.RATE,
        Profile.RATIO,
        Profile.ACTIVITY_COUNT,
    ):
        s = on_calendar(raw, Frequency.MONTHLY)
        out = pd.DataFrame({"value": s})
        if p in (Profile.PRICE_INDEX, Profile.LEVEL_M, Profile.WAGE):
            out["mom_pct"] = _pct(s, 1)
            out["ann3m_pct"] = _annualized(s, 3, 12)
            if p == Profile.PRICE_INDEX:
                out["ann6m_pct"] = _annualized(s, 6, 12)
            out["yoy_pct"] = _pct(s, 12)
        elif p == Profile.EMPLOYMENT_COUNT:
            out["mom_chg"] = s.diff(1)
            out["avg3m_chg"] = out["mom_chg"].rolling(3, min_periods=3).mean()
            out["yoy_pct"] = _pct(s, 12)
        elif p == Profile.ACTIVITY_COUNT:
            out["mom_pct"] = _pct(s, 1)
            out["avg3m"] = s.rolling(3, min_periods=3).mean()
            out["yoy_pct"] = _pct(out["avg3m"], 12)
        elif p == Profile.RATIO:
            out["chg_1m_pp"] = s.diff(1)
            out["chg_3m_pp"] = s.diff(3)
            out["chg_12m_pp"] = s.diff(12)
            out["avg3m"] = s.rolling(3, min_periods=3).mean()
        else:  # RATE (unemployment rate)
            out["chg_1m_pp"] = s.diff(1)
            out["chg_3m_pp"] = s.diff(3)
            out["chg_12m_pp"] = s.diff(12)
            out["avg3m"] = s.rolling(3, min_periods=3).mean()
            out["sahm_pp"] = sahm(s)
        return out
    if p == Profile.LEVEL_Q:
        s = on_calendar(raw, Frequency.QUARTERLY)
        return pd.DataFrame({"value": s, "qoq_saar_pct": _annualized(s, 1, 4), "yoy_pct": _pct(s, 4)})
    if p in (Profile.RATIO_Q, Profile.CONTRIBUTION_Q):
        s = on_calendar(raw, Frequency.QUARTERLY)
        if p == Profile.RATIO_Q:
            return pd.DataFrame({"value": s, "chg_1q_pp": s.diff(1), "chg_4q_pp": s.diff(4)})
        return pd.DataFrame({"value": s, "avg4q": s.rolling(4, min_periods=4).mean()})
    if p in (Profile.WEEKLY_COUNT, Profile.WEEKLY_BALANCE):
        s = raw.dropna()
        out = pd.DataFrame({"value": s})
        if p == Profile.WEEKLY_COUNT:
            # 4-week average needs 4 consecutive weekly observations (no gap longer than 8 days).
            consecutive = s.index.to_series().diff().dt.days.le(8).astype(int).rolling(3).sum().eq(3)
            out["avg4w"] = s.rolling(4).mean().where(consecutive)
            out["chg_13w_pct"] = _asof_pct(out["avg4w"], weeks=13)
            out["yoy_pct"] = _asof_pct(out["avg4w"], weeks=52)
        else:
            out["chg_4w"] = _asof_diff(s, weeks=4)
            out["chg_13w"] = _asof_diff(s, weeks=13)
            out["chg_52w"] = _asof_diff(s, weeks=52)
            out["yoy_pct"] = _asof_pct(s, weeks=52)
        return out
    if p == Profile.FX_DAILY:
        s = raw.dropna()
        out = pd.DataFrame({"value": s})
        for m in (1, 3, 12):
            past = s - _asof_change(s, m, 1.0)
            out[f"chg_{m}m_pct"] = (s / past - 1.0) * 100
        out["avg_1m"] = s.rolling("30D").mean()
        return out
    if p == Profile.INDEX_DAILY:
        s = raw.dropna()
        out = pd.DataFrame({"value": s})
        for m in (1, 3, 12):
            out[f"chg_{m}m"] = _asof_change(s, m, 1.0)
        out["avg_1m"] = s.rolling("30D").mean()
        return out
    if p == Profile.YIELD_DAILY:
        s = raw.dropna()
        out = pd.DataFrame({"value": s})
        out["chg_1m_bp"] = _asof_change(s, 1, 100)
        out["chg_3m_bp"] = _asof_change(s, 3, 100)
        out["chg_12m_bp"] = _asof_change(s, 12, 100)
        out["avg_1m"] = s.rolling("30D").mean()
        return out
    if p == Profile.POLICY_RATE:
        s = policy_step(raw.dropna())
        out = pd.DataFrame({"value": s})
        out["chg_3m_bp"] = _asof_change(s, 3, 100)
        out["chg_12m_bp"] = _asof_change(s, 12, 100)
        return out
    raise ValueError(f"No transform profile {p}")


def percentile_rank(history: pd.Series, value: float) -> float | None:
    """Percent of non-missing historical values <= value (inclusive of the value itself)."""
    h = history.dropna()
    if h.empty or value is None or np.isnan(value):
        return None
    return float((h <= value).mean() * 100.0)


def missing_periods(ind: Indicator, df: pd.DataFrame) -> list[str]:
    """Calendar periods inside the series' span with no value (gap or source-reported NULL)."""
    if ind.frequency not in (Frequency.MONTHLY, Frequency.QUARTERLY) or df.empty:
        return []
    s = on_calendar(to_series(df), ind.frequency)
    fmt = "%Y-%m" if ind.frequency == Frequency.MONTHLY else "%Y-Q"
    out = []
    for ts in s[s.isna()].index:
        out.append(
            ts.strftime(fmt) + (str((ts.month - 1) // 3 + 1) if ind.frequency == Frequency.QUARTERLY else "")
        )
    return out


def period_label(ind: Indicator, ts: pd.Timestamp) -> str:
    if ind.frequency == Frequency.WEEKLY:
        return ts.strftime("%Y-%m-%d")
    if ind.frequency == Frequency.QUARTERLY:
        return f"{ts.year}-Q{(ts.month - 1) // 3 + 1}"
    if ind.frequency == Frequency.MONTHLY:
        return ts.strftime("%Y-%m")
    return ts.strftime("%Y-%m-%d")


def period_end(ind: Indicator, ts: pd.Timestamp) -> pd.Timestamp:
    if ind.frequency == Frequency.QUARTERLY:
        return ts + pd.offsets.QuarterEnd(0)
    if ind.frequency == Frequency.MONTHLY:
        return ts + pd.offsets.MonthEnd(0)
    return ts
