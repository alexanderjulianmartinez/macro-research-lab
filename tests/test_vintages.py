"""BEA archive vintages: parsing and storage, using SYNTHETIC workbooks built here (no network, no real values)."""

import io
import json
from datetime import date

import openpyxl
import pytest

from macro_lab import vintages as V
from macro_lab.sources import bea_archive as A

FOLDER = A.parse_folder("2024\\Q1\\Advance_April-26-2024")
FOLDER2 = A.parse_folder("2024\\Q1\\Second_May-30-2024")


def _sheet(wb, name, title, units, rng, published, header, rows):
    ws = wb.create_sheet(name)
    ws.append([title])
    ws.append([units])
    ws.append([rng])
    ws.append(["Bureau of Economic Analysis"])
    if published is not None:
        ws.append([published])
    ws.append(["File created Apr 24 2024 10:00AM"])
    ws.append([])
    ws.append(["Line", None, None, *header])
    for r in rows:
        ws.append(r)


def synthetic_section1(published="Data published April 25, 2024", gdp_q3=100.5) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    wb.create_sheet("Contents")
    q = ["2023Q2", "2023Q3", "2023Q4", "2024Q1"]
    _sheet(
        wb,
        "T10101-Q",
        "Table 1.1.1. Percent Change",
        "[Percent] SAAR",
        "Quarterly data from 2023Q2 to 2024Q1",
        published,
        q,
        [["1", "    Gross domestic product", "A191RL", 2.1, 4.9, 3.4, 1.6]],
    )
    _sheet(
        wb,
        "T10105-Q",
        "Table 1.1.5. GDP",
        "[Millions of dollars] SAAR",
        "Quarterly data from 2023Q2 to 2024Q1",
        published,
        q,
        [["1", "    Gross domestic product", "A191RC", 200.0, 201.0, 202.0, 203.0]],
    )
    _sheet(
        wb,
        "T10106-Q",
        "Table 1.1.6. Real GDP",
        "[Millions of chained (2017) dollars] SAAR",
        "Quarterly data from 2023Q2 to 2024Q1",
        published,
        q,
        [
            ["1", "    Gross domestic product", "A191RX", 100.0, gdp_q3, 101.0, "....."],
            ["2", "Personal consumption expenditures", "DPCERX", 70.0, 71.0, 72.0, 73.0],
        ],
    )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def synthetic_section2(published="Data published April 26, 2024") -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    m = ["2024M01", "2024M02", "2024M03"]
    _sheet(
        wb,
        "T20804-M",
        "Table 2.8.4. PCE prices",
        "[Index numbers, 2017=100]",
        "Monthly data from 2024M01 to 2024M03",
        published,
        m,
        [
            ["1", "PCE", "DPCERG", 121.0, 121.3, 121.6],
            ["25", "  PCE excluding food and energy", "DPCCRG", 120.0, 120.4, 120.8],
        ],
    )
    _sheet(
        wb,
        "T20600-M",
        "Table 2.6.",
        "[Millions of dollars]",
        "Monthly data from 2024M01 to 2024M03",
        published,
        m,
        [
            ["35", "  Personal saving rate", "A072RC", 3.8, 3.6, 3.2],
            ["37", "    Total, chained", "A067RX", 500.0, 501.0, 502.0],
        ],
    )
    _sheet(
        wb,
        "T20806-M",
        "Table 2.8.6.",
        "[Millions of chained (2017) dollars]",
        "Monthly data from 2024M01 to 2024M03",
        published,
        m,
        [["1", "PCE", "DPCERX", 700.0, 701.0, 702.0]],
    )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SF1 = A.SectionFile("Section1all_xls.xlsx", 1, False, "xlsx")
SF2 = A.SectionFile("Section2all_xls.xlsx", 2, False, "xlsx")


def test_folder_parsing_and_urls():
    assert FOLDER.estimate_kind == "Advance" and FOLDER.folder_date == date(2024, 4, 26)
    assert FOLDER.release_quarter == "2024Q1"
    old = A.parse_folder("2004\\Q1\\1. Advance_April-29-2004")
    assert old.estimate_kind == "Advance" and old.folder_date == date(2004, 4, 29)
    assert old.file_url("Section1ALL_xls.xls").endswith(
        "/2004/Q1/1.%20Advance_April-29-2004/Section1ALL_xls.xls"
    )
    assert A.parse_folder("2003old\\01_January\\_notes") is None
    low = A.parse_folder("2014\\q3\\Advance_October-30-2014")  # the archive really has a lower-case q3
    assert low.release_quarter == "2014Q3" and low.posix == "2014/q3/Advance_October-30-2014"
    assert A.parse_folder("2024\\Q1\\Advance_April-26-2024\\UND") is None
    names = ["Section1all_xls.xls", "Section1ALL_Hist.xls", "Section3all_xls.xls", "WhatsNew.inc"]
    assert [s.name for s in A.section_files(names, {1, 2}, include_hist=False)] == ["Section1all_xls.xls"]
    assert len(A.section_files(names, {1, 2}, include_hist=True)) == 2


def test_listing_payloads():
    root = A.SERVER_ROOT
    payload = {
        "FileArray": [
            root + "2024",
            root + "2024\\Q1",
            root + "2024\\Q1\\Second_May-30-2024",
            root + "2024\\Q1\\Advance_April-26-2024",
            root + "2024\\Q1\\Advance_April-26-2024\\UND",
        ]
    }
    assert [f.label for f in A.folders_from_listing(payload)] == [
        "Advance_April-26-2024",
        "Second_May-30-2024",
    ]
    files = {
        "Filearray3": [
            root + FOLDER.path + "\\Section1all_xls.xlsx",
            root + FOLDER.path + "\\UND\\Section1all_xls.xlsx",
        ]
    }
    assert A.files_from_listing(files, FOLDER) == ["Section1all_xls.xlsx"]


def test_published_line_parsing():
    assert A.parse_published("Data published July 27, 2012     ") == date(2012, 7, 27)
    assert A.parse_published("Data published 7/27/2012") == date(2012, 7, 27)
    assert A.parse_published("Data published Oct 27 2017 8:30AM") == date(2017, 10, 27)
    assert A.parse_published("Data published sometime") is None
    assert A.code_matches("A191RX1", "A191RX") and A.code_matches("DPCCRG3", "DPCCRG")
    assert not A.code_matches("A191RXX", "A191RX") and not A.code_matches("A191RX12", "A191RX")


def test_legacy_xls_layout_with_year_subperiod_headers_and_blocks():
    # Older .xls sheets: year row + sub-period row, and monthly tables split into column blocks.
    rows = [
        ("Table 2.8.4.",),
        ("[Index numbers, 2005=100]",),
        ("Monthly data from 1969 To 2012",),
        ("Bureau of Economic Analysis",),
        ("Data published July 31, 2012     ",),
        ("File created 8/1/2012",),
        ("",),
        ("Line", "", "", 2011.0, 2011.0),
        ("", "", "", 11.0, 12.0),
        (6.0, "  PCE excluding food and energy", "DPCCRG3", 10.5, 10.6),
        ("",),
        ("Line", "", "", 2012.0, 2012.0),
        ("", "", "", 1.0, 2.0),
        (6.0, "  PCE excluding food and energy", "DPCCRG3", 10.7, ""),
    ]
    meta = A.sheet_meta("20804 Month", rows)
    assert meta.frequency == "M" and meta.published_date == date(2012, 7, 31)
    assert A.sheet_table_and_freq("20804 Month") == ("20804", "M")
    ex = A.extract_series(rows, "M", "DPCCRG")
    assert ex.code == "DPCCRG3"
    assert ex.values == {"2011M11": 10.5, "2011M12": 10.6, "2012M01": 10.7}


def test_ingest_stores_vintages_with_sheet_published_dates(store):
    r1 = V.ingest_file(store, FOLDER, SF1, synthetic_section1(), [s for s in V.SPECS if s.section == 1])
    r2 = V.ingest_file(store, FOLDER, SF2, synthetic_section2(), [s for s in V.SPECS if s.section == 2])
    assert r1["status"] == r2["status"] == "ok" and not r1["not_found"] and not r2["not_found"]
    df = store.con.execute("SELECT * FROM release_vintages").df()
    gdp = df[df.series_key == "GDP"].sort_values("period")
    # GDP sheet says April 25, folder says April 26: the sheet wins.
    assert set(gdp.published_date.astype(str)) == {"2024-04-25"}
    assert gdp.vintage_id.iloc[0] == "2024-04-25@2024/Q1/Advance_April-26-2024"
    assert set(df[df.series_key == "PCE_CORE"].published_date.astype(str)) == {"2024-04-26"}
    # Non-numeric marker is kept as text, never as a number.
    q1 = gdp[gdp.period.dt.date == date(2024, 1, 1)].iloc[0]
    assert q1.raw_value == "....." and q1.value != q1.value  # NaN
    # Monthly DPCERX comes from the monthly sheet, not the quarterly T10106 row.
    pce = df[df.series_key == "PCE_REAL"]
    assert set(pce.sheet) == {"T20806-M"} and len(pce) == 3
    assert set(df.series_key) == {s.series_key for s in V.SPECS}
    # Re-ingesting the same file is a no-op (append-only, no duplicates).
    again = V.ingest_file(store, FOLDER, SF1, synthetic_section1(), [s for s in V.SPECS if s.section == 1])
    assert again["inserted"] == 0 and again["conflicts"] == 0
    # The extracted cells are archived next to the provenance.
    files = store.con.execute("SELECT extract_path, file_sha256 FROM release_vintage_files").fetchall()
    assert all(p and len(sha) == 64 for p, sha in files)


def test_conflicting_reparse_is_not_written(store):
    specs = [V.SPEC_BY_KEY["GDP"]]
    V.ingest_file(store, FOLDER, SF1, synthetic_section1(gdp_q3=100.5), specs)
    res = V.ingest_file(store, FOLDER, SF1, synthetic_section1(gdp_q3=999.0), specs)
    assert res["conflicts"] == 1 and res["inserted"] == 0
    v = store.con.execute(
        "SELECT value FROM release_vintages WHERE series_key='GDP' AND period=DATE '2023-07-01'"
    ).fetchall()
    assert v == [(100.5,)]


def test_missing_published_line_is_null_and_flagged(store):
    V.ingest_file(store, FOLDER, SF1, synthetic_section1(published=None), [V.SPEC_BY_KEY["GDP"]])
    df = store.con.execute("SELECT DISTINCT published_date, vintage_id FROM release_vintages").fetchall()
    assert df == [(None, "unknown-date@2024/Q1/Advance_April-26-2024")]
    flags = json.loads(V.undated_sheets(store).iloc[0]["flags"])
    assert "published_date_missing" in flags
    # Undated rows never enter release-order or as-of views.
    assert V.releases(store, "GDP").empty
    assert V.as_published_on(store, "GDP", date(2030, 1, 1)).empty


def test_release_order_and_as_of_views(store):
    specs = [V.SPEC_BY_KEY["GDP"]]
    V.ingest_file(store, FOLDER, SF1, synthetic_section1(gdp_q3=100.5), specs)
    V.ingest_file(
        store, FOLDER2, SF1, synthetic_section1(published="Data published May 30, 2024", gdp_q3=100.7), specs
    )
    # A later folder re-carrying the same publication date counts as one release, not two.
    dup = A.parse_folder("2024\\Q2\\Advance_July-26-2024")
    V.ingest_file(
        store, dup, SF1, synthetic_section1(published="Data published May 30, 2024", gdp_q3=100.7), specs
    )
    rel = V.releases(store, "GDP", date(2023, 7, 1))
    assert list(rel.value) == [100.5, 100.7] and list(rel.n_folders) == [1, 2]
    tab = V.release_table(store, "GDP").set_index("period")
    row = tab.loc[date(2023, 7, 1)]
    assert row["first"] == 100.5 and row["second"] == 100.7 and row["latest"] == 100.7
    assert row["third"] is None and row["first_published"] == date(2024, 4, 25)
    assert not row["complete_history"]  # present in the earliest stored vintage: first *archived*
    asof = V.as_published_on(store, "GDP", date(2024, 5, 1)).set_index("period")
    assert asof.loc[date(2023, 7, 1), "value"] == 100.5
    assert V.as_published_on(store, "GDP", date(2024, 4, 24)).empty
    s = V.summary(store).set_index("series_key")
    assert s.loc["GDP", "n_publications"] == 2 and s.loc["GDP", "n_folders"] == 3


def test_unknown_series_rejected():
    with pytest.raises(ValueError):
        V._specs_for(["NOPE"])


def test_as_of_snapshot_includes_recarried_history_with_older_date(store):
    # 2010-2017 folders carry a _Hist workbook whose "Data published" date is its last update, older than the
    # main workbook's. The as-of view returns the folder's whole snapshot, each row keeping its own date.
    spec = [V.SPEC_BY_KEY["GDP"]]
    hist = A.SectionFile("Section1ALL_Hist.xlsx", 1, True, "xlsx")
    V.ingest_file(store, FOLDER2, SF1, synthetic_section1(published="Data published May 30, 2024"), spec)
    V.ingest_file(store, FOLDER2, hist, synthetic_section1(published="Data published April 25, 2024"), spec)
    asof = V.as_published_on(store, "GDP", date(2024, 6, 1))
    assert set(asof.published_date) == {date(2024, 5, 30)}  # overlap resolved to the newer main workbook
    early = V.as_published_on(store, "GDP", date(2024, 5, 1))
    assert early.empty  # no snapshot was published by then (the Hist copy lives in the May folder only)
