"""Assessment and report behaviour on a store loaded with SYNTHETIC test data (never production)."""

from datetime import date, datetime

import pandas as pd

from macro_lab.assessment import METHODOLOGY_VERSION, assess, direction
from macro_lab.registry import BLS_DISCLAIMER, BY_KEY, INDICATORS, Frequency
from macro_lab.report import render
from macro_lab.snapshot import freshness
from macro_lab.store import Obs

T0 = datetime(2026, 12, 1)


def load_synthetic(store, skip: set[str] = frozenset()):
    obs = []
    months = pd.date_range("2020-01-01", "2026-10-01", freq="MS")
    for ind in INDICATORS:
        if ind.key in skip:
            continue
        if ind.frequency == Frequency.MONTHLY:
            base = 4.0 if ind.key == "UNRATE" else 150000.0 if ind.key == "PAYROLLS" else 100.0
            step = 0.0 if ind.key == "UNRATE" else 100.0 if ind.key == "PAYROLLS" else base * 0.002
            obs += [Obs(ind.key, d.date(), base + k * step) for k, d in enumerate(months)]
        elif ind.frequency == Frequency.QUARTERLY:
            obs += [
                Obs(ind.key, d.date(), 100 * 1.005**k)
                for k, d in enumerate(pd.date_range("2016-01-01", "2026-07-01", freq="QS"))
            ]
        elif ind.frequency == Frequency.WEEKLY:
            obs += [
                Obs(ind.key, d.date(), 200000.0 + k)
                for k, d in enumerate(pd.date_range("2024-01-06", "2026-11-28", freq="W-SAT"))
            ]
        elif ind.frequency == Frequency.DAILY:
            obs += [
                Obs(ind.key, d.date(), 4.0 if ind.key == "UST2Y" else 4.5)
                for d in pd.bdate_range("2024-01-01", "2026-11-30")
            ]
        else:
            lo = ind.key == "FFR_LOWER"
            obs += [
                Obs(ind.key, date(2025, 1, 1), 4.0 - 0.25 * lo),
                Obs(ind.key, date(2026, 9, 17), 4.25 - 0.25 * lo),
            ]
    store.write_observations(obs, "synthetic", T0)


def test_assessment_is_deterministic_and_complete(store):
    load_synthetic(store)
    a = assess(store, today=date(2026, 12, 5))
    b = assess(store, today=date(2026, 12, 5))
    assert a["inputs_sha256"] == b["inputs_sha256"]
    assert a["summary"] == b["summary"]
    assert a["methodology_version"] == METHODOLOGY_VERSION
    assert a["advisory_only"] is True
    assert [s["key"] for s in a["sections"]] == [
        "growth",
        "inflation",
        "labor",
        "household",
        "monetary",
        "credit",
        "liquidity",
    ]
    assert all(not s["unsupported"] for s in a["sections"])
    assert all(s["confidence"] in ("low", "medium", "high") for s in a["sections"])
    md = render(a)
    assert BLS_DISCLAIMER in md
    assert "Not an investment recommendation" in md
    assert "latest-vintage" in md


def test_missing_indicator_withholds_conclusions(store):
    load_synthetic(store, skip={"PCE_CORE"})
    a = assess(store, today=date(2026, 12, 5))
    infl = next(s for s in a["sections"] if s["key"] == "inflation")
    assert infl["unsupported"] and not infl["latest"] and not infl["condition"]
    assert "Withheld (missing data)" in render(a)


def test_partial_data_lowers_confidence_and_is_disclosed(store):
    load_synthetic(
        store, skip={"CPI_SHELTER", "CPI_SERV_EX_ENERGY", "CPI_CORE_GOODS", "CPI_ENERGY", "PPI_FD", "ULC"}
    )
    a = assess(store, today=date(2026, 12, 5))
    infl = next(s for s in a["sections"] if s["key"] == "inflation")
    assert infl["confidence"] == "low"
    assert any("Not yet available" in x and "CPI_SHELTER" in x for x in infl["limitations"])


def test_policy_never_called_restrictive_from_real_rate_alone(store):
    load_synthetic(store)
    a = assess(store, today=date(2026, 12, 5))
    mon = next(s for s in a["sections"] if s["key"] == "monetary")
    text = " ".join([mon["condition"], mon["interpretation"], *mon["supporting"]]).lower()
    assert "cannot be established" in text
    assert "policy is restrictive" not in text
    assert any("Backward-looking" in x for x in mon["latest"]) and any(
        "Forward-looking" in x for x in mon["latest"]
    )


def test_as_of_excludes_later_vintages(store):
    load_synthetic(store)
    store.write_observations([Obs("CPI", date(2026, 11, 1), 200.0)], "later", datetime(2026, 12, 20))
    before = assess(store, as_of=datetime(2026, 12, 2))
    after = assess(store)
    assert before["snapshots"]["CPI"]["latest_period"] == "2026-10"
    assert after["snapshots"]["CPI"]["latest_period"] == "2026-11"
    assert before["inputs_sha256"] != after["inputs_sha256"]


def test_direction_rule():
    assert direction(3.6, 2.9) == "accelerating"
    assert direction(2.0, 2.9) == "decelerating"
    assert direction(3.0, 2.9) == "steady"
    assert direction(None, 2.9) is None


def test_freshness_overdue():
    cpi = BY_KEY["CPI"]
    assert freshness(cpi, pd.Timestamp("2026-10-01"), date(2026, 12, 10))[0] == "current"
    assert freshness(cpi, pd.Timestamp("2026-08-01"), date(2026, 12, 10))[0].startswith("overdue")
    assert freshness(BY_KEY["UST2Y"], pd.Timestamp("2026-11-01"), date(2026, 12, 10))[0].startswith("stale")
