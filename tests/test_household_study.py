"""Study B v2 (household-study-v2) on a SYNTHETIC store (temporary; see conftest.py). Values are made up."""

from datetime import datetime

import numpy as np
import pandas as pd

from macro_lab.research import framework, household, studies
from macro_lab.store import Obs

T0 = datetime(2026, 12, 19)


def _load(store, with_household: bool = True, start: str = "1975-01-01") -> None:
    rng = np.random.default_rng(7)
    q = pd.date_range(start, "2026-07-01", freq="QS")
    m = pd.date_range(start, "2026-09-01", freq="MS")
    n = len(q)
    # Real PCE / DPI levels with cyclical noise; saving rate drifting with noise (so episodes occur).
    pce = 100 * np.cumprod(1 + 0.007 + 0.006 * np.sin(np.arange(n) / 5) + rng.normal(0, 0.004, n))
    dpi = 100 * np.cumprod(1 + 0.007 + rng.normal(0, 0.006, n))
    saving = 8 - 3 * np.arange(n) / n + rng.normal(0, 0.8, n)
    obs = [Obs("PCE_REAL_Q", d.date(), v) for d, v in zip(q, pce, strict=True)]
    obs += [Obs("DPI_REAL_Q", d.date(), v) for d, v in zip(q, dpi, strict=True)]
    obs += [Obs("SAVING_RATE_Q", d.date(), v) for d, v in zip(q, saving, strict=True)]
    obs += [Obs("GDP", d.date(), v) for d, v in zip(q, pce * 1.5, strict=True)]
    obs += [Obs("DELINQ_CONSUMER", d.date(), 3 + 0.1 * np.sin(k)) for k, d in enumerate(q)]
    obs += [Obs("PCE_PRICE", d.date(), 50 * 1.0025**k) for k, d in enumerate(m)]
    obs += [Obs("CONSUMER_CREDIT", d.date(), 1e5 * 1.005**k) for k, d in enumerate(m)]
    obs += [Obs("PAYROLLS", d.date(), 9e4 + 100 * k) for k, d in enumerate(m)]
    if with_household:
        dpi_nom = 1e6 * 1.012 ** np.arange(n)
        nw = dpi_nom * (5 + 0.02 * np.arange(n) / 4 + rng.normal(0, 0.2, n))
        liab = dpi_nom * (0.6 + 0.002 * np.arange(n) + rng.normal(0, 0.01, n))
        z1 = {
            "HH_DPI_Z1": dpi_nom,
            "HH_NET_WORTH": nw,
            "HH_NET_WORTH_DPI": nw / dpi_nom * 100,
            "HH_LIABILITIES": liab,
            "HH_MORTGAGES": liab * 0.7,
            "HH_CONSUMER_CREDIT_Z1": liab * 0.25,
            "HH_REAL_ESTATE": nw * 0.3,
            "HH_EQUITIES": nw * 0.25,
        }
        for k, vals in z1.items():
            obs += [Obs(k, d.date(), float(v)) for d, v in zip(q, vals, strict=True)]
        obs += [Obs("HH_DSR_LEGACY", d.date(), 11 + np.sin(k / 9)) for k, d in enumerate(q) if d.year >= 1980]
        obs += [Obs("HH_DSR", d.date(), 12 + np.cos(k / 7)) for k, d in enumerate(q) if d.year >= 2005]
        obs += [Obs("CONSUMER_CREDIT_REVOLVING", d.date(), 3e4 * 1.006**k) for k, d in enumerate(m)]
        obs += [
            Obs("CONSUMER_CREDIT_REVOLVING_FLOW", d.date(), 150 + 10 * np.sin(k)) for k, d in enumerate(m)
        ]
        for k, d in enumerate(q):
            if d < pd.Timestamp("1989-07-01"):
                continue
            for j, g in enumerate(household.DFA_GROUPS):
                obs.append(Obs(f"DFA_NW_{g}", d.date(), (j + 1) * 1e6 * 1.01**k))
                obs.append(Obs(f"DFA_LIAB_{g}", d.date(), (5 - j) * 1e5 * 1.005**k))
    store.write_observations(obs, "synthetic", T0)


def test_v2_keeps_v1_episode_definition_and_reports_conditioning(store):
    _load(store)
    v1 = studies.study_household_spending(store)
    r = household.study_household_v2(store)
    assert r.study.methodology_version == "household-study-v2" and r.study.vintage_mode == "latest"
    assert r.sample["episodes"] == v1.sample["episodes"] and r.sample["episodes"] > 0
    assert set(r.tables) == {
        "conditioning",
        "regressions",
        "balances_flows_wealth",
        "distribution",
        "episodes",
        "current",
    }
    cond = r.tables["conditioning"]
    assert set(cond["conditioner"]) == set(household.CONDITIONERS)
    assert (cond.groupby("conditioner")["n_episode_q"].sum() <= r.sample["episode quarters"]).all()
    assert any("gross" in x.lower() for x in r.limitations) and any(
        "income group" in x for x in r.limitations
    )
    assert any("revision" in s.lower() for s in r.sensitivity)
    assert len(r.sensitivity) == 18 + 2 + 1
    assert not r.tables["distribution"].empty and r.inputs_sha256
    text = framework.render(r, "2026-12-19")
    assert "household-study-v2" in text and "not evidence of predictive power" in text


def test_v2_runs_without_household_series_and_says_so(store):
    _load(store, with_household=False)
    r = household.study_household_v2(store)
    assert "not available" in r.findings[2].text  # conditioning finding
    assert r.tables["distribution"].empty
    assert r.sample["DFA quarters"] == 0


def test_v2_insufficient_data(store):
    r = household.study_household_v2(store)
    assert r.summary.startswith("Insufficient data") and not r.findings


def test_rank_and_tercile_helpers():
    s = pd.Series(np.arange(60, dtype=float), index=pd.date_range("2000-01-01", periods=60, freq="QS"))
    r = household.trailing_rank(s)
    assert r.iloc[:19].isna().all() and r.iloc[-1] == 100.0  # rising series: always at the top of its window
    t = household.tercile(pd.Series([10.0, 50.0, 90.0, np.nan]))
    assert list(t[:3]) == ["low", "mid", "high"] and pd.isna(t.iloc[3])
    fs = household.full_sample_tercile(s)
    assert fs.value_counts().to_dict() == {"low": 20, "mid": 20, "high": 20}
