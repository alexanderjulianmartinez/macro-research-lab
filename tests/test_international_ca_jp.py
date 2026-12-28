"""Canada and Japan adapters (BoC, StatCan, BoJ, MOF, e-Stat, ESRI) against small synthetic payloads shaped like the
real responses (values are made up). Nothing here touches the network except the `live` tests."""

import io
import json
from datetime import date, datetime, timedelta

import pytest

from macro_lab.http import SourceError
from macro_lab.sources import boc, boj, esri, estat, mof_japan, statcan
from macro_lab.store import Obs

ALL = [boc, statcan, boj, mof_japan, estat, esri]


# ---------------------------------------------------------------- shared
@pytest.mark.parametrize("mod", ALL)
def test_registered_keys_have_adapter_specs(mod):
    from macro_lab.registry import Source, for_source

    registered = {i.key for i in for_source(Source(mod.SOURCE_VALUE))}
    assert registered and registered <= {s.key for s in mod.SERIES}


@pytest.mark.parametrize("mod", ALL)
def test_series_keys_are_unique_and_prefixed(mod):
    keys = [s.key for s in mod.SERIES]
    assert len(keys) == len(set(keys))
    assert all(k.startswith(("CA_", "JP_")) or k in ("USDCAD", "USDJPY") for k in keys)


# ---------------------------------------------------------------- Bank of Canada Valet
def _valet(sid: str, rows: list[tuple[str, str | None]], unit="Percent", freq="Business daily") -> str:
    obs = [{"d": d} | ({sid: {"v": v}} if v is not None else {}) for d, v in rows]
    return json.dumps(
        {
            "terms": {"url": "https://www.bankofcanada.ca/terms/"},
            "seriesDetail": {sid: {"label": sid, "metadata": {"unit": unit, "frequency": freq}}},
            "observations": obs,
        }
    )


def test_boc_parse_sorts_and_skips_missing_dates():
    spec = boc.BY_KEY["CA_POLICY_RATE"]
    text = _valet("V39079", [("2026-12-10", "2.75"), ("2026-12-09", "2.50"), ("2026-12-11", None)])
    obs = boc.parse_json(text, spec)
    assert [(o.period, o.value) for o in obs] == [(date(2026, 12, 9), 2.5), (date(2026, 12, 10), 2.75)]
    assert all(o.series_key == "CA_POLICY_RATE" for o in obs)


def test_boc_monthly_core_and_fx_units():
    trim = boc.parse_json(
        _valet("CPI_TRIM", [("2026-11-01", "1.7")], freq="Monthly"), boc.BY_KEY["CA_CPI_TRIM"]
    )
    assert trim[0].period == date(2026, 11, 1) and trim[0].value == 1.7
    fx = boc.BY_KEY["USDCAD"]
    assert boc.parse_json(_valet("FXUSDCAD", [("2026-12-18", "1.4426")], unit=fx.unit), fx)[0].value == 1.4426


def test_boc_rejects_unit_frequency_terms_and_empty():
    spec = boc.BY_KEY["CA_CPI_TRIM"]
    with pytest.raises(SourceError, match="unit"):
        boc.parse_json(_valet("CPI_TRIM", [("2026-11-01", "1.7")], unit="Index", freq="Monthly"), spec)
    with pytest.raises(SourceError, match="frequency"):
        boc.parse_json(_valet("CPI_TRIM", [("2026-11-01", "1.7")], freq="Quarterly"), spec)
    doc = json.loads(_valet("CPI_TRIM", [("2026-11-01", "1.7")], freq="Monthly"))
    doc["terms"]["url"] = "https://example.org/other-terms"
    with pytest.raises(SourceError, match="terms"):
        boc.parse_json(json.dumps(doc), spec)
    with pytest.raises(SourceError, match="no observations"):
        boc.parse_json(_valet("CPI_TRIM", [("2026-11-01", None)], freq="Monthly"), spec)
    with pytest.raises(SourceError, match="seriesDetail"):
        boc.parse_json(_valet("CPI_MEDIAN", [("2026-11-01", "2.0")], freq="Monthly"), spec)


def test_boc_url_and_incremental_window(store):
    spec = boc.BY_KEY["USDCAD"]
    assert boc.series_url(spec) == "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json"
    assert boc.series_url(spec, date(2026, 1, 2)).endswith("?start_date=2026-01-02")
    assert boc._start(store, spec, backfill=False) is None
    run_id, at = store.start_run("boc")
    store.write_observations([Obs("USDCAD", date(2026, 12, 18), 1.44)], run_id, at)
    assert boc._start(store, spec, backfill=False) == date.today() - timedelta(days=boc.DAILY_LOOKBACK_DAYS)
    assert boc._start(store, spec, backfill=True) is None
    assert boc._start(store, boc.BY_KEY["CA_CPI_TRIM"], backfill=False) is None  # monthly: always full


def test_boc_excludes_candeal_bond_yields():
    assert not {s.sid for s in boc.SERIES} & {"BD.CDN.2YR.DQ.YLD", "BD.CDN.10YR.DQ.YLD"}


# ---------------------------------------------------------------- Statistics Canada WDS
def _point(ref: str, value, freq=6, scalar=0, symbol=0, status=0, released="2026-12-04T08:30"):
    return {
        "refPer": ref,
        "value": value,
        "frequencyCode": freq,
        "scalarFactorCode": scalar,
        "symbolCode": symbol,
        "statusCode": status,
        "releaseTime": released,
    }


def _wds_data(spec, points) -> dict:
    return {
        "status": "SUCCESS",
        "object": {
            "productId": spec.product,
            "coordinate": spec.coordinate,
            "vectorId": spec.vector,
            "vectorDataPoint": points,
        },
    }


def _wds_info(spec, **override) -> dict:
    obj = {
        "vectorId": spec.vector,
        "productId": spec.product,
        "coordinate": spec.coordinate,
        "frequencyCode": spec.freq,
        "scalarFactorCode": spec.scalar,
        "memberUomCode": spec.uom,
        "terminated": 0,
    }
    return {"status": "SUCCESS", "object": obj | override}


def test_statcan_parse_matches_vectors_out_of_order_and_converts_release_time():
    ur, gdp = statcan.BY_KEY["CA_UNRATE"], statcan.BY_KEY["CA_GDP_REAL"]
    text = json.dumps(
        [
            _wds_data(gdp, [_point("2026-07-01", 2547648.0, freq=9, scalar=6, released="2026-11-30T08:30")]),
            _wds_data(ur, [_point("2026-10-01", 6.7), _point("2026-11-01", 6.4, symbol=1)]),
        ]
    )
    obs, released, errors = statcan.parse_data(text, [ur, gdp])
    assert not errors
    assert [(o.period, o.value, o.footnote) for o in obs["CA_UNRATE"]] == [
        (date(2026, 10, 1), 6.7, None),
        (date(2026, 11, 1), 6.4, "preliminary (p)"),
    ]
    assert obs["CA_GDP_REAL"][0].value == 2547648.0
    assert released["CA_UNRATE"] == datetime(2026, 12, 4, 13, 30)  # 08:30 EST = 13:30 UTC
    assert released["CA_GDP_REAL"] == datetime(2026, 11, 30, 13, 30)


def test_statcan_rejects_scalar_change_unknown_codes_and_keeps_na_as_null():
    ur = statcan.BY_KEY["CA_UNRATE"]
    _, _, errors = statcan.parse_data(
        json.dumps([_wds_data(ur, [_point("2026-11-01", 6400.0, scalar=3)])]), [ur]
    )
    assert "scalar" in errors["CA_UNRATE"]
    _, _, errors = statcan.parse_data(
        json.dumps([_wds_data(ur, [_point("2026-11-01", 6.4, status=99)])]), [ur]
    )
    assert "unknown" in errors["CA_UNRATE"]
    pts = [_point("2026-09-01", 6.5), _point("2026-10-01", None, status=1), _point("2026-11-01", 6.4)]
    obs, _, errors = statcan.parse_data(json.dumps([_wds_data(ur, pts)]), [ur])
    assert not errors and obs["CA_UNRATE"][1].value is None and ".." in obs["CA_UNRATE"][1].footnote
    _, _, errors = statcan.parse_data(json.dumps([{"status": "FAILED", "object": "Invalid vector"}]), [ur])
    assert "no data" in errors["CA_UNRATE"]


def test_statcan_series_info_validation():
    cpi, ip = statcan.BY_KEY["CA_CPI"], statcan.BY_KEY["CA_IP"]
    ok = json.dumps([_wds_info(cpi), _wds_info(ip)])
    assert statcan.validate_info(ok, [cpi, ip]) == {}
    rebased = json.dumps([_wds_info(cpi, memberUomCode=999), _wds_info(ip, terminated=1)])
    errs = statcan.validate_info(rebased, [cpi, ip])
    assert "memberUomCode" in errs["CA_CPI"] and "terminated" in errs["CA_IP"]


def test_statcan_latest_n(store):
    assert statcan._latest_n(store, "CA_CPI", backfill=False) == statcan.FULL_N
    run_id, at = store.start_run("statcan")
    store.write_observations([Obs("CA_CPI", date(2026, 11, 1), 169.7)], run_id, at)
    assert statcan._latest_n(store, "CA_CPI", backfill=False) == statcan.INCREMENTAL_N
    assert statcan._latest_n(store, "CA_CPI", backfill=True) == statcan.FULL_N


# ---------------------------------------------------------------- Bank of Japan API
def _boj(code: str, dates, values, unit="percent per annum", status=200, nextpos=None) -> str:
    return json.dumps(
        {
            "STATUS": status,
            "MESSAGEID": "M181000I" if status == 200 else "M181005E",
            "MESSAGE": "Successfully completed" if status == 200 else "Invalid parameter",
            "NEXTPOSITION": nextpos,
            "RESULTSET": [
                {
                    "SERIES_CODE": code,
                    "UNIT": unit,
                    "FREQUENCY": "DAILY",
                    "LAST_UPDATE": 20261218,
                    "VALUES": {"SURVEY_DATES": dates, "VALUES": values},
                }
            ],
        }
    )


def test_boj_parse_skips_weekend_nulls():
    spec = boj.BY_KEY["JP_CALL_RATE"]
    obs, lu = boj.parse_json(_boj("STRDCLUCON", [20261211, 20261212, 20261214], [1.227, None, 1.228]), spec)
    assert [(o.period, o.value) for o in obs] == [(date(2026, 12, 11), 1.227), (date(2026, 12, 14), 1.228)]
    assert lu == "20261218"


def test_boj_rejects_unit_errors_paging_and_mismatched_lengths():
    fx = boj.BY_KEY["USDJPY"]
    with pytest.raises(SourceError, match="unit"):
        boj.parse_json(_boj("FXERD04", [20261216], [162.1], unit="Dollars per yen"), fx)
    with pytest.raises(SourceError, match="API status"):
        boj.parse_json(_boj("FXERD04", [], [], status=400), fx)
    with pytest.raises(SourceError, match="paged"):
        boj.parse_json(_boj("FXERD04", [20261216], [162.1], unit=fx.unit, nextpos=255), fx)
    with pytest.raises(SourceError, match="dates but"):
        boj.parse_json(_boj("FXERD04", [20261216, 20261217], [162.1], unit=fx.unit), fx)
    with pytest.raises(SourceError, match="one result set"):
        boj.parse_json(_boj("FXERD01", [20261216], [162.1], unit=fx.unit), fx)


def test_boj_url():
    spec = boj.BY_KEY["USDJPY"]
    assert boj.series_url(spec) == (
        "https://www.stat-search.boj.or.jp/api/v1/getDataCode?format=json&lang=en&db=FM08&code=FXERD04"
    )
    assert boj.series_url(spec, date(2025, 11, 14)).endswith("&startDate=202511")


# ---------------------------------------------------------------- MOF JGB CSV
MOF_HDR = "Interest Rate,,,,,,,,,,,,,,,(Unit : %)\nDate,1Y,2Y,3Y,4Y,5Y,6Y,7Y,8Y,9Y,10Y,15Y,20Y,25Y,30Y,40Y\n"


def _mof_row(d: str, y2: str, y10: str) -> str:
    return f"{d},1.0,{y2},1,1,1,1,1,1,1,{y10},-,-,-,-,-\n"


def test_mof_parse_history_skips_leading_dashes_and_keeps_inner_gaps():
    text = (
        MOF_HDR
        + _mof_row("1978/5/19", "6.1", "-")
        + _mof_row("1978/5/22", "-", "-")
        + _mof_row("1986/7/5", "5.2", "5.103")
    )
    out = mof_japan.parse_csv(text, mof_japan.SERIES)
    assert [(o.period, o.value) for o in out["JP_GOV_10Y"]] == [(date(1986, 7, 5), 5.103)]
    y2 = out["JP_GOV_2Y"]
    assert [o.value for o in y2] == [6.1, None, 5.2] and y2[1].footnote == mof_japan.NO_VALUE


def test_mof_current_month_file_with_trailing_note_in_shift_jis():
    text = (
        "Interest Rate (December 2026),,,,,,,,,,,,,,,(Unit : %)\nDate,1Y,2Y,3Y,4Y,5Y,6Y,7Y,8Y,9Y,10Y,15Y,20Y,25Y,30Y,40Y\n"
        + _mof_row("2026/12/17", "1.865", "2.701")
        + ",,,,,,,,,,,,,,,\n"
        + '"  ※If you cannot download the latest csv data, please clear the browser\'s cache.",,,,,,,,,,,,,,,\n'
    )
    out = mof_japan.parse_csv(mof_japan.decode(text.encode("cp932")), mof_japan.SERIES)
    assert out["JP_GOV_2Y"] == [Obs("JP_GOV_2Y", date(2026, 12, 17), 1.865)]
    assert out["JP_GOV_10Y"][0].value == 2.701


def test_mof_rejects_unit_and_header_changes():
    with pytest.raises(SourceError, match="Unit"):
        mof_japan.parse_csv(
            MOF_HDR.replace("(Unit : %)", "(Unit : bp)") + _mof_row("2026/12/17", "1", "2"), mof_japan.SERIES
        )
    with pytest.raises(SourceError, match="missing"):
        mof_japan.parse_csv(
            MOF_HDR.replace(",10Y,", ",10Yr,") + _mof_row("2026/12/17", "1", "2"), mof_japan.SERIES
        )


def test_mof_merge_and_history_schedule(store):
    hist = {"JP_GOV_10Y": [Obs("JP_GOV_10Y", date(2026, 11, 30), 2.71)]}
    cur = {
        "JP_GOV_10Y": [
            Obs("JP_GOV_10Y", date(2026, 11, 30), 2.70),
            Obs("JP_GOV_10Y", date(2026, 12, 1), 2.72),
        ]
    }
    merged = mof_japan.merge(hist, cur)["JP_GOV_10Y"]
    assert [(o.period, o.value) for o in merged] == [(date(2026, 11, 30), 2.70), (date(2026, 12, 1), 2.72)]
    keys = ["JP_GOV_10Y"]
    assert mof_japan.need_history(store, keys, False, date(2026, 12, 18))  # empty store
    run_id, at = store.start_run("mof_japan")
    store.write_observations([Obs("JP_GOV_10Y", date(2026, 12, 17), 2.7)], run_id, at)
    assert not mof_japan.need_history(store, keys, False, date(2026, 12, 18))
    assert mof_japan.need_history(store, keys, False, date(2027, 1, 4))  # first week: pick up month-end days
    assert mof_japan.need_history(store, keys, True, date(2026, 12, 18))


# ---------------------------------------------------------------- e-Stat: CPI CSV
def _cpi_csv(names: list[str], codes: list[str], rows: list[list[str]]) -> bytes:
    lines = [
        "類・品目," + ",".join("x" for _ in names),
        "Group/Item," + ",".join(f'"{n}"' for n in names),
        "類・品目符号(Group/Item code)," + ",".join(codes),
        "含類総連番(Serial number)," + ",".join("1" for _ in names),
        "ウエイト(Weight)," + ",".join("" for _ in names),
        "ウエイト１万分比(Weight per 10000)," + ",".join("" for _ in names),
    ] + [",".join(r) for r in rows]
    return ("\n".join(lines) + "\n").encode("cp932")


SA_NAMES = [
    "All items, seasonally adjusted",
    "All items, less fresh food, seasonally adjusted",
    "All items, less fresh food and energy, seasonally adjusted",
]


def test_estat_cpi_sa_parse_and_filename_check():
    content = _cpi_csv(
        SA_NAMES,
        ["0901", "0902", "0906"],
        [["202610", "102.9", "102.8", "103.0"], ["202611", "103.4", "103.5", "103.2"]],
    )
    specs = [estat.BY_KEY[k] for k in ("JP_CPI", "JP_CPI_CORE", "JP_CPI_XFE")]
    out = estat.parse_file("cpi_sa", content, "zmi2025c.csv", specs)
    assert [(o.period, o.value) for o in out["JP_CPI_XFE"]] == [
        (date(2026, 10, 1), 103.0),
        (date(2026, 11, 1), 103.2),
    ]
    with pytest.raises(SourceError, match="base revision"):
        estat.parse_file("cpi_sa", content, "zmi2030c.csv", specs)


def test_estat_cpi_yoy_skips_leading_blanks_and_rejects_relabelled_codes():
    rows = [["197001", "", "", "7.8"], ["197101", "7.7", "", "7.0"], ["197102", "7.0", "6.5", "6.9"]]
    content = _cpi_csv(
        ["All items", "All items, less fresh food", "All items, less imputed rent"],
        ["0001", "0161", "0163"],
        rows,
    )
    specs = [estat.BY_KEY["JP_CPI_YOY"], estat.BY_KEY["JP_CPI_CORE_YOY"]]
    out = estat.parse_file("cpi_yoy", content, "zmy2025s.csv", specs)
    assert [o.period for o in out["JP_CPI_YOY"]] == [date(1971, 1, 1), date(1971, 2, 1)]
    assert [o.value for o in out["JP_CPI_CORE_YOY"]] == [6.5]
    bad = _cpi_csv(["Food", "All items, less fresh food"], ["0001", "0161"], rows)
    with pytest.raises(SourceError, match="expected 'All items'"):
        estat.parse_file("cpi_yoy", bad, "zmy2025s.csv", specs)


def test_content_filename():
    assert estat.content_filename("attachment; filename*=UTF-8''lt01-a10.xlsx") == "lt01-a10.xlsx"
    assert estat.content_filename(None) == ""


# ---------------------------------------------------------------- e-Stat: LFS and IIP Excel
def _xlsx(sheet: str, rows: list[list]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _lfs_rows(data: list[list]) -> list[list]:
    pad = [None] * 15
    return [
        ["[Basic Tabulation]", None, None, None, "Historical data 1  a-1    Major items"],
        [None] * 5,
        ["Year and month", None, None, None, "　季節調整値　　　Seasonally adjusted series"],
        [None, None, None, None, "Labour force", *pad, "Unemployment rate  (percent)"],
        [None, None, None, None, "Both sexes", *pad, "Both sexes"],
        *data,
    ]


def test_estat_lfs_parse_era_years_notes_and_tail_placeholders():
    data = [
        ["昭和47年", "6月", "June", "*", 5000, *([None] * 15), 1.4],
        [None, "7月", "July", None, 5000, *([None] * 15), 1.3],
        ["平成23年", "3月", "Mar.", None, 6000, *([None] * 15), 4.7],
        ["令和 8年", "1月", "Jan.", None, 6900, *([None] * 15), 2.7],
        [2026, "2月", "Feb.", None, 6900, *([None] * 15), 2.6],
        [None, "3月", "Mar.", None, None, *([None] * 15), None],
    ]
    # non-consecutive months are rejected, so build three separate consecutive blocks
    content = _xlsx(estat.LFS_SHEET, _lfs_rows(data[:2]))
    obs = estat.parse_file("lfs", content, "lt01-a10.xlsx", [estat.BY_KEY["JP_UNRATE"]])["JP_UNRATE"]
    assert [(o.period, o.value) for o in obs] == [(date(1972, 6, 1), 1.4), (date(1972, 7, 1), 1.3)]
    assert "Okinawa" in obs[0].footnote and obs[1].footnote is None
    obs = estat.parse_file(
        "lfs", _xlsx(estat.LFS_SHEET, _lfs_rows([data[2]])), "lt01-a10.xlsx", [estat.BY_KEY["JP_UNRATE"]]
    )["JP_UNRATE"]
    assert obs[0].period == date(2011, 3, 1) and "Supplementary" in obs[0].footnote
    obs = estat.parse_file(
        "lfs", _xlsx(estat.LFS_SHEET, _lfs_rows(data[3:])), "lt01-a10.xlsx", [estat.BY_KEY["JP_UNRATE"]]
    )["JP_UNRATE"]
    assert [(o.period, o.value) for o in obs] == [
        (date(2026, 1, 1), 2.7),
        (date(2026, 2, 1), 2.6),
    ]  # Mar placeholder dropped


def test_estat_lfs_rejects_gaps_and_wrong_sheet():
    data = [
        ["令和 8年", "1月", "Jan.", None, 1, *([None] * 15), 2.7],
        [None, "3月", "Mar.", None, 1, *([None] * 15), 2.6],
    ]
    with pytest.raises(SourceError, match="consecutive"):
        estat.parse_file(
            "lfs", _xlsx(estat.LFS_SHEET, _lfs_rows(data)), "lt01-a10.xlsx", [estat.BY_KEY["JP_UNRATE"]]
        )
    with pytest.raises(SourceError, match="sheet"):
        estat.parse_file(
            "lfs", _xlsx("原数値", _lfs_rows(data[:1])), "lt01-a10.xlsx", [estat.BY_KEY["JP_UNRATE"]]
        )


def _iip_rows(
    title="項目：総合季節調整済指数【月次】付加価値額生産（2020＝100.0）", periods=(202608, 202609, "P202610")
):
    return [
        [title],
        [None, None, "時系列コード", 1, 2, 3],
        ["品目番号", "品目名称", "付加生産ウエイト", *periods],
        [1000000000, "鉱工業", 10000, 101.9, 103.9, 102.4],
        [1100000000, "製造工業", 9983.5, 102.0, 104.0, "X"],
    ]


def test_estat_iip_parse_marks_preliminary():
    obs = estat.parse_file(
        "iip", _xlsx(estat.IIP_SHEET, _iip_rows()), "b2020_gsm1j.xlsx", [estat.BY_KEY["JP_IP"]]
    )["JP_IP"]
    assert [(o.period, o.value, o.footnote) for o in obs] == [
        (date(2026, 8, 1), 101.9, None),
        (date(2026, 9, 1), 103.9, None),
        (date(2026, 10, 1), 102.4, "Preliminary (P)"),
    ]


def test_estat_iip_rejects_rebased_or_unadjusted_sheet():
    rebased = _iip_rows(title="項目：総合季節調整済指数【月次】付加価値額生産（2025＝100.0）")
    with pytest.raises(SourceError, match="2020=100"):
        estat.parse_file("iip", _xlsx(estat.IIP_SHEET, rebased), "b2020_gsm1j.xlsx", [estat.BY_KEY["JP_IP"]])
    with pytest.raises(SourceError, match="expected"):
        estat.parse_file(
            "iip", _xlsx(estat.IIP_SHEET, _iip_rows()), "b2025_gsm1j.xlsx", [estat.BY_KEY["JP_IP"]]
        )


# ---------------------------------------------------------------- ESRI GDP
ESRI_CSV = (
    "実質季節調整系列,,,(単位:2020暦年連鎖価格、10億円)\n"
    '"Real, Seasonally Adjusted Series",,,(Billions of Chained (2020) Yen)\n'
    ",国内総生産(支出側),民間最終消費支出,\n"
    ",,,\n,,,\n"
    ",GDP(Expenditure Approach),PrivateConsumption,\n"
    ",,,\n"
    '2025/ 7- 9.,"597,734.1 ","310,961.9 ",\n'
    '10-12.,"599,263.5 ","311,079.3 ",\n'
    '2026/ 1- 3.,"602,236.6 ","313,270.4 ",\n'
    '4- 6.,"605,555.5 ","312,075.0 ",\n'
    "＊年率で表示している。,,,\n"
)


def test_esri_parse_quarters_and_unit_checks():
    obs = esri.parse_csv(ESRI_CSV, esri.BY_KEY["JP_GDP_REAL"])
    assert [(o.period, o.value) for o in obs] == [
        (date(2025, 7, 1), 597734.1),
        (date(2025, 10, 1), 599263.5),
        (date(2026, 1, 1), 602236.6),
        (date(2026, 4, 1), 605555.5),
    ]
    with pytest.raises(SourceError, match="unit"):
        esri.parse_csv(ESRI_CSV.replace("Chained (2020)", "Chained (2025)"), esri.BY_KEY["JP_GDP_REAL"])
    with pytest.raises(SourceError, match="annual rates"):
        esri.parse_csv(ESRI_CSV.replace("年率", "原系列"), esri.BY_KEY["JP_GDP_REAL"])


def test_esri_link_discovery():
    top = '<a href="/en/sna/data/sokuhou/files/2026/qe263_2/gdemenuea.html">Time series table</a>'
    menu = esri.find_menu_url(top)
    assert menu == "https://www.esri.cao.go.jp/en/sna/data/sokuhou/files/2026/qe263_2/gdemenuea.html"
    page = (
        '<a href="/jp/sna/data/data_list/sokuhou/files/2026/qe263_2/tables/gaku-jk2632.csv">Real, SA</a>'
        '<a href="/jp/sna/data/data_list/sokuhou/files/2026/qe263_2/tables/gaku-jg2632.csv">Real, Original</a>'
    )
    url = esri.find_csv_url(page, menu)
    assert url.endswith("/qe263_2/tables/gaku-jk2632.csv") and esri.release_id(url) == "qe263_2"
    with pytest.raises(SourceError, match="expected one"):
        esri.find_menu_url("<html>no links</html>")


# ---------------------------------------------------------------- live (one per source; run with -m live)
def _live_ok(res, keys):
    assert not res.errors
    assert {o.series_key for o in res.observations} == set(keys)


@pytest.mark.live
def test_live_boc():
    _live_ok(boc.fetch_series(["CA_POLICY_RATE", "CA_CPI_TRIM"]), ["CA_POLICY_RATE", "CA_CPI_TRIM"])


@pytest.mark.live
def test_live_statcan():
    _live_ok(statcan.fetch_series(["CA_UNRATE", "CA_GDP_REAL"]), ["CA_UNRATE", "CA_GDP_REAL"])


@pytest.mark.live
def test_live_boj():
    _live_ok(boj.fetch_series(["USDJPY"]), ["USDJPY"])


@pytest.mark.live
def test_live_mof_japan():
    _live_ok(mof_japan.fetch_series(["JP_GOV_10Y"]), ["JP_GOV_10Y"])


@pytest.mark.live
def test_live_estat():
    _live_ok(estat.fetch_series(["JP_CPI", "JP_UNRATE"]), ["JP_CPI", "JP_UNRATE"])


@pytest.mark.live
def test_live_esri():
    _live_ok(esri.fetch_series(["JP_GDP_REAL"]), ["JP_GDP_REAL"])
