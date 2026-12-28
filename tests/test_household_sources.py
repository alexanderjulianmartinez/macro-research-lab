"""Household-finance source adapters (Board DSR, archived DSR/FOR table, Z.1, DFA, G.19 revolving) against small
inline payloads shaped like the real files. All values are SYNTHETIC; no network access."""

import io
import zipfile
from datetime import date
from types import SimpleNamespace

import httpx
import pytest

from macro_lab.http import SourceError
from macro_lab.sources import board_dfa, board_files, board_housedebt, board_release, board_z1
from macro_lab.store import Obs


def _sdmx(series: list[tuple[str, str, str, str, list[tuple[str, str, str]]]]) -> bytes:
    """Minimal SDMX compact file: (name, unit, mult, freq, [(TIME_PERIOD, OBS_VALUE, OBS_STATUS)])."""
    body = "".join(
        f'<kf:Series FREQ="{f}" SERIES_NAME="{n}" UNIT="{u}" UNIT_MULT="{m}">'
        + "".join(f'<frb:Obs OBS_STATUS="{s}" OBS_VALUE="{v}" TIME_PERIOD="{t}" />' for t, v, s in obs)
        + "</kf:Series>"
        for n, u, m, f, obs in series
    )
    return (
        '<?xml version="1.0"?><message:MessageGroup '
        'xmlns:message="http://www.SDMX.org/resources/SDMXML/schemas/v1_0/message" '
        'xmlns:frb="http://www.federalreserve.gov/structure/compact/common">'
        '<frb:DataSet id="X" xmlns:kf="http://www.federalreserve.gov/structure/compact/X_X">'
        f"{body}</frb:DataSet></message:MessageGroup>"
    ).encode()


def _zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


# ---------------------------------------------------------------- current DSR (release XML)
DSR_XML = _sdmx(
    [
        ("DSR_RATIO", "Percent", "1", "162", [("2005-03-31", "14.5", "A"), ("2005-06-30", "14.6", "A")]),
        (
            "MORTGAGE_DSR_RATIO",
            "Percent",
            "1",
            "162",
            [("2005-03-31", "7.5", "A"), ("2005-06-30", "-9999", "ND")],
        ),
    ]
)


def test_dsr_xml_parses_with_unit_and_frequency_checks():
    with board_release.open_data_member(_zip({"DSR_data.xml": DSR_XML})) as f:
        obs = board_release.parse_release_xml(
            f, {"DSR_RATIO": "HH_DSR", "MORTGAGE_DSR_RATIO": "HH_DSR_MORTGAGE"}, board_housedebt.DSR_EXPECT
        )
    assert Obs("HH_DSR", date(2005, 1, 1), 14.5) in obs and Obs("HH_DSR", date(2005, 4, 1), 14.6) in obs
    assert [o.period for o in obs if o.series_key == "HH_DSR_MORTGAGE"] == [date(2005, 1, 1)]  # ND skipped


def test_dsr_xml_rejects_unit_change():
    bad = DSR_XML.replace(b'UNIT="Percent"', b'UNIT="Percentage"', 1)
    with pytest.raises(SourceError, match="UNIT/UNIT_MULT/FREQ changed"):
        board_release.parse_release_xml(io.BytesIO(bad), {"DSR_RATIO": "HH_DSR"}, board_housedebt.DSR_EXPECT)


# ---------------------------------------------------------------- archived DSR/FOR HTML table
def _legacy_html(rows: list[tuple[str, str, str, str, str]], h4: str = "Total") -> str:
    head = (
        "<p>Household debt service payments and financial obligations as a percentage of disposable personal "
        "income; seasonally adjusted</p><table>"
        '<TR><TH id="h1"><FONT SIZE=2>Quarter</FONT></TH><TH id="h2"><FONT SIZE=2>FOR</FONT></TH>'
        '<TH id="h3"><FONT SIZE=2>DSR</FONT><hr></TH></TR>'
        f'<TR><TH id="h4"><FONT SIZE=2>{h4}</FONT></TH><TH id="h5"><FONT SIZE=2>Mortgage</FONT></TH>'
        '<TH id="h6"><FONT SIZE=2>Consumer</FONT></TH>'
    )
    body = "".join(
        f'<tr align="center"><TD headers="h1"><FONT SIZE=2>{q}</FONT></TD><TD headers="h2">{f}</TD>'
        f'<TD headers="h3 h4">{t}</TD><TD headers="h3 h5">{m}</TD><TD headers="h3 h6">{c}</TD></tr>'
        for q, f, t, m, c in rows
    )
    return head + body + "</table>"


def test_legacy_table_parses_columns_and_skips_nd():
    html = _legacy_html(
        [("1980:1", "15.00", "10.00", "4.00", "6.00"), ("2023:4", "ND", "9.50", "4.10", "5.40")]
    )
    obs = board_housedebt.parse_legacy_html(html, {"FOR": "HH_FOR_LEGACY", "DSR": "HH_DSR_LEGACY"})
    assert Obs("HH_FOR_LEGACY", date(1980, 1, 1), 15.0) in obs
    assert [o.period for o in obs if o.series_key == "HH_FOR_LEGACY"] == [date(1980, 1, 1)]
    assert [(o.period, o.value) for o in obs if o.series_key == "HH_DSR_LEGACY"] == [
        (date(1980, 1, 1), 10.0),
        (date(2023, 10, 1), 9.5),
    ]


def test_legacy_table_rejects_relabelled_headers_and_bad_cells():
    with pytest.raises(SourceError, match="header h4"):
        board_housedebt.parse_legacy_html(
            _legacy_html([("1980:1", "1", "2", "3", "4")], h4="Sum"), {"DSR": "K"}
        )
    with pytest.raises(SourceError, match="non-numeric"):
        board_housedebt.parse_legacy_html(_legacy_html([("1980:1", "1", "x", "3", "4")]), {"DSR": "K"})
    with pytest.raises(SourceError, match="unrecognised quarter"):
        board_housedebt.parse_legacy_html(_legacy_html([("1980Q1", "1", "2", "3", "4")]), {"DSR": "K"})
    with pytest.raises(SourceError, match="unit statement"):
        board_housedebt.parse_legacy_html("<table></table>", {"DSR": "K"})


# ---------------------------------------------------------------- G.19 revolving (existing Board adapter)
def test_g19_revolving_level_and_flow_validate_with_proposed_expectations():
    xml = _sdmx(
        [
            ("DTCTL.M", "Currency", "1000000", "129", [("2026-09-30", "5100000.0", "A")]),
            ("DTCTLR.M", "Currency", "1000000", "129", [("2026-09-30", "1360000.5", "A")]),
            ("DTCTLR_XDF_BA.M", "Currency", "1000000", "129", [("2026-09-30", "-2935.7", "A")]),
        ]
    )
    expect = board_release.RELEASES["G19"].expect | board_housedebt.G19_REVOLVING_EXPECT
    obs = board_release.parse_release_xml(
        io.BytesIO(xml), {"DTCTLR.M": "REV", "DTCTLR_XDF_BA.M": "REV_FLOW"}, expect
    )
    assert obs == [Obs("REV", date(2026, 9, 1), 1360000.5), Obs("REV_FLOW", date(2026, 9, 1), -2935.7)]
    with pytest.raises(SourceError, match="changed"):
        board_release.parse_release_xml(
            io.BytesIO(xml.replace(b'"129"', b'"162"')),
            {"DTCTLR.M": "REV"},
            board_housedebt.G19_REVOLVING_EXPECT,
        )


# ---------------------------------------------------------------- Z.1
Z1_XML = _sdmx(
    [
        (
            "FL152090005.Q",
            "Currency",
            "1000000",
            "162",
            [("1946-12-31", "900000", "A"), ("1952-03-31", "1000000", "A"), ("2026-09-30", "196000000", "A")],
        ),
        ("FL152090006.Q", "Percent", "1", "162", [("2026-09-30", "810.5", "A")]),
        ("FL999999999.Q", "Currency", "1000000", "162", [("2026-09-30", "1", "A")]),
    ]
)


def test_z1_parses_known_series_with_year_end_history():
    with board_release.open_data_member(_zip({"Z1_data.xml": Z1_XML, "Z1_struct.xml": b"<x/>"})) as f:
        obs = board_release.parse_release_xml(
            f, {"FL152090005.Q": "HH_NET_WORTH", "FL152090006.Q": "HH_NET_WORTH_DPI"}, board_z1.EXPECT
        )
    nw = [(o.period, o.value) for o in obs if o.series_key == "HH_NET_WORTH"]
    assert nw[0] == (date(1946, 10, 1), 900000.0)  # pre-1952 year-end value stored on Q4
    assert nw[-1] == (date(2026, 7, 1), 196000000.0)
    assert Obs("HH_NET_WORTH_DPI", date(2026, 7, 1), 810.5) in obs


def test_z1_rejects_ratio_unit_change():
    bad = Z1_XML.replace(b'UNIT="Percent"', b'UNIT="Currency"')
    with pytest.raises(SourceError, match="changed"):
        board_release.parse_release_xml(io.BytesIO(bad), {"FL152090006.Q": "K"}, board_z1.EXPECT)


# ---------------------------------------------------------------- DFA
DFA_HDR = "Date,Category,Net worth,Assets,Liabilities,Consumer credit\n"


def _dfa_csv(rows: list[tuple[str, str, str, str]]) -> str:
    return DFA_HDR + "".join(f"{d},{c},{nw},1,{li},1\n" for d, c, nw, li in rows)


def _dfa_rows(date_label: str = "1989:Q3") -> list[tuple[str, str, str, str]]:
    return [
        (date_label, g, str(10 * k + 1), str(k + 1)) for k, g in enumerate(sorted(board_dfa.WEALTH_GROUPS))
    ]


def test_dfa_zip_parses_wanted_group_columns():
    text = _dfa_csv(_dfa_rows("1989:Q3") + _dfa_rows("2026:Q3"))
    content = _zip({"dfa-networth-levels.csv": text.encode(), "dfa-data-definitions.txt": b"x"})
    want = {"networth-levels": {("Bottom50", "Net worth"): "NW_B50", ("Bottom50", "Liabilities"): "LI_B50"}}
    obs = board_dfa.parse_zip(content, want)
    b50 = sorted(board_dfa.WEALTH_GROUPS).index("Bottom50")
    assert Obs("NW_B50", date(1989, 7, 1), 10.0 * b50 + 1) in obs
    assert [o.period for o in obs if o.series_key == "LI_B50"] == [date(1989, 7, 1), date(2026, 7, 1)]


def test_dfa_rejects_regrouped_categories_blank_values_and_missing_files():
    rows = _dfa_rows()
    regrouped = [r if r[1] != "Next9" else (r[0], "Next10", r[2], r[3]) for r in rows]
    want = {("Bottom50", "Net worth"): "K"}
    with pytest.raises(SourceError, match="categories changed"):
        board_dfa.parse_table(_dfa_csv(regrouped), "networth-levels", want)
    blank = [r if r[1] != "Bottom50" else (r[0], r[1], "", r[3]) for r in rows]
    with pytest.raises(SourceError, match="blank value"):
        board_dfa.parse_table(_dfa_csv(blank), "networth-levels", want)
    with pytest.raises(SourceError, match="no longer contains"):
        board_dfa.parse_zip(_zip({"other.csv": b""}), {"networth-levels": want})
    with pytest.raises(SourceError, match="Date"):
        board_dfa.parse_quarter("1989-Q3")


# ---------------------------------------------------------------- fetch wiring (mocked HTTP, synthetic registry)
def _ind(key: str, source: str, sid: str):
    return SimpleNamespace(key=key, source=SimpleNamespace(value=source), source_series_id=sid)


def _mock_client(handler):
    def factory(timeout: float = 60.0):
        return httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout)

    return factory


def test_household_sources_are_registered_with_prefixed_ids():
    from macro_lab.registry import Source, for_source

    for src, prefixes in (
        (Source.FED_Z1, ("Z1:",)),
        (Source.FED_DSR, ("DSR:", "HOUSEDEBT:")),
        (Source.FED_DFA, ("DFA:",)),
    ):
        inds = for_source(src)
        assert inds and all(i.source_series_id.startswith(prefixes) for i in inds)


def test_z1_fetch_stores_extract_then_uses_conditional_get(store, monkeypatch):
    seen_headers = []
    payload = _zip({"Z1_data.xml": Z1_XML})

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(request.headers))
        if request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(
            200, content=payload, headers={"etag": '"v1"', "last-modified": "Thu, 10 Dec 2026 17:00:08 GMT"}
        )

    monkeypatch.setattr(board_z1, "INDICATORS", [_ind("HH_NET_WORTH", "fed_z1", "Z1:FL152090005.Q")])
    monkeypatch.setattr(board_z1, "client", _mock_client(handler))
    res = board_z1.fetch(store)
    assert len(res.observations) == 3 and res.source_published_at.year == 2026 and res.raw_paths
    store.write_observations(res.observations, "r1", res.source_published_at)
    again = board_z1.fetch(store)
    assert again.not_modified and seen_headers[-1].get("if-none-match") == '"v1"'


def test_z1_fetch_refuses_series_without_recorded_units(store, monkeypatch):
    monkeypatch.setattr(board_z1, "INDICATORS", [_ind("X", "fed_z1", "Z1:FL999999999.Q")])
    with pytest.raises(SourceError, match="EXPECT"):
        board_z1.fetch(store)


def test_housedebt_fetch_keeps_other_file_when_one_fails(store, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("FRB_dsr_xml.zip"):
            return httpx.Response(200, content=_zip({"DSR_data.xml": DSR_XML}))
        return httpx.Response(200, text="<html>moved</html>")

    monkeypatch.setattr(
        board_housedebt,
        "INDICATORS",
        [_ind("HH_DSR", "fed_dsr", "DSR:DSR_RATIO"), _ind("HH_DSR_LEGACY", "fed_dsr", "HOUSEDEBT:DSR")],
    )
    monkeypatch.setattr(board_housedebt, "client", _mock_client(handler))
    res = board_housedebt.fetch(store)
    assert {o.series_key for o in res.observations} == {"HH_DSR"}
    assert res.errors and "HOUSEDEBT" in res.errors[0]


def test_series_id_prefixes_are_enforced():
    with pytest.raises(SourceError, match="must start with"):
        board_files.split_series_id("G19:DTCTLR.M", ("Z1",), "K")
    monkeypatch_target = [_ind("BAD", "fed_dfa", "DFA:networth-levels:Bottom40:Net worth")]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(board_dfa, "INDICATORS", monkeypatch_target)
        with pytest.raises(SourceError, match="bad DFA series id"):
            board_dfa.wanted()
