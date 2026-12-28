"""Financial-conditions sources (H.8, extra SLOOS/CHGDEL ids, GZ/EBP, Kim–Wright, ACM, OFR FSI) and the
`financial-conditions-v1` report.

Offline only. Every fixture below is a small SYNTHETIC excerpt shaped like the real payload (read 2026-12-19); the
numbers are invented and live only in a temporary store (see conftest.py)."""

import io
import zipfile
from datetime import date, datetime, timedelta
from enum import StrEnum

import httpx
import pandas as pd
import pytest

from macro_lab import financial_conditions as FC
from macro_lab import registry as R
from macro_lab.http import SourceError
from macro_lab.sources import board_h8 as H8
from macro_lab.sources import board_release as B
from macro_lab.sources import gz_spread as GZ
from macro_lab.sources import ofr as OFR
from macro_lab.sources import term_premium as TP
from macro_lab.store import Obs

NS = (
    'xmlns:message="http://www.SDMX.org/resources/SDMXML/schemas/v1_0/message" '
    'xmlns:common="http://www.SDMX.org/resources/SDMXML/schemas/v1_0/common" '
    'xmlns:frb="http://www.federalreserve.gov/structure/compact/common"'
)


def sdmx(series: str) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<message:MessageGroup {NS}>
  <message:Header><message:ID>X</message:ID></message:Header>
  <frb:DataSet id="H8" xmlns:kf="http://www.federalreserve.gov/structure/compact/X">{series}</frb:DataSet>
</message:MessageGroup>""".encode()


def series(sid: str, unit: str, mult: str, freq: str, obs: list[tuple[str, str, str]]) -> str:
    body = "".join(f'<frb:Obs OBS_STATUS="{s}" OBS_VALUE="{v}" TIME_PERIOD="{p}" />' for s, v, p in obs)
    return f'<kf:Series FREQ="{freq}" SERIES_NAME="{sid}" UNIT="{unit}" UNIT_MULT="{mult}">{body}</kf:Series>'


def zipped(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
    return buf.getvalue()


def fake_request(responses: list[httpx.Response], seen: list[dict]):
    def fake(c, method, url, attempts=3, **kw):
        seen.append({"url": url, "headers": kw.get("headers", {})})
        return responses.pop(0)

    return fake


def no_network(*a, **k):
    raise AssertionError("network used")


def register(monkeypatch, *inds: R.Indicator):
    """Temporarily use these indicators in place of the registered ones for the same sources (isolated fixture)."""
    srcs = {i.source.value for i in inds}
    keep = [i for i in R.INDICATORS if i.source.value not in srcs]
    monkeypatch.setattr(R, "INDICATORS", [*keep, *inds])
    for mod in (H8, GZ, TP, OFR):
        monkeypatch.setattr(mod, "INDICATORS", R.INDICATORS)
    by_key = dict(R.BY_KEY) | {i.key: i for i in inds}
    monkeypatch.setattr(R, "BY_KEY", by_key)
    monkeypatch.setattr(FC, "BY_KEY", by_key)


def ind(key, source_value, sid, freq=R.Frequency.MONTHLY, profile=R.Profile.RATIO) -> R.Indicator:
    """A minimal Indicator whose `source` carries the adapter's SOURCE_VALUE (new Source members are not added)."""
    known = {s.value for s in R.Source}
    src = R.Source(source_value) if source_value in known else StrEnum("Proposed", {"X": source_value})["X"]
    return R.Indicator.model_construct(  # unvalidated: the proposed Source member does not exist yet
        key=key,
        name=key,
        desk=R.Desk.CREDIT,
        source=src,
        source_series_id=sid,
        frequency=freq,
        units="x",
        seasonal_adjustment="x",
        profile=profile,
        typical_release_lag_days=1,
        source_url="https://example.invalid",
    )


# ---------------------------------------------------------------- inert until registered
def test_financial_condition_sources_are_registered():
    from macro_lab.registry import Source, for_source

    for src in (Source.FED_BOARD_H8, Source.FED_BOARD_EBP, Source.FED_BOARD_KW, Source.NYFED_ACM, Source.OFR):
        assert for_source(src), src


# ---------------------------------------------------------------- H.8
H8_XML = sdmx(
    series(
        "B1001NCBAM",
        "Currency",
        "1000000",
        "129",
        [("A", "100.0", "2026-10-31"), ("A", "101.0", "2026-11-30")],
    )
    + series("B1001NCBCMG", "Percent:_Per_Year", "1", "129", [("A", "12.0", "2026-11-30")])
    + series("B1001NCBA", "Currency", "1000000", "19", [("A", "1.0", "2026-12-09")])  # weekly: not wanted
)


def test_h8_parses_monthly_levels_and_break_adjusted_growth():
    obs = H8.parse_zip(
        zipped({"H8_data.xml": H8_XML}), {"B1001NCBAM": "BANK_CREDIT", "B1001NCBCMG": "BANK_CREDIT_GROWTH"}
    )
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("BANK_CREDIT", date(2026, 10, 1), 100.0),
        ("BANK_CREDIT", date(2026, 11, 1), 101.0),
        ("BANK_CREDIT_GROWTH", date(2026, 11, 1), 12.0),
    ]


def test_h8_refuses_unit_change():
    bad = sdmx(series("B1001NCBAM", "Currency", "1000", "129", [("A", "1", "2026-11-30")]))
    with pytest.raises(SourceError, match="UNIT/UNIT_MULT/FREQ changed"):
        H8.parse_zip(zipped({"H8_data.xml": bad}), {"B1001NCBAM": "BANK_CREDIT"})


def test_h8_registry_ids_must_match_adapter(monkeypatch):
    register(monkeypatch, ind("BANK_CREDIT", H8.SOURCE_VALUE, "H8:B1001NCBA"))
    with pytest.raises(SourceError, match="!= H8:B1001NCBAM"):
        H8.registered()


def test_h8_fetch_conditional_get(store, monkeypatch):
    register(monkeypatch, ind("BANK_CREDIT", H8.SOURCE_VALUE, "H8:B1001NCBAM", profile=R.Profile.LEVEL_M))
    lm = "Fri, 18 Dec 2026 21:15:00 GMT"
    seen: list[dict] = []
    ok = httpx.Response(
        200, content=zipped({"H8_data.xml": H8_XML}), headers={"last-modified": lm, "etag": '"e"'}
    )
    monkeypatch.setattr(H8, "request", fake_request([ok], seen))
    res = H8.fetch(store)
    assert [o.value for o in res.observations] == [100.0, 101.0] and seen[0]["headers"] == {}
    assert str(res.source_published_at) == "2026-12-18 21:15:00" and res.raw_paths
    store.write_observations(res.observations, "r1", datetime(2026, 12, 19))
    monkeypatch.setattr(H8, "request", fake_request([httpx.Response(304)], seen))
    assert H8.fetch(store).not_modified
    assert seen[1]["headers"] == {"If-None-Match": '"e"', "If-Modified-Since": lm}


# ---------------------------------------------------------------- extra SLOOS / CHGDEL ids (board_release parser)
# Attributes as published in FRB_SLOOS_xml.zip / FRB_CHGDEL_xml.zip on 2026-12-19. These are the `expect` entries the
# integration step adds to board_release.RELEASES so that the new ids are unit/frequency-validated like SLOOS_CI.
BOARD_RELEASE_EXPECT_ADDITIONS = {
    "SLOOS": {
        sid: ("Percentage", "1", B.FREQ_QUARTERLY)
        for sid in [
            "SUBLPDCISS_N.Q",
            "SUBLPDCLCS_N.Q",
            "SUBLPDCLAS_N.Q",
            "SUBLPDHMSE_N.Q",
            "SUBLPDRCSN_N.Q",
            "SUBLPDRCSC_N.Q",
            "SUBLPDCILD_N.Q",
        ]
    },
    "CHGDEL": {
        sid: ("Percentage", "1", B.FREQ_QUARTERLY)
        for sid in [
            "STFBQDCC%STFBAILCC_XEOP_MA.Q",
            "STFBQDSS%STFBAILSS_XEOP_XDO_MA.Q",
            "STFBQDSX%STFBAILSX_XEOP_XDO_MA.Q",
            "STFBQDB%STFBAILB_XEOP_MA.Q",
            "STFBQCCC%STFBAILCC_MA.Q",
            "STFBQCSS%STFBAILSS_XDO_MA.Q",
            "STFBQCSX%STFBAILSX_XDO_MA.Q",
            "STFBQCB%STFBAILB_MA.Q",
        ]
    },
}


def test_extra_sloos_and_chgdel_ids_parse_with_existing_board_parser():
    xml = sdmx(
        series(
            "SUBLPDCLCS_N.Q",
            "Percentage",
            "1",
            "162",
            [("A", "4.0", "2026-12-31"), ("ND", "-9999", "2027-03-31")],
        )
        + series("STFBQCCC%STFBAILCC_MA.Q", "Percentage", "1", "162", [("A", "3.64", "2026-09-30")])
    )
    expect = BOARD_RELEASE_EXPECT_ADDITIONS["SLOOS"] | BOARD_RELEASE_EXPECT_ADDITIONS["CHGDEL"]
    obs = B.parse_release_xml(
        xml, {"SUBLPDCLCS_N.Q": "SLOOS_CONSUMER_CC", "STFBQCCC%STFBAILCC_MA.Q": "CHGOFF_CC"}, expect
    )
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("SLOOS_CONSUMER_CC", date(2026, 10, 1), 4.0),
        ("CHGOFF_CC", date(2026, 7, 1), 3.64),
    ]
    bad = sdmx(series("SUBLPDCLCS_N.Q", "Number", "1", "162", [("A", "4", "2026-12-31")]))
    with pytest.raises(SourceError, match="changed"):
        B.parse_release_xml(bad, {"SUBLPDCLCS_N.Q": "SLOOS_CONSUMER_CC"}, expect)


# ---------------------------------------------------------------- GZ / EBP
GZ_CSV = "date,gz_spread,ebp,est_prob\n2026-10-01,1.01,-0.26,0.12\n2026-11-01,1.08,-0.07,0.17\n"


def test_gz_csv_parses_spread_and_ebp_but_not_recession_probability():
    obs = GZ.parse_csv(GZ_CSV, ["GZ_SPREAD", "EBP"])
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("GZ_SPREAD", date(2026, 10, 1), 1.01),
        ("EBP", date(2026, 10, 1), -0.26),
        ("GZ_SPREAD", date(2026, 11, 1), 1.08),
        ("EBP", date(2026, 11, 1), -0.07),
    ]
    assert "est_prob" not in {c for c, _ in GZ.COLUMNS.values()}


@pytest.mark.parametrize(
    "text,match",
    [
        ("date,gz,ebp,est_prob\n2026-11-01,1,0,0\n", "header changed"),
        ("date,gz_spread,ebp,est_prob\n2026-11-15,1,0,0\n", "first-of-month"),
        ("date,gz_spread,ebp,est_prob\n2026-11-01,108,0,0\n", "unit change"),
        ("date,gz_spread,ebp,est_prob\n2026-11-01,1,0,0\n2026-10-01,1,0,0\n", "strictly increasing"),
    ],
)
def test_gz_csv_refuses_format_changes(text, match):
    with pytest.raises(SourceError, match=match):
        GZ.parse_csv(text, ["GZ_SPREAD", "EBP"])


def test_gz_fetch_end_to_end(store, monkeypatch):
    register(monkeypatch, ind("GZ_SPREAD", GZ.SOURCE_VALUE, "ebp_csv:gz_spread"))
    ok = httpx.Response(200, text=GZ_CSV, headers={"last-modified": "Fri, 11 Dec 2026 15:06:00 GMT"})
    monkeypatch.setattr(GZ, "request", fake_request([ok], []))
    res = GZ.fetch(store)
    assert {o.series_key for o in res.observations} == {"GZ_SPREAD"} and len(res.observations) == 2


# ---------------------------------------------------------------- Kim–Wright
KW_CSV = (
    '"Data on the nominal term structure model from Kim and Wright 2005-33 FEDS paper."\n'
    '"All rates are in percentage points."\n'
    '"Note: This is not an official Federal Reserve statistical release."\n'
    "Mnemonics,,\n"
    "THREEFYTPxx00.B,,Term premium on an xx year zero coupon bond\n"
    "\n"
    "Date,THREEFY1000.B,THREEFYTP1000.B\n"
    "2026-12-10,4.96,0.8686\n"
    "2026-12-11,4.92,0.8474\n"
    "2026-12-14,NA,NA\n"
)


def test_kw_csv_parses_10y_term_premium_and_skips_na():
    obs = TP.parse_kw_csv(KW_CSV, ["TERM_PREMIUM_10Y_KW"])
    assert [(o.period, o.value) for o in obs] == [(date(2026, 12, 10), 0.8686), (date(2026, 12, 11), 0.8474)]


def test_kw_csv_requires_unit_statement_and_column():
    with pytest.raises(SourceError, match="unit statement"):
        TP.parse_kw_csv(
            KW_CSV.replace("All rates are in percentage points.", "Rates in bp."), ["TERM_PREMIUM_10Y_KW"]
        )
    with pytest.raises(SourceError, match="no longer contains"):
        TP.parse_kw_csv(KW_CSV.replace("THREEFYTP1000.B", "OTHER"), ["TERM_PREMIUM_10Y_KW"])


# ---------------------------------------------------------------- ACM (xls; workbook object faked, xlrd cannot write)
class _Cell:
    def __init__(self, v):
        import xlrd

        self.value = v
        self.ctype = xlrd.XL_CELL_TEXT if isinstance(v, str) else xlrd.XL_CELL_NUMBER


class _Sheet:
    def __init__(self, rows):
        self.rows, self.nrows, self.ncols = rows, len(rows), len(rows[0])

    def cell_value(self, r, c):
        return self.rows[r][c]

    def cell(self, r, c):
        return _Cell(self.rows[r][c])


class _Book:
    datemode = 0

    def __init__(self, sheets):
        self.sheets = sheets

    def sheet_names(self):
        return list(self.sheets)

    def sheet_by_name(self, n):
        return self.sheets[n]


def _acm_book(rows):
    return _Book({"ACM Monthly": _Sheet([["DATE"]]), "ACM Daily": _Sheet(rows)})


def test_acm_parses_daily_10y_term_premium(monkeypatch):
    import xlrd

    rows = [
        ["DATE", "ACMY10", "ACMTP10"],
        ["16-Dec-2026", 4.92, 0.4513],
        ["17-Dec-2026", 5.01, 0.4800],
        ["", "", ""],
    ]
    monkeypatch.setattr(xlrd, "open_workbook", lambda **kw: _acm_book(rows))
    obs = TP.parse_acm_xls(b"xls", ["TERM_PREMIUM_10Y_ACM"])
    assert [(o.period, o.value) for o in obs] == [(date(2026, 12, 16), 0.4513), (date(2026, 12, 17), 0.48)]


def test_acm_refuses_layout_and_unit_changes(monkeypatch):
    import xlrd

    monkeypatch.setattr(
        xlrd, "open_workbook", lambda **kw: _acm_book([["Date", "ACMTP10"], ["17-Dec-2026", 0.4]])
    )
    with pytest.raises(SourceError, match="header changed"):
        TP.parse_acm_xls(b"x", ["TERM_PREMIUM_10Y_ACM"])
    monkeypatch.setattr(
        xlrd, "open_workbook", lambda **kw: _acm_book([["DATE", "ACMTP10"], ["17-Dec-2026", 45.0]])
    )
    with pytest.raises(SourceError, match="unit change"):
        TP.parse_acm_xls(b"x", ["TERM_PREMIUM_10Y_ACM"])
    monkeypatch.setattr(xlrd, "open_workbook", lambda **kw: _Book({"Other": _Sheet([["DATE"]])}))
    with pytest.raises(SourceError, match="no sheet"):
        TP.parse_acm_xls(b"x", ["TERM_PREMIUM_10Y_ACM"])


# ---------------------------------------------------------------- OFR FSI
OFR_HDR = (
    "Date,OFR FSI,Credit,Equity valuation,Safe assets,Funding,Volatility,United States,"
    "Other advanced economies,Emerging markets\n"
)
OFR_CSV = OFR_HDR + (
    "2026-12-15,-1.317,-0.694,-0.274,-0.309,-0.136,0.096,-0.573,-0.323,-0.421\n"
    "2026-12-16,-1.294,-0.677,-0.273,-0.309,6.7e-05,0.096,-0.621,-0.25,-0.423\n"
)


def test_ofr_csv_parses_headline_and_contributions():
    obs = OFR.parse_csv(OFR_CSV, ["OFR_FSI", "OFR_FSI_FUNDING"])
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("OFR_FSI", date(2026, 12, 15), -1.317),
        ("OFR_FSI_FUNDING", date(2026, 12, 15), -0.136),
        ("OFR_FSI", date(2026, 12, 16), -1.294),
        ("OFR_FSI_FUNDING", date(2026, 12, 16), 6.7e-05),
    ]


def test_ofr_csv_refuses_header_change_and_implausible_values():
    with pytest.raises(SourceError, match="header changed"):
        OFR.parse_csv(OFR_CSV.replace("Funding", "Liquidity"), ["OFR_FSI"])
    with pytest.raises(SourceError, match="outside"):
        OFR.parse_csv(OFR_HDR + "2026-12-15,-131.7,0,0,0,0,0,0,0,0\n", ["OFR_FSI"])


# ---------------------------------------------------------------- financial-conditions report
def _write(store, key, points):
    run, started = store.start_run("test")
    store.write_observations([Obs(key, d, v) for d, v in points], run, started)


def _monthly(start, values):
    return [
        (d.date(), v)
        for d, v in zip(pd.date_range(start, periods=len(values), freq="MS"), values, strict=True)
    ]


def _daily(start, values):
    return [
        (d.date(), v)
        for d, v in zip(pd.date_range(start, periods=len(values), freq="D"), values, strict=True)
    ]


@pytest.fixture
def fc_store(store, monkeypatch):
    register(
        monkeypatch,
        ind("BANK_CREDIT_GROWTH", H8.SOURCE_VALUE, "H8:B1001NCBCMG"),
        ind("CI_LOANS", H8.SOURCE_VALUE, "H8:B1023NCBAM", profile=R.Profile.LEVEL_M),
        ind("OFR_FSI", OFR.SOURCE_VALUE, "fsi:OFR FSI", freq=R.Frequency.DAILY),
    )
    _write(store, "BANK_CREDIT_GROWTH", _monthly("2025-01-01", [6.0] * 12 + [12.0] * 12))
    _write(store, "CI_LOANS", _monthly("2025-01-01", [100.0] * 12 + [110.0] * 12))
    _write(store, "PCE_PRICE", _monthly("2025-01-01", [100.0] * 12 + [102.0] * 11))  # one month shorter
    _write(store, "OFR_FSI", _daily("2025-01-01", [float(i % 10) for i in range(720)]))
    _write(store, "SOFR", _daily("2026-11-01", [4.40] * 30))
    _write(store, "EFFR", _daily("2026-11-01", [4.33] * 30))
    today = date.today()  # the policy rate is a step function measured from the report date
    _write(store, "FFR_UPPER", [(today - timedelta(d), v) for d, v in [(500, 4.75), (200, 4.50), (30, 4.25)]])
    return store


def _line(a, label):
    return next(x for rows in a["dimensions"].values() for x in rows if x["label"] == label)


def test_assess_reports_four_dimensions_without_any_score(fc_store):
    a = FC.assess(fc_store)
    assert a["methodology"] == "financial-conditions-v1"
    assert list(a["dimensions"]) == ["costs", "availability", "quality", "stress"]
    fields = set(a) | {k for rows in a["dimensions"].values() for x in rows for k in x}
    assert not any("score" in f or "rank" in f or "signal" in f for f in fields)
    reasons = {u["label"]: u["reason"] for u in a["unavailable"]}
    assert reasons["10-year term premium, ACM"] in (
        "TERM_PREMIUM_10Y_ACM not registered",
        "TERM_PREMIUM_10Y_ACM has no stored observations",
    )
    assert reasons["2-year Treasury par yield"] == "UST2Y has no stored observations"
    assert any("Corporate credit spreads are MISSING" in t for t in a["limitations"])


def test_growth_uses_break_adjusted_rates_and_real_deflator(fc_store):
    a = FC.assess(fc_store)
    x = _line(a, "Bank credit growth: total bank credit")
    assert x["value"] == pytest.approx(12.0) and x["period"] == "2026-12"
    assert x["change_12m"] == pytest.approx(6.0)  # 12-month mean 12.0 vs 6.0 a year earlier
    assert x["real_value"] == pytest.approx(10.0) and x["real_deflator_period"] == "2026-11"
    assert "break-adjusted" in x["method"]
    ci = _line(a, "Bank credit growth: C&I loans")  # growth key absent -> fallback to levels, flagged
    assert ci["value"] == pytest.approx(10.0) and "NOT break-adjusted" in ci["method"]


def test_changes_percentiles_spreads_and_policy_step(fc_store):
    a = FC.assess(fc_store)
    fsi = _line(a, "OFR Financial Stress Index")
    assert fsi["value"] == 9.0 and fsi["percentile"] == pytest.approx(100.0) and fsi["history_n"] == 720
    spread = _line(a, "SOFR minus EFFR")
    assert spread["value"] == pytest.approx(0.07) and spread["change_12m"] is None  # no history a year ago
    ffr = _line(a, "Federal funds target range, upper limit")
    assert ffr["value"] == 4.25
    assert ffr["change_3m"] == pytest.approx(-0.25) and ffr["change_12m"] == pytest.approx(-0.50)
    # time-weighted: 4.25% has been in force on ~31 of ~501 calendar days (not 1 of 3 decisions)
    assert ffr["percentile_basis"] == "days in force" and ffr["percentile"] == pytest.approx(
        31 / 501 * 100, abs=0.5
    )


def test_render_lists_unavailable_lines_and_limitations(fc_store):
    text = FC.render(fc_store, "2026-12-19 00:00:00")
    for title in FC.DIMENSIONS.values():
        assert f"## {title}" in text
    assert "Unavailable:" in text and "## Limitations" in text
    assert "| OFR Financial Stress Index |" in text and "| SOFR minus EFFR | 0.07 pp |" in text
