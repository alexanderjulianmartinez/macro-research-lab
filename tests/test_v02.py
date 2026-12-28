"""v0.2: new source parsers, weekly transforms, BLS planning, hypotheses, scheduler, reports and export.

All data here is SYNTHETIC and lives in a temporary store (see conftest.py)."""

from datetime import date, datetime

import pandas as pd
import pytest
from pydantic import ValidationError
from test_assessment import load_synthetic

from macro_lab import export as E
from macro_lab import hypotheses as H
from macro_lab.http import SourceError
from macro_lab.registry import BY_KEY, Source
from macro_lab.report import write_unique
from macro_lab.scheduler import plan, reports_due
from macro_lab.sources import bls, census, dol, fed_ddp, freddie, nyfed
from macro_lab.store import Obs
from macro_lab.transforms import compute

# ---------------------------------------------------------------- parsers
DDP = """Series Description,Federal funds effective rate
Unit:,Percent:_Per_Year
Multiplier:,1
Currency:,NA
Unique Identifier:,H15/H15/RIFSPFF_N.D
Time Period,RIFSPFF_N.D
2026-12-14,4.14
2026-12-15,ND
2026-12-16,4.15
"""


def test_ddp_parse_skips_nd_and_validates_units():
    obs = fed_ddp.parse_package(DDP, {"RIFSPFF_N.D": "EFFR"}, {"RIFSPFF_N.D": ("Percent:_Per_Year", "1")})
    assert [(o.period, o.value) for o in obs] == [(date(2026, 12, 14), 4.14), (date(2026, 12, 16), 4.15)]
    with pytest.raises(SourceError, match="unit/multiplier changed"):
        fed_ddp.parse_package(DDP, {"RIFSPFF_N.D": "EFFR"}, {"RIFSPFF_N.D": ("Percent", "1")})
    with pytest.raises(SourceError, match="no longer contains"):
        fed_ddp.parse_package(DDP, {"OTHER": "X"}, {})
    assert fed_ddp.parse_period("2026Q3") == date(2026, 7, 1)


CENSUS = """CATEGORIES
cat_idx,cat_code,cat_desc
1,44X72,Retail
DATA TYPES
dt_idx,dt_code,dt_desc
1,SM,Sales
ERROR TYPES
et_idx,et_code
GEO LEVELS
geo_idx,geo_code
1,US
TIME PERIODS
per_idx,per_name
1,Oct-2026
2,Nov-2026
DATA UPDATED ON
"Wednesday, 16-Dec-26 08:30:00 EST"
DATA
per_idx,cat_idx,dt_idx,et_idx,geo_idx,is_adj,val
1,1,1,0,1,1,700000
1,1,1,0,1,0,690000
2,1,1,0,1,1,(S)
2,1,1,1,1,1,0.5
"""


def test_census_parse_sa_us_only_and_unavailable_kept_as_null():
    obs, updated = census.parse_program(CENSUS, {("44X72", "SM"): "RETAIL_SALES"})
    assert [(o.period, o.value) for o in obs] == [(date(2026, 10, 1), 700000.0), (date(2026, 11, 1), None)]
    assert updated == datetime(2026, 12, 16, 8, 30)
    with pytest.raises(SourceError):
        census.parse_program(CENSUS, {("44000", "SM"): "X"})


def test_dol_nyfed_freddie_parsers():
    xml = """<r539cyNational><week><weekEnded>11/21/2026</weekEnded><InitialClaims><SA>196,000</SA></InitialClaims>
    <ContinuedClaims><SA>1,720,000</SA></ContinuedClaims></week><week><weekEnded>11/28/2026</weekEnded>
    <InitialClaims><SA>&#160;</SA></InitialClaims><ContinuedClaims><SA> </SA></ContinuedClaims></week></r539cyNational>"""
    obs = dol.parse_xml(xml)
    assert {(o.series_key, o.value) for o in obs} == {
        ("CLAIMS_INITIAL", 196000.0),
        ("CLAIMS_CONTINUING", 1720000.0),
    }
    s = nyfed.parse({"refRates": [{"type": "SOFR", "effectiveDate": "2026-12-16", "percentRate": 4.18}]})
    assert s[0].value == 4.18 and s[0].period == date(2026, 12, 16)
    with pytest.raises(SourceError):
        nyfed.parse({"refRates": [{"type": "EFFR", "effectiveDate": "2026-12-16", "percentRate": 4.1}]})
    # Synthetic values (PMMS terms restrict redistribution of real data)
    f = freddie.parse_csv("date,pmms30,pmms15\n01/07/2021,1.11,2.22\n12/31/2020,,3.33\n")
    assert [(o.period, o.value) for o in f] == [(date(2021, 1, 7), 1.11)]


def test_bls_quarterly_periods_and_request_chunking():
    payload = {
        "status": "REQUEST_SUCCEEDED",
        "Results": {
            "series": [
                {
                    "seriesID": "PRS85006093",
                    "data": [
                        {"year": "2026", "period": "Q03", "value": "1.9", "footnotes": [{}]},
                        {"year": "2026", "period": "Q05", "value": "2.0", "footnotes": [{}]},
                    ],
                }
            ]
        },
    }
    obs, _ = bls.parse_response(payload, {"PRS85006093": "PRODUCTIVITY"})
    assert [(o.period, o.value) for o in obs] == [(date(2026, 7, 1), 1.9)]
    ids = [f"S{i}" for i in range(30)]
    p = bls.plan_requests([], ids, 2026, 10, backfill=False, max_series=25)
    assert [len(x[0]) for x in p] == [25, 5] and all((y0, y1) == (2017, 2026) for _, y0, y1 in p)


def test_bls_quota_guard_blocks_before_any_request(store):
    store.count_api_call("bls", 22)
    with pytest.raises(SourceError, match="daily limit"):
        bls.fetch(store)


# ---------------------------------------------------------------- weekly transforms
def test_weekly_count_requires_consecutive_weeks():
    weeks = pd.date_range("2025-01-04", "2026-11-28", freq="W-SAT")
    df = pd.DataFrame({"period": weeks.date, "value": [100.0] * len(weeks)})
    df = df[df["period"] != date(2026, 11, 14)]  # one missing week
    t = compute(BY_KEY["CLAIMS_INITIAL"], df)
    assert pd.isna(t.loc[pd.Timestamp("2026-11-21"), "avg4w"])  # window spans the gap
    assert t.loc[pd.Timestamp("2026-11-07"), "avg4w"] == 100.0
    assert t.loc[pd.Timestamp("2026-11-07"), "yoy_pct"] == 0.0


def test_weekly_balance_changes():
    weeks = pd.date_range("2025-01-01", "2026-12-09", freq="W-WED")
    df = pd.DataFrame({"period": weeks.date, "value": [1000.0 + i for i in range(len(weeks))]})
    t = compute(BY_KEY["RESERVES"], df)
    last = t.iloc[-1]
    assert last["chg_4w"] == 4 and last["chg_13w"] == 13 and last["chg_52w"] == 52


# ---------------------------------------------------------------- hypotheses
PINNED = {
    "H1": "fa53faecc2a070d9d96643005542608f26b4e7a44ce9587c6b02b20f0883c012",
    "H2": "9e5c4847cf11623a8e330eb932e53934b352e9ee51d1ead167a65157fd799995",
    "H3": "d53d296458266d9828349a5bfc7be54f09512e3e1b42b99c20f6f05587fe48ae",
}


def test_hypothesis_definitions_are_frozen():
    """Changing an original definition breaks this test on purpose. Add new hypotheses instead."""
    assert {h.hypothesis_id: h.sha256 for h in H.HYPOTHESES} == PINNED
    assert all(h.created_at == "2026-12-17" for h in H.HYPOTHESES)
    with pytest.raises(AttributeError):
        H.HYPOTHESES[0].statement = "changed"  # frozen dataclass


def test_h1_invalidated_by_two_soft_core_prints(store):
    vals = {date(2025, m, 1): 100 + m for m in range(1, 13)}
    vals |= {date(2026, m, 1): 113 + m for m in range(1, 11)}
    vals[date(2026, 11, 1)] = 123 * 1.001
    vals[date(2026, 12, 1)] = 123 * 1.001 * 1.001
    store.write_observations([Obs("PCE_CORE", d, v) for d, v in vals.items()], "syn", datetime(2026, 12, 1))
    status, detail = H._h1(store, date(2027, 1, 30), None)
    assert status == "invalidated" and len(detail["post_creation_mom_pct"]) == 2


def test_h3_invalidated_by_monthly_inversion_and_evaluations_append_only(store):
    days = pd.bdate_range("2026-12-01", "2027-01-29")
    store.write_observations(
        [Obs("UST10Y", d.date(), 4.6) for d in days]
        + [Obs("UST2Y", d.date(), 4.4 if d.month == 12 else 4.8) for d in days],
        "syn",
        datetime(2027, 1, 30),
    )
    load = H._h3(store, date(2027, 1, 30), None)
    assert load[0] == "invalidated"
    first = H.evaluate_and_record(store, date(2027, 1, 30))
    again = H.evaluate_and_record(store, date(2027, 1, 30))
    assert all(r["recorded"] for r in first) and not any(r["recorded"] for r in again)
    assert len(store.hypothesis_evaluations()) == 3


# ---------------------------------------------------------------- reports and scheduler
def test_write_unique_never_overwrites(tmp_path):
    a = write_unique(tmp_path, "2026-12-17T2000Z-daily", "one")
    b = write_unique(tmp_path, "2026-12-17T2000Z-daily", "two")
    assert a != b and a.read_text() == "one" and b.read_text() == "two"


def _utc(et: str) -> datetime:
    from zoneinfo import ZoneInfo

    return (
        datetime.fromisoformat(et)
        .replace(tzinfo=ZoneInfo("America/New_York"))
        .astimezone(ZoneInfo("UTC"))
        .replace(tzinfo=None)
    )


def test_scheduler_windows_weekend_and_quota(store):
    early = plan(store, _utc("2026-12-17T08:00"), set(), bls_remaining=20)
    assert Source.BEA in early.fetch and Source.BLS not in early.fetch
    assert "before daily window" in early.skip["bls"]
    morning = plan(store, _utc("2026-12-17T08:45"), set(), bls_remaining=20)
    assert {Source.BLS, Source.NYFED, Source.DOL} <= set(
        morning.fetch
    ) and Source.TREASURY not in morning.fetch
    assert Source.CENSUS in morning.fetch  # never fetched -> older than 7 days
    no_quota = plan(store, _utc("2026-12-17T08:45"), {"bls"}, bls_remaining=1)
    assert Source.BLS not in no_quota.fetch and "quota" in no_quota.skip["bls"]
    weekend = plan(store, _utc("2026-12-19T12:00"), {"bea"}, bls_remaining=20)
    assert set(weekend.fetch) <= {Source.BEA, Source.FED_BOARD, Source.CENSUS}  # conditional GETs every run
    assert weekend.skip["treasury"] == "weekend"


def test_scheduler_fetch_counts_only_after_window(store):
    run_id, _ = store.start_run("treasury")
    store.con.execute(
        "UPDATE ingest_runs SET started_at=? WHERE run_id=?", [_utc("2026-12-17T13:50"), run_id]
    )
    store.finish_run(run_id, "ok")
    # fetched before today's 18:00 ET window: the evening run must still fetch
    assert Source.TREASURY in plan(store, _utc("2026-12-17T18:30"), set(), bls_remaining=20).fetch
    run2, _ = store.start_run("treasury")
    store.con.execute("UPDATE ingest_runs SET started_at=? WHERE run_id=?", [_utc("2026-12-17T18:31"), run2])
    store.finish_run(run2, "ok")
    p = plan(store, _utc("2026-12-17T19:00"), set(), bls_remaining=20)
    assert Source.TREASURY not in p.fetch and "already fetched" in p.skip["treasury"]


def test_reports_due_rules(store):
    assert reports_due(store, _utc("2026-12-17T18:30")) == (True, False)
    assert reports_due(store, _utc("2026-12-17T10:00")) == (False, False)
    assert reports_due(store, _utc("2026-12-18T18:30")) == (True, True)
    assert reports_due(store, _utc("2026-12-19T10:00")) == (False, True)


def test_daily_and_weekly_reports_render(store):
    from macro_lab import briefing

    load_synthetic(store)
    d, meta = briefing.daily(store, today=date(2026, 12, 5))
    for h in [
        "New observations",
        "Material changes",
        "Upcoming releases",
        "Yields and policy rates",
        "New revisions",
        "Freshness issues",
        "Research questions",
    ]:
        assert f"## {h}" in d
    w, extra = briefing.weekly(store, today=date(2026, 12, 5))
    for n in range(1, 14):
        assert f"## {n}. " in w
    path = briefing.save(store, "daily", d)
    assert path.endswith("-daily.md") and len(store.reports("daily")) == 1


# ---------------------------------------------------------------- export
FORBIDDEN = {
    "allocation",
    "weight",
    "target_weight",
    "order",
    "trade",
    "buy",
    "sell",
    "position_size",
    "rebalance",
}


def _fields(schema: dict) -> set[str]:
    out = set()
    for d in [schema, *schema.get("$defs", {}).values()]:
        out |= set(d.get("properties", {}))
    return out


def test_export_schema_is_advisory_and_strict(store):
    from macro_lab import tensions as T
    from macro_lab.assessment import assess, context

    assert not (_fields(E.json_schema()) & FORBIDDEN)
    load_synthetic(store)
    c = context(store, today=date(2026, 12, 5))
    a = assess(store, today=date(2026, 12, 5), ctx=c)
    ex = E.build(store, a, T.investigate(c), H.evaluate(store, date(2026, 12, 5)))
    types = {r.record_type for r in ex.records}
    assert {"assessment", "financing_conditions", "hypothesis", "cross_asset_observation"} <= types
    assert ex.advisory_only is True and ex.schema_version == "3.0.0"
    assert all(r.validation_status != "reviewed" for r in ex.records)  # nothing claims validation
    assert {"signal", "scenario", "observation", "limitation", "methodology_status"} <= types
    classes = {r.record_type: r.content_class for r in ex.records}
    assert classes["scenario"] == "hypothetical_scenario" and classes["observation"] == "fact"
    assert all(r.expires_at > ex.generated_at[:10] for r in ex.records)
    rec = ex.records[0].model_dump()
    with pytest.raises(ValidationError):
        E.Record(**rec | {"target_weight": 0.1})
    with pytest.raises(ValidationError):
        E.Export(**ex.model_dump() | {"advisory_only": False})


def test_partial_source_failure_keeps_good_parts_and_is_not_success(store, monkeypatch):
    from macro_lab import ingest
    from macro_lab.sources import FetchResult

    def fake(_store, _backfill):
        return FetchResult(
            observations=[Obs("EFFR", date(2026, 12, 15), 4.14)], errors=["H41/95f48646: empty"]
        )

    monkeypatch.setitem(ingest.FETCHERS, Source.FED_BOARD, fake)
    r = ingest.refresh_source(store, Source.FED_BOARD)
    assert r.status == "partial" and r.result.backfill == 1 and "FAILED" in r.detail
    assert store.last_successful_run("fed_board") is None  # scheduler will retry
