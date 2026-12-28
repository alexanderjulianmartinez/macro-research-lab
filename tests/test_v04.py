"""v0.4: uncertainty, point-in-time Study A, Study C v2, sensitivities, shocks, signal validation, export v3,
manual imports. Synthetic data only (never written to data/)."""

from __future__ import annotations

import io
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError
from test_assessment import load_synthetic

from macro_lab import config, manual_imports, shocks, uncertainty
from macro_lab import export as E
from macro_lab import sensitivities as S
from macro_lab import vintages as V
from macro_lab.http import SourceError
from macro_lab.research import framework, inflation, pit, signal_validation


# ------------------------------------------------------------------ sensitivities (deterministic math)
def test_bond_math_matches_known_values():
    r = S.bond_risk(5.0, 5.0, 10)
    assert r["price"] == pytest.approx(100.0)
    assert r["macaulay_duration"] == pytest.approx(7.99, abs=0.01)
    sh = S.bond_shock(5.0, 5.0, 10, 100)
    # duration+convexity is much closer to exact repricing than duration alone
    assert abs(sh["pct_change_duration_convexity"] - sh["pct_change_exact"]) < 0.05
    assert abs(sh["pct_change_duration_only"] - sh["pct_change_exact"]) > 0.3
    assert S.bond_price(4.0, 0.0, 0) == 100.0


def test_real_estate_and_business_math():
    assert S.mortgage_payment(400_000, 6.0, 30) == pytest.approx(2398.20, abs=0.01)
    assert S.cap_rate_value(1e6, 5.0, 100)["pct_change"] == pytest.approx(-100 / 6, abs=1e-9)
    assert S.dscr(100, 1000, 5.0, None) == pytest.approx(2.0)
    rf = S.refinancing(1e6, 1e7, 4.0, 8.0, 1.25)
    assert rf["dscr_new"] < rf["dscr_old"] and rf["refinancing_gap"] > 0
    a = S.acquisition(2e6, 6, 3, 8, 15, 25, 5)
    assert a["equity"] == pytest.approx(6e6) and a["interest_coverage"] == pytest.approx(2e6 / 480_000)
    assert S.opportunity_cost(100, 5.0, 0.0, 1)["breakeven_appreciation_pct"] == pytest.approx(5.0)
    with pytest.raises(ValueError):
        S.gordon_value(1, 3.0, 3.0)


def test_sensitivity_report_labels_hypothetical_inputs(store):
    load_synthetic(store)
    text = S.render(store, "2026-12-19")
    assert "Not forecasts" in text and "hypothetical" in text and "observed" in text
    assert "mechanically" in text


# ------------------------------------------------------------------ shocks
def test_shocks_are_counts_not_probabilities(store):
    load_synthetic(store)
    res = shocks.assess(store)
    assert len(res) >= 8
    for r in res:
        n = (
            r["supporting"]
            + r["not_supporting"]
            + r["invalidating"]
            + r["not_invalidated"]
            + r["unavailable"]
        )
        assert n == len(r["conditions"]) and r["sensitivities"] and r["offsets"] and r["limitations"]
        assert "probability" not in json.dumps(
            {k: v for k, v in r.items() if k != "conditions"}
        ).lower().replace("no time horizon or probability", "")
    assert "not probabilities" in shocks.render(res, "x")


# ------------------------------------------------------------------ uncertainty
def _sv(rows):
    return pd.DataFrame(rows, columns=["period", "published_date", "value"]).assign(
        period=lambda d: pd.to_datetime(d["period"]), stage=lambda d: d.groupby("period").cumcount() + 1
    )


def test_revisions_by_stage_requires_mature_estimate():
    sv = _sv(
        [
            ("2010-01-01", date(2010, 4, 30), 1.0),
            ("2010-01-01", date(2010, 5, 30), 1.5),
            ("2010-01-01", date(2014, 7, 30), 2.0),  # >= 3 years later: mature
            ("2011-01-01", date(2011, 4, 30), 3.0),
            ("2011-01-01", date(2012, 7, 30), 2.0),  # not mature
        ]
    )
    rb = uncertainty.revisions_by_stage(sv).set_index("period")
    assert rb.loc["2010-01-01", "mature"] == 2.0 and rb.loc["2010-01-01", "stage2"] == 1.5
    assert np.isnan(rb.loc["2011-01-01", "mature"]) and rb.loc["2011-01-01", "latest"] == 2.0


def test_coverage_check_uses_chronological_split():
    n = 60
    periods = pd.date_range("2004-01-01", periods=n, freq="QS")
    rng = np.random.default_rng(0)
    rb = pd.DataFrame(
        {
            "period": periods,
            "first_published": [p + pd.DateOffset(months=1) for p in periods],
            "stage1": 0.0,
            "mature": rng.normal(0, 1, n),
        }
    )
    c = uncertainty.coverage_check(rb)
    assert c["n_dev"] + c["n_eval"] == n and 0 <= c["coverage_80"] <= 1


def test_uncertainty_study_without_vintages_says_so(store):
    assert "No archived vintages" in uncertainty.study_uncertainty(store).summary
    assert uncertainty.current_ranges(store) == []


# ------------------------------------------------------------------ studies
def test_partial_point_in_time_label_and_empty_pit_study(store):
    r = pit.study_growth_employment_pit(store)
    assert r.study.analysis_kind == "partial_point_in_time" and "No GDP vintages" in r.summary
    assert "Partially point-in-time" in framework.render(r, "x")


def test_inflation_evaluation_has_baselines_and_no_tuning():
    idx = pd.date_range("1960-01-01", "2024-12-01", freq="MS")
    rng = np.random.default_rng(1)
    y = pd.Series(2 + np.cumsum(rng.normal(0, 0.1, len(idx))), index=idx)
    d = pd.DataFrame(
        {
            "yoy": y,
            "mom_ann": y + rng.normal(0, 1, len(idx)),
            "ann3m": y + rng.normal(0, 0.5, len(idx)),
            "ann6m": y + rng.normal(0, 0.3, len(idx)),
            "target": y.shift(-12),
        }
    )
    d["accel"] = d["ann3m"] - d["yoy"]
    for c in (
        "comp_accel_mean",
        "breadth",
        "services_ann3m",
        "shelter_yoy",
        "ulc_yoy",
        "productivity_yoy",
        "wages_yoy",
        "ppi_yoy",
    ):
        d[c] = np.nan
    ev = inflation.evaluate(d).set_index("candidate")
    assert ev.at["persistence", "rmse_ratio_vs_persistence"] == pytest.approx(1.0)
    assert ev.at["unconditional", "rmse_ratio_vs_persistence"] > 1  # random walk: the mean is a poor forecast
    assert "insufficient" in ev.at["y/y + wages", "note"]
    assert (ev["n_dev"].dropna() > 0).any() and ev.attrs["direction_base_rate"] > 0


def test_signal_validation_case_counts_overlap():
    idx = pd.date_range("1990-01-01", "2020-12-01", freq="MS")
    trig = pd.Series([(i // 24) % 2 == 0 for i in range(len(idx))], index=idx)
    c = signal_validation.Case("SIG-X", "o", 12, "M", trig, trig.copy(), trig.shift(12), None)
    r = signal_validation.evaluate_case(c)
    assert r["eval_acc_signal"] == 1.0 and r["full_n_nonoverlap"] == len(r and idx[::12])
    assert r["eval_episodes"] >= 1 and np.isnan(r["eval_acc_mean_reversion"])


# ------------------------------------------------------------------ export v3
def test_export_v3_never_direct_enforced(store):
    from macro_lab import hypotheses as H
    from macro_lab import tensions as TN
    from macro_lab.assessment import assess, context

    load_synthetic(store)
    c = context(store, today=date(2026, 12, 5))
    a = assess(store, today=date(2026, 12, 5), ctx=c)
    ex = E.build(store, a, TN.investigate(c), H.evaluate(store, date(2026, 12, 5)))
    assert (
        ex.schema_version == "3.0.0" and ex.never_allocation_inputs and "unavailable" in ex.failure_behavior
    )
    types = {r.record_type for r in ex.records}
    assert {"shock", "sensitivity_assumption"} <= types
    for r in ex.records:
        if r.content_class in E.NEVER_DIRECT or r.record_type == "signal":
            assert r.allocation_use == "never_direct"
    rec = next(r for r in ex.records if r.content_class == "hypothetical_scenario").model_dump()
    with pytest.raises(ValidationError):
        E.Record(**rec | {"allocation_use": "context_only"})
    assert not any(r.content_class == "validated_methodology" for r in ex.records)


def test_export_write_appends_discovery_index(store, tmp_path):
    from macro_lab import hypotheses as H
    from macro_lab import tensions as TN
    from macro_lab.assessment import assess, context

    load_synthetic(store)
    c = context(store, today=date(2026, 12, 5))
    a = assess(store, today=date(2026, 12, 5), ctx=c)
    E.write(store, a, TN.investigate(c), H.evaluate(store, date(2026, 12, 5)), tmp_path)
    E.write(store, a, TN.investigate(c), H.evaluate(store, date(2026, 12, 5)), tmp_path)
    lines = [json.loads(x) for x in (tmp_path / "index.jsonl").read_text().splitlines()]
    assert len(lines) == 2 and lines[0]["path"] != lines[1]["path"]
    assert all((tmp_path / x["path"]).exists() and x["schema_version"] == "3.0.0" for x in lines)


# ------------------------------------------------------------------ manual imports
ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:1
DTSTART;TZID=US-Eastern:20270108T083000
SUMMARY:Employment Situation for December 2026
END:VEVENT
END:VCALENDAR
"""


def test_bls_calendar_import_archives_previous(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path / "data")
    src = tmp_path / "bls.ics"
    src.write_text(ICS)
    assert manual_imports.import_bls_calendar(src)["status"] == "imported"
    assert manual_imports.import_bls_calendar(src)["status"] == "unchanged"
    src.write_text(ICS.replace("20270108", "20270109"))
    r = manual_imports.import_bls_calendar(src)
    assert r["archived_previous"] and (tmp_path / "data" / "calendars" / "bls.ics").read_text().count(
        "20270109"
    )
    bad = tmp_path / "x.ics"
    bad.write_text("hello")
    with pytest.raises(SourceError):
        manual_imports.import_bls_calendar(bad)


def test_long_csv_import_is_append_only(store, tmp_path):
    p = tmp_path / "v.csv"
    p.write_text(
        "series_key,period,value,published_date,source_url\n"
        "PAYROLLS,2003-05-01,130000,2003-06-06,https://www.bls.gov/x\n"
        "PAYROLLS,2003-06-01,130100,,https://www.bls.gov/x\n"
    )
    r = manual_imports.import_long_csv(store, p, "test")
    assert r["inserted"] == 2 and r["conflicts"] == 0
    rel = store.con.execute("SELECT count(*) FROM release_vintages WHERE published_date IS NULL").fetchall()[
        0
    ][0]
    assert rel == 1  # unknown publication date stays unknown
    p.write_text(p.read_text().replace("130000", "999"))
    r2 = manual_imports.import_long_csv(store, p, "test")
    assert r2["inserted"] == 0 and r2["conflicts"] == 1
    p.write_text("series_key,period,value,published_date,source_url\nNOPE,2003-05-01,1,2003-06-06,u\n")
    with pytest.raises(SourceError):
        manual_imports.import_long_csv(store, p, "test")


def test_ces_vintage_workbook_parser():
    months = pd.date_range("2003-05-01", periods=13, freq="MS")
    rows = [
        ["Release", *[m.strftime("%b %Y") for m in months]],
        [pd.Timestamp("2003-06-06"), 130000.0] + [None] * 12,
        ["no date here", 130010.0, 130020.0] + [None] * 11,
    ]
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, header=False, index=False)
    out = manual_imports.parse_ces_vintages(buf.getvalue())
    assert len(out) == 3 and out[0]["published_date"] == date(2003, 6, 6)
    assert sum(r["published_date"] is None for r in out) == 2  # no inferred dates
    bad = io.BytesIO()
    pd.DataFrame([["a", "b"], [1, 2]]).to_excel(bad, header=False, index=False)
    with pytest.raises(SourceError):
        manual_imports.parse_ces_vintages(bad.getvalue())


def test_vintage_growth_key_still_not_in_registry():
    from macro_lab.registry import BY_KEY

    assert V.GROWTH_KEY not in BY_KEY


# ---------------------------------------------------------------- global comparison (global-comparison-v1)
def test_global_concepts_use_registered_keys_and_fixed_order():
    from macro_lab import global_view as G
    from macro_lab.registry import BY_KEY

    assert list(G.ECONOMIES) == ["US", "EA", "GB", "JP", "CA", "CN"]
    for _label, note, cells in G.CONCEPTS.values():
        assert note and set(cells) == set(G.ECONOMIES)
        for c in cells.values():
            assert (c.key in BY_KEY) if c.key else c.unavailable


def test_global_view_on_empty_store_reports_missing_without_ranking(store):
    from macro_lab import global_view as G

    text = G.render(store, "test")
    assert "no ranking and no composite score" in text
    assert "rank" not in text.replace("no ranking", "")
    rows = G.export_rows(store)
    assert [r["geography"] for r in rows] == ["EA", "GB", "JP", "CA", "CN"]
    assert all(r["missing"] and not r["evidence"] for r in rows)
    assert not any("score" in k or "rank" in k for r in rows for k in r)


def test_global_fx_inversion_is_currency_appreciation():
    from macro_lab import global_view as G

    # USD/JPY up 10% means the yen fell ~9.09% against the dollar
    inv = (1 / (1 + 10 / 100) - 1) * 100
    assert inv == pytest.approx(-9.0909, abs=1e-3)
    assert G.CONCEPTS["fx_12m"][2]["JP"].transform == "invert_fx"
    assert G.CONCEPTS["fx_12m"][2]["EA"].transform == ""  # EUR/USD is already USD per EUR


def test_financial_conditions_export_rows_have_four_dimensions_and_no_score(store):
    from macro_lab import financial_conditions as FC

    rows = FC.export_rows(store)
    assert [r["dimension"] for r in rows] == ["costs", "availability", "quality", "stress"]
    assert all("no composite score" in r["summary"] for r in rows)
    assert not any("score" in k or "rank" in k for r in rows for k in r)


def test_freddie_pmms_is_opt_in(store, monkeypatch):
    """PMMS terms restrict scripted retrieval: skipped (no run row, no request) unless the user opts in."""
    from macro_lab import ingest
    from macro_lab.registry import Source

    monkeypatch.delenv("MACRO_ENABLE_FREDDIE_PMMS", raising=False)
    calls = []
    monkeypatch.setitem(ingest.FETCHERS, Source.FREDDIE, lambda st, b: calls.append(1))
    r = ingest.refresh_source(store, Source.FREDDIE)
    assert r.status == "skipped" and "MACRO_ENABLE_FREDDIE_PMMS" in r.detail and not calls
    assert store.runs(5).empty
    monkeypatch.setenv("MACRO_ENABLE_FREDDIE_PMMS", "1")
    assert ingest.opted_out(Source.FREDDIE) is None


def test_launchd_label_is_configurable(monkeypatch, tmp_path):
    from macro_lab import launchd

    monkeypatch.delenv("MACRO_LAUNCHD_LABEL", raising=False)
    assert launchd.label() == "local.macro-research-lab"
    monkeypatch.setenv("MACRO_LAUNCHD_LABEL", "org.example.macro")
    assert launchd.render()["Label"] == "org.example.macro"
    monkeypatch.setattr(launchd, "agents_dir", lambda: tmp_path)
    (tmp_path / "com.other.macro-research-lab.plist").write_bytes(b"")
    assert [p.stem for p in launchd.other_agents()] == ["com.other.macro-research-lab"]


def test_dotenv_does_not_override_environment(tmp_path, monkeypatch):
    from macro_lab import config

    env = tmp_path / ".env"
    env.write_text("# comment\nexport MACRO_TEST_A='from-file'\nMACRO_TEST_B=from-file\n")
    monkeypatch.setenv("MACRO_TEST_B", "from-env")
    monkeypatch.delenv("MACRO_TEST_A", raising=False)
    config.load_dotenv(env)
    import os

    assert os.environ["MACRO_TEST_A"] == "from-file" and os.environ["MACRO_TEST_B"] == "from-env"
    monkeypatch.delenv("MACRO_TEST_A")


def test_cli_degrades_gracefully_on_a_fresh_install():
    """A new user's first commands, before any refresh: clear messages, no tracebacks."""
    from typer.testing import CliRunner

    from macro_lab.cli import app

    r = CliRunner()
    for args in (["status"], ["signals", "--no-save"], ["uncertainty"], ["global"], ["financial-conditions"]):
        res = r.invoke(app, args)
        assert res.exit_code == 0, (args, res.output, res.exception)
    res = r.invoke(app, ["study", "all", "--no-save"])
    assert res.exit_code == 1, res.output
    assert "could not run" in res.output
    res = r.invoke(app, ["study", "nope", "--no-save"])
    assert res.exit_code == 2


def test_daily_briefing_covers_every_registered_profile():
    """Regression: FX_DAILY/INDEX_DAILY were missing from KEY_MEASURE, so `macro daily` raised KeyError."""
    from macro_lab.briefing import KEY_MEASURE
    from macro_lab.registry import INDICATORS

    assert {i.profile for i in INDICATORS} <= set(KEY_MEASURE)
