"""Eurostat, BIS and OECD adapters against small synthetic payloads shaped like the real responses (values made up)."""

from datetime import date, datetime, timedelta

import httpx
import pytest

from macro_lab.http import SourceError
from macro_lab.sources import bis, eurostat, oecd
from macro_lab.store import Obs

# ---------------------------------------------------------------- Eurostat

EST_HDR = "DATAFLOW,LAST UPDATE,freq,unit,s_adj,na_item,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS\n"


def _est(
    rows: list[tuple[str, str, str]], key: str = "Q,CLV_I20,SCA,B1GQ,EA21", lu: str = "18/12/26 11:00:00"
) -> str:
    return EST_HDR + "".join(f"ESTAT:NAMQ_10_GDP(1.0),{lu},{key},{p},{v},{f},\n" for p, v, f in rows)


def test_eurostat_parse_sorts_decodes_flags_and_converts_last_update():
    spec = eurostat.BY_KEY["EA_GDP_REAL"]
    text = _est(
        [("2026-Q2", "101.0", ""), ("1995-Q1", "", ""), ("1995-Q2", "70.5", "e"), ("1995-Q3", "", "")]
    )
    obs, published = eurostat.parse_csv(text, spec)
    assert [o.period for o in obs] == [
        date(1995, 4, 1),
        date(1995, 7, 1),
        date(2026, 4, 1),
    ]  # leading blank dropped
    assert obs[0].value == 70.5 and obs[0].footnote == "OBS_FLAG=e (estimated)"
    assert obs[1].value is None and obs[1].footnote == "no value"  # gap inside the series kept as NULL
    assert obs[2].footnote is None and all(o.series_key == "EA_GDP_REAL" for o in obs)
    assert published == datetime(2026, 12, 18, 10, 0)  # 11:00 Luxembourg (CET) = 10:00 UTC


def test_eurostat_combined_flags_and_rejections():
    spec = eurostat.BY_KEY["EA_GDP_REAL"]
    assert eurostat.decode_flag("bep") == "OBS_FLAG=bep (break in time series, estimated, provisional)"
    with pytest.raises(SourceError, match="unknown OBS_FLAG"):
        eurostat.parse_csv(_est([("2026-Q1", "1.0", "x")]), spec)
    with pytest.raises(SourceError, match="expected series"):
        eurostat.parse_csv(_est([("2026-Q1", "1.0", "")], key="Q,CLV_I20,SCA,B1GQ,EA20"), spec)
    with pytest.raises(SourceError, match="dimensions changed"):
        eurostat.parse_csv(EST_HDR.replace("geo,", "geo,extra,") + "x\n", spec)
    fault = '<?xml version="1.0"?><S:Fault><faultstring>INVALID_QUERY_DIMENSION_VALUE</faultstring></S:Fault>'
    with pytest.raises(SourceError, match="not an SDMX-CSV"):
        eurostat.parse_csv(fault, spec)
    with pytest.raises(SourceError, match="no observations"):
        eurostat.parse_csv(_est([("2026-Q1", "", "")]), spec)


def test_eurostat_registered_keys_have_specs():
    from macro_lab.registry import Source, for_source

    assert {i.key for i in for_source(Source.EUROSTAT)} <= set(eurostat.BY_KEY)


def _mock_client(monkeypatch, module, handler, calls: list[str]):
    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return handler(request)

    monkeypatch.setattr(
        module, "client", lambda timeout=60.0: httpx.Client(transport=httpx.MockTransport(wrapped))
    )


def test_eurostat_fetch_series_publication_time_only_when_unambiguous(monkeypatch):
    une = "DATAFLOW,LAST UPDATE,freq,s_adj,age,unit,sex,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS\n"
    une += "ESTAT:UNE_RT_M(1.0),18/12/26 23:00:00,M,SA,TOTAL,PC_ACT,T,EA21,2026-10,6.0,,\n"

    def handler(req):
        if "une_rt_m" in req.url.path:
            return httpx.Response(200, text=une)
        return httpx.Response(200, text=_est([("2026-Q3", "100.0", "")]))

    calls: list[str] = []
    _mock_client(monkeypatch, eurostat, handler, calls)
    one = eurostat.fetch_series(["EA_UNRATE"])
    assert one.source_published_at == datetime(2026, 12, 18, 22, 0) and not one.errors
    both = eurostat.fetch_series(["EA_GDP_REAL", "EA_UNRATE"])
    assert both.source_published_at is None  # two different dataset update times: unknown
    assert calls[0].endswith("une_rt_m/M.SA.TOTAL.PC_ACT.T.EA21?format=SDMX-CSV")


# ---------------------------------------------------------------- BIS

POL_HDR = (
    "FREQ,REF_AREA,UNIT_MEASURE,UNIT_MULT,TIME_FORMAT,COMPILATION,DECIMALS,SOURCE_REF,SUPP_INFO_BREAKS,TITLE,"
    "TIME_PERIOD,OBS_VALUE,OBS_STATUS,OBS_CONF,OBS_PRE_BREAK\n"
)
GB_COMP = "From 3 Aug 2006 onwards: official bank rate; from 6 May 1997 to 2 Aug 2006: repo rate."
CN_COMP = "From 20 Aug 2019 onwards: Loan Prime Rate  (1 year): from 1 Jan 1996 till 19 Aug 2019: Official lending rate."


def _pol(area: str, comp: str, rows: list[tuple[str, str, str]], unit: str = "368") -> str:
    return "".join(f'D,{area},{unit},0,,"{comp}",4,Src,,Policy rate,{p},{v},{s},F,\n' for p, v, s in rows)


def test_bis_policy_rates_parse_and_compress_to_change_dates():
    specs = [bis.BY_KEY["BIS_POLICY_GB"], bis.BY_KEY["BIS_POLICY_CN"]]
    text = POL_HDR + _pol(
        "GB",
        GB_COMP,
        [
            ("2026-01-01", "4", "A"),
            ("2026-01-02", "NaN", "M"),
            ("2026-01-03", "4", "A"),
            ("2026-01-04", "3.75", "A"),
        ],
    )
    text += _pol("CN", CN_COMP, [("2026-01-01", "3", "A"), ("2026-01-02", "3", "A")])
    parsed = bis.parse_csv(text, "WS_CBPOL", specs)
    assert [o.period for o in parsed["BIS_POLICY_GB"]] == [
        date(2026, 1, d) for d in (1, 3, 4)
    ]  # NaN day skipped
    gb = bis.change_points(parsed["BIS_POLICY_GB"])
    assert [(o.period, o.value) for o in gb] == [(date(2026, 1, 1), 4.0), (date(2026, 1, 4), 3.75)]
    assert bis.change_points(parsed["BIS_POLICY_CN"], prior=3.0) == []  # unchanged vs stored value
    assert len(bis.change_points(parsed["BIS_POLICY_CN"], prior=3.1)) == 1


def test_bis_policy_rejects_definition_or_unit_change_and_foreign_series():
    spec = [bis.BY_KEY["BIS_POLICY_CN"]]
    with pytest.raises(SourceError, match="definition changed"):
        bis.parse_csv(POL_HDR + _pol("CN", "From 1 Jan 2027 onwards: 7-day reverse repo", [("2027-01-01", "1.4", "A")]),
                      "WS_CBPOL", spec)  # fmt: skip
    with pytest.raises(SourceError, match="unit changed"):
        bis.parse_csv(POL_HDR + _pol("CN", CN_COMP, [("2026-01-01", "3", "A")], unit="999"), "WS_CBPOL", spec)
    with pytest.raises(SourceError, match="unexpected series"):
        bis.parse_csv(POL_HDR + _pol("GB", GB_COMP, [("2026-01-01", "4", "A")]), "WS_CBPOL", spec)
    with pytest.raises(SourceError, match="OBS_STATUS"):
        bis.parse_csv(POL_HDR + _pol("CN", CN_COMP, [("2026-01-01", "3", "Z")]), "WS_CBPOL", spec)


XRU_HDR = (
    "FREQ,REF_AREA,CURRENCY,COLLECTION,UNIT_MULT,DECIMALS,AVAILABILITY,TITLE,TIME_PERIOD,OBS_VALUE,OBS_STATUS,"
    "OBS_PRE_BREAK,OBS_CONF\n"
)


def test_bis_fx_units_are_national_currency_per_usd_as_published():
    specs = [bis.BY_KEY["BIS_USDGBP"], bis.BY_KEY["BIS_USDJPY"]]
    title = " Exchange rates against USD United Kingdom - Pound (sterling) - Daily - Average of observations"
    text = (
        XRU_HDR
        + f"D,GB,GBP,A,0,6,A,{title},2026-12-14,0.75,A,,F\nD,GB,GBP,A,0,6,A,{title},2026-12-13,NaN,M,,F\n"
    )
    text += "D,JP,JPY,A,0,6,A, Exchange rates against USD Japan - Yen,2026-12-14,150.5,A,,F\n"
    parsed = bis.parse_csv(text, "WS_XRU", specs)
    assert [(o.period, o.value) for o in parsed["BIS_USDGBP"]] == [(date(2026, 12, 14), 0.75)]  # not inverted
    assert parsed["BIS_USDJPY"][0].value == 150.5
    with pytest.raises(SourceError, match="no longer a USD rate"):
        bis.parse_csv(
            XRU_HDR + "D,GB,GBP,E,0,6,A, Exchange rates against USD,2026-12-14,0.75,A,,F\n", "WS_XRU", specs
        )


def test_bis_long_cpi_keeps_gaps_and_checks_unit():
    specs = [bis.BY_KEY["BIS_CPI_CN_YOY"]]
    hdr = "FREQ,REF_AREA,UNIT_MEASURE,UNIT_MULT,TIME_FORMAT,BREAKS,COVERAGE,DECIMALS,TITLE_TS,TIME_PERIOD,OBS_VALUE,OBS_CONF,OBS_PRE_BREAK,OBS_STATUS\n"  # noqa: E501
    rows = [("1995-12", "NaN", "M"), ("1996-01", "9", "A"), ("1996-02", "NaN", "Q"), ("1996-03", "8.5", "P")]
    text = hdr + "".join(f"M,CN,771,0,,,,,,{p},{v},F,,{s}\n" for p, v, s in rows)
    obs = bis.parse_csv(text, "WS_LONG_CPI", specs)["BIS_CPI_CN_YOY"]
    assert [(o.period, o.value) for o in obs] == [
        (date(1996, 1, 1), 9.0),
        (date(1996, 2, 1), None),
        (date(1996, 3, 1), 8.5),
    ]
    assert "suppressed" in obs[1].footnote and "Provisional" in obs[2].footnote
    with pytest.raises(SourceError, match="unexpected series"):  # unit is part of the key: index, not y/y
        bis.parse_csv(text.replace(",771,", ",628,"), "WS_LONG_CPI", specs)
    with pytest.raises(SourceError, match="UNIT_MULT"):
        bis.parse_csv(text.replace(",771,0,", ",771,3,"), "WS_LONG_CPI", specs)


def test_bis_urls_window_and_prior(store):
    pol = [bis.BY_KEY["BIS_POLICY_GB"], bis.BY_KEY["BIS_POLICY_CN"]]
    assert (
        bis.flow_url("WS_CBPOL", pol)
        == "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.GB+CN?format=csv"
    )
    fx = [bis.BY_KEY["BIS_USDGBP"], bis.BY_KEY["BIS_USDCNY"]]
    assert bis.flow_url("WS_XRU", fx, date(2026, 1, 2)).endswith(
        "/WS_XRU/1.0/D.GB+CN.GBP+CNY.A?format=csv&c%5BTIME_PERIOD%5D=ge:2026-01-02"
    )
    assert bis.flow_url("WS_LONG_CPI", [bis.BY_KEY["BIS_CPI_GB_YOY"]]).endswith(
        "/WS_LONG_CPI/1.0/M.GB.771?format=csv"
    )
    assert bis._window_start(store, pol, backfill=False) is None  # empty store: full history
    run_id, at = store.start_run("bis")
    store.write_observations(
        [Obs("BIS_POLICY_GB", date(2020, 3, 19), 0.1), Obs("BIS_POLICY_CN", date(2025, 5, 20), 3.0)],
        run_id,
        at,
    )
    start = bis._window_start(store, pol, backfill=False)
    assert start == date.today() - timedelta(days=bis.DAILY_LOOKBACK_DAYS)
    assert bis._window_start(store, pol, backfill=True) is None
    assert bis._window_start(store, [bis.BY_KEY["BIS_CPI_GB_YOY"]], backfill=False) is None  # monthly: full
    assert bis._prior(store, "BIS_POLICY_GB", start) == 0.1
    assert bis._prior(store, "BIS_POLICY_GB", date(2020, 3, 19)) is None  # nothing stored strictly before


def test_bis_fetch_series_compresses_policy_against_store(monkeypatch, store):
    run_id, at = store.start_run("bis")
    store.write_observations([Obs("BIS_POLICY_CN", date(2025, 5, 20), 3.0)], run_id, at)
    recent = (date.today() - timedelta(days=5)).isoformat()
    body = POL_HDR + _pol("CN", CN_COMP, [(recent, "3", "A")])
    calls: list[str] = []
    _mock_client(monkeypatch, bis, lambda req: httpx.Response(200, text=body), calls)
    res = bis.fetch_series(["BIS_POLICY_CN"], store)
    assert res.observations == [] and not res.errors and "since" in res.notes[0]
    assert "c%5BTIME_PERIOD%5D=ge:" in calls[0]


# ---------------------------------------------------------------- OECD

QNA_HDR = (
    "DATAFLOW,FREQ,ADJUSTMENT,REF_AREA,SECTOR,COUNTERPART_SECTOR,TRANSACTION,INSTR_ASSET,ACTIVITY,EXPENDITURE,"
    "UNIT_MEASURE,PRICE_BASE,TRANSFORMATION,TABLE_IDENTIFIER,TIME_PERIOD,OBS_VALUE,REF_YEAR_PRICE,BASE_PER,"
    "CONF_STATUS,DECIMALS,OBS_STATUS,UNIT_MULT,CURRENCY\n"
)


def _qna(
    area: str, unit: str, transf: str, period: str, value: str, ref_year: str, mult: str, status: str = "A"
):
    return (
        f"OECD.SDD.NAD:DSD_NAMAIN1@DF_QNA(1.1),Q,Y,{area},S1,S1,B1GQ,_Z,_Z,_Z,{unit},L,{transf},T0102,{period},"
        f"{value},{ref_year},,F,1,{status},{mult},X\n"
    )


def test_oecd_flow_key_batches_series_of_one_dataflow():
    specs = [oecd.BY_KEY[k] for k in ("OECD_GB_GDP_REAL", "OECD_CN_GDP_YOY", "OECD_CN_GDP_QOQ")]
    assert oecd.flow_key(oecd.QNA, specs) == "Q.Y.GBR+CHN.S1.S1.B1GQ._Z._Z._Z.XDC+PC.L.N+GY+G1.T0102"
    assert oecd.flow_url(oecd.QNA, specs[:1]) == (
        "https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1/"
        "Q.Y.GBR.S1.S1.B1GQ._Z._Z._Z.XDC.L.N.T0102?format=csvfile"
    )


def test_oecd_parse_ignores_cross_product_rows_and_validates_attributes():
    specs = [oecd.BY_KEY["OECD_GB_GDP_REAL"], oecd.BY_KEY["OECD_CN_GDP_YOY"]]
    text = QNA_HDR
    text += _qna("GBR", "XDC", "N", "2026-Q3", "700000", "2024", "6")
    text += _qna("GBR", "XDC", "N", "2026-Q2", "690000", "2024", "6", status="P")
    text += _qna("GBR", "PC", "GY", "2026-Q3", "1.9", "", "0")  # cross-product series we did not ask for
    text += _qna("CHN", "PC", "GY", "2026-Q3", "4.5", "", "")  # blank multiplier = 10^0
    parsed = oecd.parse_csv(text, oecd.QNA, specs)
    gb = parsed["OECD_GB_GDP_REAL"]
    assert [(o.period, o.value) for o in gb] == [(date(2026, 4, 1), 690000.0), (date(2026, 7, 1), 700000.0)]
    assert gb[0].footnote == "OBS_STATUS=P (Provisional value)" and gb[1].footnote is None
    assert [o.value for o in parsed["OECD_CN_GDP_YOY"]] == [4.5]
    with pytest.raises(SourceError, match="REF_YEAR_PRICE changed"):
        oecd.parse_csv(QNA_HDR + _qna("GBR", "XDC", "N", "2026-Q3", "1", "2025", "6"), oecd.QNA, specs)
    with pytest.raises(SourceError, match="UNIT_MULT changed"):
        oecd.parse_csv(QNA_HDR + _qna("GBR", "XDC", "N", "2026-Q3", "1", "2024", "3"), oecd.QNA, specs)
    with pytest.raises(SourceError, match="unknown OBS_STATUS"):
        oecd.parse_csv(
            QNA_HDR + _qna("CHN", "PC", "GY", "2026-Q3", "1", "", "0", status="Z"), oecd.QNA, specs
        )
    with pytest.raises(SourceError, match="missing columns"):
        oecd.parse_csv("REF_AREA,TIME_PERIOD\nGBR,2026-Q3\n", oecd.QNA, specs)


def test_oecd_ip_rebase_is_rejected():
    spec = oecd.BY_KEY["OECD_GB_IP"]
    hdr = "DATAFLOW,REF_AREA,FREQ,MEASURE,UNIT_MEASURE,ACTIVITY,ADJUSTMENT,TRANSFORMATION,TIME_HORIZ,METHODOLOGY,TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT_MULT,DECIMALS,BASE_PER\n"  # noqa: E501
    row = "X,GBR,M,PRVM,IX,BTE,Y,_Z,_Z,N,2026-09,101.9,A,0,2,{base}\n"
    assert oecd.parse_csv(hdr + row.format(base="2015"), oecd.INDSERV, [spec])["OECD_GB_IP"][0].value == 101.9
    with pytest.raises(SourceError, match="BASE_PER changed"):
        oecd.parse_csv(hdr + row.format(base="2021"), oecd.INDSERV, [spec])


def test_oecd_rate_limit_is_not_retried(monkeypatch):
    calls: list[str] = []
    _mock_client(monkeypatch, oecd, lambda req: httpx.Response(429, headers={"Retry-After": "3600"}), calls)
    with pytest.raises(SourceError, match="429"):
        oecd.fetch_series(["OECD_GB_IRLT", "OECD_GB_UNRATE"], pause=0)
    assert len(calls) == 2  # one request per dataflow, no retries


def test_oecd_and_bis_registered_keys_have_specs():
    from macro_lab.registry import Source, for_source

    assert {i.key for i in for_source(Source.OECD)} <= set(oecd.BY_KEY)
    assert {i.key for i in for_source(Source.BIS)} <= set(bis.BY_KEY)
    assert "OECD_CN_IRLT" not in {
        i.key for i in for_source(Source.OECD)
    }  # provenance ambiguous: not registered


def test_new_keys_do_not_collide_with_other_sources():
    from macro_lab.registry import BY_KEY

    for module in (eurostat, bis, oecd):
        for key in module.BY_KEY:
            if key in BY_KEY:  # once registered, the key must belong to this adapter's source
                assert BY_KEY[key].source.value == module.SOURCE_VALUE


# ---------------------------------------------------------------- live (one per source; run with -m live)


@pytest.mark.live
def test_live_eurostat_unemployment():
    res = eurostat.fetch_series(["EA_UNRATE"])
    assert not res.errors and res.observations[-1].value is not None


@pytest.mark.live
def test_live_bis_long_cpi():
    res = bis.fetch_series(["BIS_CPI_CN_YOY", "BIS_CPI_GB_YOY"])
    assert not res.errors and {o.series_key for o in res.observations} == {"BIS_CPI_CN_YOY", "BIS_CPI_GB_YOY"}


@pytest.mark.live
def test_live_oecd_gb_long_rate():
    res = oecd.fetch_series(["OECD_GB_IRLT"])
    assert not res.errors and res.observations[0].period.year <= 1960
