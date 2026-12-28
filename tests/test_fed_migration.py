"""Fed DDP migration adapters: Board release XML, NY Fed EFFR / ON RRP, Treasury DTS TGA.

Offline only. Fixtures are small SYNTHETIC excerpts shaped like the real payloads (2026-12-18) and live in a
temporary store (see conftest.py)."""

import io
import zipfile
from datetime import date, datetime

import httpx
import pytest

from macro_lab.http import SourceError
from macro_lab.registry import Source, for_source
from macro_lab.sources import board_release as B
from macro_lab.sources import fiscaldata as F
from macro_lab.sources import nyfed_markets as N

NS = (
    'xmlns:message="http://www.SDMX.org/resources/SDMXML/schemas/v1_0/message" '
    'xmlns:common="http://www.SDMX.org/resources/SDMXML/schemas/v1_0/common" '
    'xmlns:frb="http://www.federalreserve.gov/structure/compact/common"'
)


def sdmx(series: str) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<message:MessageGroup {NS}>
  <message:Header><message:ID>X</message:ID></message:Header>
  <frb:DataSet id="A" xmlns:kf="http://www.federalreserve.gov/structure/compact/X">{series}</frb:DataSet>
</message:MessageGroup>""".encode()


def series(sid: str, unit: str, mult: str, freq: str, obs: list[tuple[str, str, str]]) -> str:
    body = "".join(f'<frb:Obs OBS_STATUS="{s}" OBS_VALUE="{v}" TIME_PERIOD="{p}" />' for s, v, p in obs)
    return (
        f'<kf:Series FREQ="{freq}" SERIES_NAME="{sid}" UNIT="{unit}" UNIT_MULT="{mult}">'
        "<frb:Annotations><common:Annotation><common:AnnotationType>Short Description</common:AnnotationType>"
        "<common:AnnotationText>x</common:AnnotationText></common:Annotation></frb:Annotations>"
        f"{body}</kf:Series>"
    )


H15 = sdmx(
    series("OTHER.D", "Percent:_Per_Year", "1", "8", [("A", "9.99", "2026-12-14")])
    + series(
        "RIFSPFF_N.D",
        "Percent:_Per_Year",
        "1",
        "8",
        [("A", "4.14", "2026-12-12"), ("ND", "-9999", "2026-12-13"), ("A", "-0.01", "2026-12-14")],
    )
)
EXPECT_FF = {"RIFSPFF_N.D": ("Percent:_Per_Year", "1", "8")}


# ---------------------------------------------------------------- Board release XML
def test_board_xml_parses_wanted_series_and_skips_non_a_status():
    obs = B.parse_release_xml(H15, {"RIFSPFF_N.D": "EFFR"}, EXPECT_FF)
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("EFFR", date(2026, 12, 12), 4.14),
        ("EFFR", date(2026, 12, 14), -0.01),
    ]


def test_board_xml_validates_unit_multiplier_and_frequency():
    with pytest.raises(SourceError, match="UNIT/UNIT_MULT/FREQ changed"):
        B.parse_release_xml(H15, {"RIFSPFF_N.D": "EFFR"}, {"RIFSPFF_N.D": ("Percent", "1", "8")})
    with pytest.raises(SourceError, match="UNIT/UNIT_MULT/FREQ changed"):
        B.parse_release_xml(H15, {"RIFSPFF_N.D": "EFFR"}, {"RIFSPFF_N.D": ("Percent:_Per_Year", "1", "19")})
    with pytest.raises(SourceError, match="no longer contains"):
        B.parse_release_xml(H15, {"GONE.D": "X"}, {})
    with pytest.raises(SourceError, match="could not be parsed"):
        B.parse_release_xml(b"<html>maintenance</html", {"RIFSPFF_N.D": "EFFR"}, EXPECT_FF)


def test_board_xml_period_conventions_match_ddp():
    xml = sdmx(
        series("DTCTL.M", "Currency", "1000000", "129", [("A", "5224398.15", "2026-10-31")])
        + series("SUBLPDCILS_N.Q", "Percentage", "1", "162", [("A", "1.7", "2026-12-31")])
        + series("RESPPA_N.WW", "Currency", "1000000", "19", [("A", "6749679", "2026-12-16")])
    )
    obs = B.parse_release_xml(
        xml, {"DTCTL.M": "CONSUMER_CREDIT", "SUBLPDCILS_N.Q": "SLOOS_CI", "RESPPA_N.WW": "FED_ASSETS"}, {}
    )
    assert {o.series_key: o.period for o in obs} == {
        "CONSUMER_CREDIT": date(2026, 10, 1),
        "SLOOS_CI": date(2026, 10, 1),
        "FED_ASSETS": date(2026, 12, 16),
    }
    with pytest.raises(SourceError, match="not a quarter-end"):
        B.parse_time_period("2026-11-30", B.FREQ_QUARTERLY)
    with pytest.raises(SourceError, match="Unsupported"):
        B.parse_time_period("2026-11-30", "999")


def test_board_xml_duplicate_series_must_agree():
    one = series("IP.B50001.S", "Index:_2022_100", "1", "129", [("A", "102.2902", "2026-11-30")])
    other = series("IP.B50001.S", "Index:_2022_100", "1", "129", [("A", "102.3", "2026-11-30")])
    assert len(B.parse_release_xml(sdmx(one + one), {"IP.B50001.S": "INDPRO"}, {})) == 1
    with pytest.raises(SourceError, match="disagree"):
        B.parse_release_xml(sdmx(one + other), {"IP.B50001.S": "INDPRO"}, {})


def test_board_xml_status_a_with_sentinel_is_refused():
    xml = sdmx(series("RIFSPFF_N.D", "Percent:_Per_Year", "1", "8", [("A", "-9999", "2026-12-14")]))
    with pytest.raises(SourceError, match="missing value"):
        B.parse_release_xml(xml, {"RIFSPFF_N.D": "EFFR"}, EXPECT_FF)


def zipped(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_board_zip_member_selection():
    z = zipped({"frb_common.xsd": b"<x/>", "sloos_data.xml": H15})
    with B.open_data_member(z) as f:
        assert len(B.parse_release_xml(f, {"RIFSPFF_N.D": "EFFR"}, EXPECT_FF)) == 2
    with pytest.raises(SourceError, match="not a zip"):
        B.open_data_member(b"<html>error page</html>")
    with pytest.raises(SourceError, match="Expected one"):
        B.open_data_member(zipped({"a_data.xml": H15, "b_data.xml": H15}))


def test_every_ddp_indicator_has_a_board_release_file():
    groups = B.indicators_by_release(for_source(Source.FED_BOARD))
    keys = {k for wanted in groups.values() for k in wanted.values()}
    assert keys == {
        "EFFR",
        "FED_ASSETS",
        "RESERVES",
        "TGA",
        "ON_RRP",
        "INDPRO",
        "CONSUMER_CREDIT",
        "SLOOS_CI",
        "DELINQ_CONSUMER",
        # v0.4: same release files, more series
        "CONSUMER_CREDIT_REVOLVING",
        "CONSUMER_CREDIT_REVOLVING_FLOW",
        "SLOOS_CI_SMALL",
        "SLOOS_CONSUMER_CC",
        "SLOOS_AUTO",
        "SLOOS_MORTGAGE",
        "SLOOS_CRE",
        "SLOOS_CRE_CONSTR",
        "SLOOS_CI_DEMAND",
        "DELINQ_CC",
        "DELINQ_RRE",
        "DELINQ_CRE",
        "DELINQ_CI",
        "CHGOFF_CC",
        "CHGOFF_RRE",
        "CHGOFF_CRE",
        "CHGOFF_CI",
    }
    for rel, wanted in groups.items():
        assert set(wanted) <= set(B.RELEASES[rel].expect), rel


def _fake_request(responses: list[httpx.Response], seen: list[dict]):
    def fake(c, method, url, attempts=3, **kw):
        seen.append({"url": url, "headers": kw.get("headers", {})})
        return responses.pop(0)

    return fake


def test_board_fetch_conditional_get_and_publication_time(store, monkeypatch):
    body = zipped({"H15_data.xml": H15})
    lm = "Thu, 17 Dec 2026 21:15:04 GMT"
    ok = httpx.Response(200, content=body, headers={"last-modified": lm, "etag": '"abc"'})
    seen: list[dict] = []
    monkeypatch.setattr(B, "request", _fake_request([ok], seen))
    res = B.fetch(store, releases=["H15"])
    assert [o.value for o in res.observations] == [4.14, -0.01]
    assert str(res.source_published_at) == "2026-12-17 21:15:04"
    assert res.raw_paths and not res.not_modified and seen[0]["headers"] == {}

    store.write_observations(res.observations, "run-1", datetime(2026, 12, 18))  # history now exists
    monkeypatch.setattr(B, "request", _fake_request([httpx.Response(304)], seen))
    res2 = B.fetch(store, releases=["H15"])
    assert res2.not_modified and not res2.observations
    assert seen[1]["headers"] == {"If-None-Match": '"abc"', "If-Modified-Since": lm}


def test_board_fetch_keeps_good_releases_when_one_fails(store, monkeypatch):
    lm = "Thu, 17 Dec 2026 21:15:04 GMT"
    good = httpx.Response(200, content=zipped({"H15_data.xml": H15}), headers={"last-modified": lm})
    bad = httpx.Response(200, content=b"<html>not a zip</html>")
    monkeypatch.setattr(B, "request", _fake_request([good, bad], []))
    monkeypatch.setattr(
        B, "indicators_by_release", lambda inds: {"H15": {"RIFSPFF_N.D": "EFFR"}, "G19": {"DTCTL.M": "CC"}}
    )
    res = B.fetch(store)
    assert len(res.observations) == 2 and res.errors and "G19" in res.errors[0]


# ---------------------------------------------------------------- NY Fed Markets API
def test_nyfed_effr_parser():
    obs = N.parse_effr(
        {
            "refRates": [
                {"effectiveDate": "2026-12-17", "type": "EFFR", "percentRate": 4.14, "revisionIndicator": ""},
                {
                    "effectiveDate": "2003-07-18",
                    "type": "EFFR",
                    "percentRate": 1.02,
                    "revisionIndicator": "r",
                },
            ]
        }
    )
    assert [(o.period, o.value, o.footnote) for o in obs] == [
        (date(2026, 12, 17), 4.14, None),
        (date(2003, 7, 18), 1.02, "revised"),
    ]
    with pytest.raises(SourceError, match="Unexpected rate type"):
        N.parse_effr({"refRates": [{"effectiveDate": "2026-12-17", "type": "OBFR", "percentRate": 4.1}]})


def _op(oid, otype, term, settle, amt, status="Results"):
    return {
        "operationId": oid,
        "operationType": otype,
        "term": term,
        "auctionStatus": status,
        "operationDate": settle,
        "settlementDate": settle,
        "totalAmtAccepted": amt,
    }


def test_nyfed_rrp_parser_sums_overnight_reverse_repo_only():
    payload = {
        "repo": {
            "operations": [
                _op("RP 121626 3", "Reverse Repo", "Overnight", "2026-12-16", 9_871_000_000),
                _op("RP 121626 2", "Repo", "Overnight", "2026-12-16", 1_000_000),  # standing repo facility
                _op("RP 101624 3", "Reverse Repo", "Overnight", "2024-10-16", 272_071_000_000),
                _op("RP 101624 4", "Reverse Repo", "Overnight", "2024-10-16", 1_000_000),  # second op, summed
                _op("RT 093014 1", "Reverse Repo", "Term", "2014-09-30", 5_000_000_000),
                _op("RP 121826 3", "Reverse Repo", "Overnight", "2026-12-18", None, status="Announcement"),
            ]
        }
    }
    obs = N.parse_rrp(payload)
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("ON_RRP_DAILY", date(2024, 10, 16), 272_072.0),
        ("ON_RRP_DAILY", date(2026, 12, 16), 9_871.0),
    ]
    with pytest.raises(SourceError, match="no repo.operations"):
        N.parse_rrp({"error": "bad request"})
    with pytest.raises(SourceError, match="no totalAmtAccepted"):
        N.parse_rrp({"repo": {"operations": [_op("X", "Reverse Repo", "Overnight", "2026-12-16", None)]}})


def test_new_adapters_are_inert_until_registered(store, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no network expected")

    monkeypatch.setattr(N, "request", boom)
    monkeypatch.setattr(F, "request", boom)
    assert not N.fetch(store).observations
    assert not F.fetch(store).observations


# ---------------------------------------------------------------- Treasury DTS
def _row(d, acct, close, open_):
    return {"record_date": d, "account_type": acct, "close_today_bal": close, "open_today_bal": open_}


def test_dts_tga_closing_balance_across_label_eras():
    rows = [
        _row("2021-09-29", "Federal Reserve Account", "173745", "160000"),
        _row("2021-09-29", "Short-Term Cash Investments (Table V)", "0", "0"),
        _row("2021-10-01", "Treasury General Account (TGA)", "132452", "215160"),
        _row("2026-12-16", "Treasury General Account (TGA) Opening Balance", "null", "935705"),
        _row("2026-12-16", "Total TGA Deposits (Table II)", "null", "40402"),
        _row("2026-12-16", "Treasury General Account (TGA) Closing Balance", "null", "924399"),
    ]
    obs = F.parse_operating_cash(rows)
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("TGA_DAILY", date(2021, 9, 29), 173745.0),
        ("TGA_DAILY", date(2021, 10, 1), 132452.0),
        ("TGA_DAILY", date(2026, 12, 16), 924399.0),
    ]


def test_dts_layout_changes_are_refused():
    closing = "Treasury General Account (TGA) Closing Balance"
    with pytest.raises(SourceError, match="now fills close_today_bal"):
        F.parse_operating_cash([_row("2026-12-17", closing, "900000", "900000")])
    with pytest.raises(SourceError, match="missing"):
        F.parse_operating_cash([_row("2026-12-17", closing, "null", "null")])
    with pytest.raises(SourceError, match="conflicting"):
        F.parse_operating_cash(
            [
                _row("2021-10-01", "Treasury General Account (TGA)", "1", "0"),
                _row("2021-10-01", closing, None, "2"),
            ]
        )
