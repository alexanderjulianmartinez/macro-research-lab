"""Transformation correctness, including calendar gaps (e.g. the October 2025 CPI that was never published)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from macro_lab.registry import BY_KEY
from macro_lab.transforms import compute, missing_periods, sahm


def monthly(values: dict[str, float | None]) -> pd.DataFrame:
    return pd.DataFrame(
        {"period": [date.fromisoformat(k + "-01") for k in values], "value": list(values.values())}
    )


def test_price_index_changes_and_gap_is_not_bridged():
    # 26 months of 1% monthly growth, with 2025-10 absent entirely (row missing, as BLS published no value).
    idx = pd.date_range("2024-01-01", periods=26, freq="MS")
    vals = {d.strftime("%Y-%m"): 100 * 1.01**k for k, d in enumerate(idx) if d.strftime("%Y-%m") != "2025-10"}
    t = compute(BY_KEY["CPI"], monthly(vals))
    assert t.loc["2025-09-01", "mom_pct"] == pytest.approx(1.0)
    assert np.isnan(t.loc["2025-10-01", "value"])
    assert np.isnan(t.loc["2025-11-01", "mom_pct"])  # would be ~2.01% if computed by row offset
    assert np.isnan(t.loc["2025-10-01", "yoy_pct"])
    assert t.loc["2025-12-01", "yoy_pct"] == pytest.approx((1.01**12 - 1) * 100)
    assert t.loc["2025-12-01", "ann3m_pct"] == pytest.approx(
        (1.01**12 - 1) * 100
    )  # 3 months ending Dec span Sep..Dec
    assert np.isnan(t.loc["2026-01-01", "ann3m_pct"])  # Jan vs Oct: Oct missing
    assert missing_periods(BY_KEY["CPI"], monthly(vals)) == ["2025-10"]


def test_null_source_value_counts_as_missing():
    vals = {"2025-08": 100.0, "2025-09": 101.0, "2025-10": None, "2025-11": 103.0}
    t = compute(BY_KEY["CPI"], monthly(vals))
    assert np.isnan(t.loc["2025-11-01", "mom_pct"])
    assert missing_periods(BY_KEY["CPI"], monthly(vals)) == ["2025-10"]


def test_quarterly_saar():
    df = pd.DataFrame(
        {
            "period": [
                date(2025, 1, 1),
                date(2025, 4, 1),
                date(2025, 7, 1),
                date(2025, 10, 1),
                date(2026, 1, 1),
            ],
            "value": [100.0, 101.0, 101.0, 102.0, 104.0],
        }
    )
    t = compute(BY_KEY["GDP"], df)
    assert t.loc["2025-04-01", "qoq_saar_pct"] == pytest.approx((1.01**4 - 1) * 100)
    assert t.loc["2026-01-01", "yoy_pct"] == pytest.approx(4.0)


def test_payroll_changes():
    t = compute(
        BY_KEY["PAYROLLS"],
        monthly({"2026-01": 1000.0, "2026-02": 1100.0, "2026-03": 1150.0, "2026-04": 1150.0}),
    )
    assert t["mom_chg"].tolist()[1:] == [100.0, 50.0, 0.0]
    assert t.loc["2026-04-01", "avg3m_chg"] == pytest.approx(50.0)


def test_sahm_rule():
    u = pd.Series([4.0] * 15 + [4.3, 4.6, 4.9], index=pd.date_range("2024-01-01", periods=18, freq="MS"))
    s = sahm(u)
    assert s.iloc[-1] == pytest.approx((4.3 + 4.6 + 4.9) / 3 - 4.0)
    assert s.iloc[14] == pytest.approx(0.0)


def test_daily_yield_change_uses_calendar_asof():
    df = pd.DataFrame(
        {"period": [date(2026, 1, 2), date(2026, 1, 30), date(2026, 2, 2)], "value": [4.00, 4.10, 4.25]}
    )
    t = compute(BY_KEY["UST2Y"], df)
    # 2026-02-02 vs last value on/before 2026-01-02 -> 4.00
    assert t.loc["2026-02-02", "chg_1m_bp"] == pytest.approx(25.0)
    assert np.isnan(t.loc["2026-01-30", "chg_1m_bp"])  # before history start


def test_policy_rate_is_step_function():
    df = pd.DataFrame({"period": [date(2026, 1, 1), date(2026, 3, 1)], "value": [4.0, 4.25]})
    t = compute(BY_KEY["FFR_UPPER"], df)
    assert t.loc["2026-02-15", "value"] == 4.0
    assert t.loc["2026-06-15", "chg_3m_bp"] == pytest.approx(0.0)
    assert t.loc["2026-04-15", "chg_3m_bp"] == pytest.approx(25.0)
