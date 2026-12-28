"""ECB Data Portal parser against small synthetic payloads shaped like the real CSV responses (values are made up)."""

from datetime import date, timedelta

import pytest

from macro_lab.http import SourceError
from macro_lab.sources import ecb
from macro_lab.store import Obs

HDR = "KEY,FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT,UNIT_MULT,UNIT_INDEX_BASE,TITLE\n"


def _csv(key: str, rows: list[tuple[str, str, str]], unit: str = "IX", base: str = "2025 = 100") -> str:
    return HDR + "".join(f"{key},M,U2,{p},{v},{s},{unit},0,{base},HICP - Total\n" for p, v, s in rows)


def test_parse_hicp_index_skips_leading_placeholders_and_keeps_status():
    spec = ecb.BY_KEY["EA_HICP_SA"]
    text = _csv(
        spec.full_key,
        [("1996-12", "", "Q"), ("1997-01", "50.00", "A"), ("1997-02", "", "Q"), ("1997-03", "50.20", "E")],
    )
    obs = ecb.parse_csv(text, spec)
    assert [o.period for o in obs] == [date(1997, 1, 1), date(1997, 2, 1), date(1997, 3, 1)]
    assert obs[0].value == 50.0 and obs[0].footnote is None
    assert obs[1].value is None and "suppressed" in obs[1].footnote  # gap inside the series is kept as NULL
    assert obs[2].value == 50.2 and "Estimated" in obs[2].footnote
    assert all(o.series_key == "EA_HICP_SA" for o in obs)


def test_parse_skips_holiday_rows_in_daily_fx():
    spec = ecb.BY_KEY["EURUSD"]
    text = (
        HDR
        + f"{spec.full_key},D,,2026-12-24,1.0500,A,USD,0,99Q1=100,USD/EUR\n"
        + f"{spec.full_key},D,,2026-12-25,,H,USD,0,99Q1=100,USD/EUR\n"
        + f"{spec.full_key},D,,2026-12-28,1.0510,A,USD,0,99Q1=100,USD/EUR\n"
    )
    obs = ecb.parse_csv(text, spec)
    assert [(o.period, o.value) for o in obs] == [(date(2026, 12, 24), 1.05), (date(2026, 12, 28), 1.051)]


def test_parse_rejects_rebased_index():
    spec = ecb.BY_KEY["EA_HICP_SA"]
    text = _csv(spec.full_key, [("2026-01", "100.1", "A")], base="2015 = 100")
    with pytest.raises(SourceError, match="index base"):
        ecb.parse_csv(text, spec)


def test_parse_rejects_unit_change_and_wrong_series():
    spec = ecb.BY_KEY["EA_HICP_YOY"]
    with pytest.raises(SourceError, match="unit"):
        ecb.parse_csv(_csv(spec.full_key, [("2026-01", "2.0", "A")], unit="IX", base=""), spec)
    with pytest.raises(SourceError, match="expected series"):
        ecb.parse_csv(_csv("HICP.M.U2.N.XEF000.4D0.ANR", [("2026-01", "2.0", "A")], unit="PCCH"), spec)


def test_parse_rejects_unknown_status_and_empty_payloads():
    spec = ecb.BY_KEY["EA_HICP_YOY"]
    with pytest.raises(SourceError, match="OBS_STATUS"):
        ecb.parse_csv(_csv(spec.full_key, [("2026-01", "2.0", "Z")], unit="PCCH", base=""), spec)
    with pytest.raises(SourceError, match="empty"):
        ecb.parse_csv("", spec)
    with pytest.raises(SourceError, match="no observations"):
        ecb.parse_csv(_csv(spec.full_key, [("2026-01", "", "Q")], unit="PCCH", base=""), spec)


def test_parse_policy_rate_dates_of_change_and_daily_yield():
    dfr = ecb.BY_KEY["ECB_DFR"]
    text = (
        HDR
        + f"{dfr.full_key},B,U2,1999-01-01,2,A,PCPA,0,,Deposit facility\n"
        + f"{dfr.full_key},B,U2,2030-06-11,1.75,A,PCPA,0,,Deposit facility\n"
    )
    obs = ecb.parse_csv(text, dfr)
    assert [(o.period, o.value) for o in obs] == [(date(1999, 1, 1), 2.0), (date(2030, 6, 11), 1.75)]
    y10 = ecb.BY_KEY["EA_AAA_10Y"]
    text = HDR + f"{y10.full_key},B,U2,2026-12-17,3.2139250102,A,PCPA,0,,AAA 10y\n"
    assert ecb.parse_csv(text, y10)[0].value == pytest.approx(3.2139250102)


def test_parse_period_formats():
    assert ecb.parse_period("2026-12-17") == date(2026, 12, 17)
    assert ecb.parse_period("2026-11") == date(2026, 11, 1)
    assert ecb.parse_period("2026-Q3") == date(2026, 7, 1)
    with pytest.raises(SourceError):
        ecb.parse_period("2026W51")


def test_series_url_and_incremental_window(store):
    spec = ecb.BY_KEY["EA_AAA_10Y"]
    assert ecb.series_url(spec) == (
        "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?format=csvdata"
    )
    assert ecb.series_url(spec, date(2026, 1, 2)).endswith("&startPeriod=2026-01-02")
    assert ecb._start(store, spec, backfill=False) is None  # empty store: full history
    assert ecb._start(store, ecb.BY_KEY["EA_HICP_SA"], backfill=False) is None  # monthly: always full
    run_id, at = store.start_run("ecb")
    store.write_observations([Obs("EA_AAA_10Y", date(2026, 12, 17), 3.2)], run_id, at)
    assert ecb._start(store, spec, backfill=False) == date.today() - timedelta(days=ecb.DAILY_LOOKBACK_DAYS)
    assert ecb._start(store, spec, backfill=True) is None


def test_registered_ecb_indicators_match_adapter_specs():
    from macro_lab.registry import Source, for_source

    reg = {i.key: i.source_series_id for i in for_source(Source.ECB)}
    assert reg and set(reg) <= set(ecb.BY_KEY)
    for key, sid in reg.items():
        assert sid == f"{ecb.BY_KEY[key].flow}.{ecb.BY_KEY[key].sdmx_key}"


@pytest.mark.live
def test_live_ecb_fetch_series():
    res = ecb.fetch_series(["EA_HICP_YOY", "ECB_DFR", "EA_AAA_10Y"])
    assert not res.errors
    keys = {o.series_key for o in res.observations}
    assert keys == {"EA_HICP_YOY", "ECB_DFR", "EA_AAA_10Y"}
