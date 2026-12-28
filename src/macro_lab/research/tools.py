"""Reusable analysis tools: aligned frames, episodes, event studies, lead/lag, OLS with HAC errors, sensitivity."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from macro_lab.registry import BY_KEY
from macro_lab.store import Store
from macro_lab.transforms import MEASURES, compute

# NBER US business cycle reference dates (quarterly peak, trough), from
# https://www.nber.org/research/data/us-business-cycle-expansions-and-contractions (reference data, not ingested).
NBER_RECESSIONS_Q = [
    ("1948-10-01", "1949-10-01"),
    ("1953-04-01", "1954-04-01"),
    ("1957-07-01", "1958-04-01"),
    ("1960-04-01", "1961-01-01"),
    ("1969-10-01", "1970-10-01"),
    ("1973-10-01", "1975-01-01"),
    ("1980-01-01", "1980-07-01"),
    ("1981-07-01", "1982-10-01"),
    ("1990-07-01", "1991-01-01"),
    ("2001-01-01", "2001-10-01"),
    ("2007-10-01", "2009-04-01"),
    ("2019-10-01", "2020-04-01"),
]


def recession_quarters() -> pd.DatetimeIndex:
    idx = [pd.date_range(a, b, freq="QS") for a, b in NBER_RECESSIONS_Q]
    return idx[0].append(idx[1:])


def frame(store: Store, key: str) -> pd.DataFrame:
    """Transformed latest-vintage frame for a registry key (empty if not stored)."""
    s = store.series(key)
    ind = BY_KEY[key]
    if s.empty:
        # Same columns as a populated frame, so callers can select measures and get empty series.
        cols = ["value", *(m.name for m in MEASURES[ind.profile] if m.name != "value")]
        return pd.DataFrame(columns=cols, index=pd.DatetimeIndex([], name="period"), dtype=float)
    return compute(ind, s)


def to_quarterly(s: pd.Series, how: str = "mean") -> pd.Series:
    s = s.dropna()
    if s.empty:
        return s
    q = s.resample("QS")
    out = q.mean() if how == "mean" else q.last()
    counts = q.count()
    expected = 3 if (s.index.to_series().diff().dt.days.median() or 31) > 20 else None
    if expected:
        out = out[counts >= expected]  # complete quarters only
    return out


def yoy(s: pd.Series, periods: int) -> pd.Series:
    return (s / s.shift(periods) - 1) * 100


def episodes(mask: pd.Series, min_len: int = 1) -> list[tuple[pd.Timestamp, pd.Timestamp, int]]:
    """Contiguous runs of True as (start, end, length)."""
    out, start, prev, n = [], None, None, 0
    for ts, v in mask.fillna(False).items():
        if v and start is None:
            start, n = ts, 1
        elif v:
            n += 1
        if not v and start is not None:
            if n >= min_len:
                out.append((start, prev, n))
            start, n = None, 0
        prev = ts
    if start is not None and n >= min_len:
        out.append((start, prev, n))
    return out


def forward_change(s: pd.Series, horizon: int) -> pd.Series:
    """Value `horizon` steps ahead minus current value (aligned to the current date)."""
    return s.shift(-horizon) - s


def event_study(outcome: pd.Series, event_dates: list[pd.Timestamp], horizons: list[int]) -> pd.DataFrame:
    """Mean/median outcome change after events vs the unconditional distribution of the same change."""
    rows = []
    for h in horizons:
        fc = forward_change(outcome, h).dropna()
        ev = fc[fc.index.isin(event_dates)]
        rows.append(
            {
                "horizon": h,
                "n_events": len(ev),
                "event_mean": ev.mean() if len(ev) else np.nan,
                "event_median": ev.median() if len(ev) else np.nan,
                "all_mean": fc.mean(),
                "all_median": fc.median(),
                "n_all": len(fc),
                "share_events_above_all_median": (ev > fc.median()).mean() if len(ev) else np.nan,
            }
        )
    return pd.DataFrame(rows)


def lead_lag(x: pd.Series, y: pd.Series, lags: range) -> pd.DataFrame:
    """corr(x_t, y_{t+k}) for k in lags (positive k: x leads y)."""
    df = pd.concat({"x": x, "y": y}, axis=1).dropna()
    rows = []
    for k in lags:
        pair = pd.concat({"x": df["x"], "y": df["y"].shift(-k)}, axis=1).dropna()
        rows.append(
            {"lead_of_x": k, "corr": pair["x"].corr(pair["y"]) if len(pair) > 3 else np.nan, "n": len(pair)}
        )
    return pd.DataFrame(rows)


@dataclass
class OLSResult:
    params: dict[str, float]
    se_hac: dict[str, float]
    t: dict[str, float]
    p: dict[str, float]
    n: int
    r2: float
    lags: int

    def table(self) -> pd.DataFrame:
        return pd.DataFrame({"coef": self.params, "se_hac": self.se_hac, "t": self.t, "p_approx": self.p})


def ols_hac(y: pd.Series, X: pd.DataFrame, lags: int | None = None) -> OLSResult:
    """OLS with Newey-West (Bartlett) standard errors; p-values from the normal approximation."""
    df = pd.concat([y.rename("__y"), X], axis=1).dropna()
    yv = df["__y"].to_numpy(float)
    Xv = np.column_stack([np.ones(len(df)), df[X.columns].to_numpy(float)])
    names = ["const", *X.columns]
    n, k = Xv.shape
    lags = lags if lags is not None else int(math.floor(4 * (n / 100) ** (2 / 9)))
    beta, *_ = np.linalg.lstsq(Xv, yv, rcond=None)
    u = yv - Xv @ beta
    xtx_inv = np.linalg.inv(Xv.T @ Xv)
    S = (Xv * u[:, None]).T @ (Xv * u[:, None])
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        G = (Xv[L:] * u[L:, None]).T @ (Xv[:-L] * u[:-L, None])
        S += w * (G + G.T)
    cov = xtx_inv @ S @ xtx_inv
    se = np.sqrt(np.diag(cov))
    t = beta / se
    p = [math.erfc(abs(x) / math.sqrt(2)) for x in t]
    r2 = 1 - (u @ u) / ((yv - yv.mean()) @ (yv - yv.mean()))
    return OLSResult(
        dict(zip(names, beta, strict=True)),
        dict(zip(names, se, strict=True)),
        dict(zip(names, t, strict=True)),
        dict(zip(names, p, strict=True)),
        n,
        float(r2),
        lags,
    )


def describe(s: pd.Series) -> dict:
    s = s.dropna()
    if s.empty:
        return {"n": 0}
    return {
        "n": len(s),
        "mean": s.mean(),
        "median": s.median(),
        "std": s.std(),
        "p10": s.quantile(0.1),
        "p90": s.quantile(0.9),
        "min": s.min(),
        "max": s.max(),
    }


def fmt_period(ts: pd.Timestamp, freq: str = "Q") -> str:
    return f"{ts.year}-Q{(ts.month - 1) // 3 + 1}" if freq == "Q" else f"{ts:%Y-%m}"
