"""v0.3: research tools, framework persistence, signals, scenarios, cross-asset, revision study, FX profile.

All data here is SYNTHETIC and lives in a temporary store (see conftest.py)."""

import json
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest
from test_assessment import load_synthetic

from macro_lab import cross_asset, scenarios, signals
from macro_lab import vintages as V
from macro_lab.registry import BY_KEY, Profile
from macro_lab.research import framework, studies
from macro_lab.research import tools as T
from macro_lab.research.revisions import study_revisions
from macro_lab.transforms import compute


# ---------------------------------------------------------------- tools
def test_episodes_and_event_study():
    idx = pd.date_range("2000-01-01", periods=10, freq="QS")
    mask = pd.Series([0, 1, 1, 0, 0, 1, 0, 1, 1, 1], index=idx).astype(bool)
    eps = T.episodes(mask)
    assert [(n) for _, _, n in eps] == [2, 1, 3] and eps[0][0] == idx[1]
    y = pd.Series(np.arange(10.0), index=idx)
    es = T.event_study(y, [idx[1], idx[5]], [2])
    assert es.loc[0, "n_events"] == 2 and es.loc[0, "event_mean"] == 2.0 and es.loc[0, "all_mean"] == 2.0


def test_ols_hac_recovers_slope():
    rng = np.random.default_rng(0)
    x = pd.Series(rng.normal(size=400))
    y = 1.0 + 2.0 * x + pd.Series(rng.normal(scale=0.1, size=400))
    r = T.ols_hac(y, x.to_frame("x"))
    assert abs(r.params["x"] - 2.0) < 0.02 and abs(r.params["const"] - 1.0) < 0.02 and r.r2 > 0.99
    assert r.p["x"] < 1e-6


def test_to_quarterly_requires_complete_quarters():
    s = pd.Series(1.0, index=pd.date_range("2020-01-01", "2020-05-01", freq="MS"))
    q = T.to_quarterly(s)
    assert list(q.index) == [pd.Timestamp("2020-01-01")]  # Q2 has only two months


def test_fx_profile_reports_percent_changes():
    days = pd.bdate_range("2025-01-01", "2026-01-31")
    raw = pd.DataFrame({"period": days, "value": np.linspace(1.0, 1.1, len(days))})
    f = compute(BY_KEY["EURUSD"], raw)
    assert BY_KEY["EURUSD"].profile == Profile.FX_DAILY
    assert {"chg_1m_pct", "chg_3m_pct", "chg_12m_pct", "avg_1m"} <= set(f.columns)
    last = f.iloc[-1]
    assert 0 < last["chg_12m_pct"] < 11 and np.isnan(f["chg_12m_pct"].iloc[0])


# ---------------------------------------------------------------- framework persistence (append-only)
def test_framework_persist_is_append_only(store, tmp_path, monkeypatch):
    monkeypatch.setattr(framework, "studies_dir", lambda: tmp_path / "studies")
    st = framework.Study("t", "Test", "Q?", ("a", "b"), "latest", "m1", ("GDP",))
    r = framework.StudyResult(st, "summary", tables={"x": pd.DataFrame({"a": [1.5]})}, inputs_sha256="0" * 64)
    p1, p2 = framework.persist(store, r), framework.persist(store, r)
    assert p1 != p2 and (tmp_path / "studies").exists()
    n = store.con.execute("SELECT count(*) FROM research_results WHERE study_id='t'").fetchone()[0]
    assert n == 2
    text = framework.render(r, "now")
    assert "Descriptive historical analysis" in text and "not evidence of predictive power" in text


def test_studies_run_on_synthetic_store(store):
    load_synthetic(store)
    for key in ("A", "B", "C", "D"):
        r = studies.ALL[key](store)
        assert r.limitations and r.inputs_sha256 and r.study.vintage_mode == "latest"
        assert all("predict" not in f.text.lower() or "not" in f.text.lower() for f in r.findings)


# ---------------------------------------------------------------- signals
def test_signals_definitions_and_append_only_recording(store):
    load_synthetic(store)
    for d in signals.DEFS.values():
        assert (
            d.trigger and d.invalidation and d.horizon and d.signal_class in ("descriptive", "experimental")
        )
    rs = signals.evaluate_all(store)
    assert len(rs) == len(signals.DEFS)
    n1 = signals.record(store, rs)
    assert n1 == sum(r.data_period is not None for r in rs)
    assert signals.record(store, rs) == 0  # unchanged state for the same period: nothing appended
    p = rs[0].payload(datetime(2026, 12, 18))
    assert p["advisory_only"] is True and not ({"buy", "sell", "weight", "order"} & set(p))


def test_inflation_signal_forward_evaluation(store):
    load_synthetic(store)
    signals.ensure_schema(store)
    store.con.execute(
        "INSERT INTO signal_observations VALUES ('x','SIG-INFL-MOMENTUM', DATE '2025-01-01','active',"
        "TIMESTAMP '2025-02-28 00:00:00','signals-v1','{}')"
    )
    assert signals.evaluate_forward(store) == 1
    row = store.con.execute("SELECT outcome, horizon_end FROM signal_evaluations").fetchone()
    assert row[0] in ("persisted", "reversed") and row[1] == date(2025, 7, 1)
    assert signals.evaluate_forward(store) == 0  # evaluated once


# ---------------------------------------------------------------- scenarios and cross-asset
def test_scenarios_report_counts_not_probabilities(store):
    load_synthetic(store)
    res = scenarios.assess(store)
    assert {r["scenario_id"] for r in res} == {
        "expansion-persistent-inflation",
        "soft-landing",
        "slowdown-recession",
        "stagflation",
    }
    for r in res:
        assert r["supports"] + r["contradicts"] + r["unavailable"] == len(r["conditions"])
    text = scenarios.render(res, "now")
    assert "not probabilities" in text.lower() and "%" not in text.split("## Limitations")[0].split("|")[0]


def test_cross_asset_covers_all_asset_classes_without_prices(store):
    load_synthetic(store)
    covered = {a for m in cross_asset.MECHANISMS for a in m.assets}
    assert covered == set(cross_asset.ASSET_CLASSES)
    for m in cross_asset.MECHANISMS:
        for cons, off, conf in m.assets.values():
            assert conf in ("low", "medium", "high") and cons and off
    text = cross_asset.render(store, "now")
    assert "no asset prices, returns or forecasts" in text


# ---------------------------------------------------------------- revision study
def _vintage_rows(store):
    V.ensure_schema(store)
    rows = []
    # Three quarters, each first published in successive releases; later releases revise earlier quarters.
    releases = [
        (date(2024, 4, 25), {"2023-10-01": 3.0, "2024-01-01": 1.0}),
        (date(2024, 5, 30), {"2023-10-01": 3.2, "2024-01-01": 1.3}),
        (date(2024, 6, 27), {"2023-10-01": 3.4, "2024-01-01": 1.4}),
        (date(2025, 9, 25), {"2023-10-01": 3.5, "2024-01-01": 1.6, "2024-04-01": -0.5}),
    ]
    for pub, vals in releases:
        for period, v in vals.items():
            rows.append(
                [
                    V.GROWTH_KEY,
                    date.fromisoformat(period),
                    f"{pub}@f",
                    v,
                    str(v),
                    "x",
                    "x",
                    "x",
                    pub,
                    "f",
                    "u",
                    "s",
                    "A191RL",
                    1,
                    "test",
                    "0" * 64,
                    datetime(2026, 1, 1),
                ]
            )
    store.con.executemany(
        f"INSERT INTO release_vintages ({', '.join(V._ROW_COLS)}) VALUES "
        f"({', '.join('?' * len(V._ROW_COLS))})",
        rows,
    )


def test_revision_study_uses_only_true_first_releases(store):
    _vintage_rows(store)
    tbl = V.release_table(store, V.GROWTH_KEY)
    # 2023-Q4 appears in the earliest vintage: its 'first' is first archived, not first published.
    assert not tbl.set_index("period").loc[date(2023, 10, 1), "complete_history"]
    r = study_revisions(store)
    assert r.study.vintage_mode == "mixed" and r.study.analysis_kind == "point_in_time"
    d = r.tables["gdp_revision_distribution"].set_index("comparison")
    assert d.at["latest − first", "n"] == 1  # only 2024-Q2 has a complete history here
    assert any("payroll" in x.lower() for x in r.limitations)
    json.dumps(r.to_payload(), default=str)


def test_revision_study_without_vintages_says_so(store):
    r = study_revisions(store)
    assert "No archived vintages" in r.summary


@pytest.mark.parametrize("key", ["GDP_GROWTH_SAAR_PUBLISHED"])
def test_growth_key_is_vintage_only(key):
    assert key not in BY_KEY
