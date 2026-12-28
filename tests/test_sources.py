"""Source parsers against small synthetic payloads shaped like the real responses (values are made up)."""

from datetime import date

import pytest

from macro_lab.http import SourceError
from macro_lab.sources import bea, bls, fed, treasury


def test_bls_parse_handles_unavailable_and_annual_average():
    payload = {
        "status": "REQUEST_SUCCEEDED",
        "message": [],
        "Results": {
            "series": [
                {
                    "seriesID": "CUSR0000SA0",
                    "data": [
                        {"year": "2025", "period": "M13", "value": "999.0", "footnotes": [{}]},
                        {"year": "2025", "period": "M11", "value": "324.1", "footnotes": [{}]},
                        {
                            "year": "2025",
                            "period": "M10",
                            "value": "-",
                            "footnotes": [
                                {
                                    "code": "X",
                                    "text": "Data unavailable due to the 2025 lapse in appropriations.",
                                }
                            ],
                        },
                    ],
                }
            ]
        },
    }
    obs, _ = bls.parse_response(payload, {"CUSR0000SA0": "CPI"})
    by = {o.period: o for o in obs}
    assert set(by) == {date(2025, 11, 1), date(2025, 10, 1)}
    assert by[date(2025, 10, 1)].value is None
    assert "lapse" in by[date(2025, 10, 1)].footnote
    assert by[date(2025, 11, 1)].value == 324.1


def test_bls_refused_request_raises():
    with pytest.raises(SourceError, match="threshold"):
        bls.parse_response({"status": "REQUEST_NOT_PROCESSED", "message": ["daily threshold reached"]}, {})


def test_bls_year_windows_cover_range_without_overlap():
    w = bls.year_windows(1970, 2026, 10)
    years = sorted(y for a, b in w for y in range(a, b + 1))
    assert years == list(range(1970, 2027))


def test_bea_flat_file_parse():
    text = (
        '%SeriesCode,Period,Value\nA191RX,2026Q2,"24,408,011"\nA191RX,2026Q3,"24,665,201"\nZZZ,2026Q3,"1"\n'
    )
    obs, extract = bea.parse_flat_file(text, {"A191RX": "GDP"})
    assert [(o.period, o.value) for o in obs] == [
        (date(2026, 4, 1), 24408011.0),
        (date(2026, 7, 1), 24665201.0),
    ]
    assert "ZZZ" not in extract
    assert bea.parse_period("2026M10") == date(2026, 10, 1)


def test_bea_missing_series_raises():
    with pytest.raises(SourceError):
        bea.parse_flat_file('A191RX,2026Q3,"1"\n', {"A191RX": "GDP", "DPCERX": "PCE_REAL"})


def test_treasury_csv_varying_columns_and_blanks():
    text = 'Date,"1 Mo","2 Yr","10 Yr"\n12/16/2026,4.30,4.71,4.90\n12/15/2026,4.30,,N/A\n'
    obs = treasury.parse_csv(text, {"2 Yr": "UST2Y", "10 Yr": "UST10Y"})
    assert [(o.series_key, o.period, o.value) for o in obs] == [
        ("UST2Y", date(2026, 12, 16), 4.71),
        ("UST10Y", date(2026, 12, 16), 4.90),
    ]


FED_HTML = """
<h4>2026</h4><table><thead><tr><th>Date</th><th>Increase</th><th>Decrease</th><th>Level (%)</th></tr></thead><tbody>
<tr><td class="bold stub">December 10</td><td>25</td><td>0</td><td>4.00-4.25</td></tr>
<tr class="alt"><td>September 17</td><td>25</td><td>0</td><td>3.75-4.00</td></tr>
</tbody></table>
<h4>2002</h4><table><tbody>
<tr><td>November 6</td><td>...</td><td>50</td><td>1.25</td></tr>
</tbody></table>
"""


def test_fed_parse_ranges_single_targets_and_alt_rows():
    ds = fed.parse_page(FED_HTML)
    assert ds == [
        {"date": date(2026, 12, 10), "lower": 4.0, "upper": 4.25, "change_bp": 25},
        {"date": date(2026, 9, 17), "lower": 3.75, "upper": 4.0, "change_bp": 25},
        {"date": date(2002, 11, 6), "lower": 1.25, "upper": 1.25, "change_bp": -50},
    ]
    obs = fed.to_observations(ds)
    assert len(obs) == 6


def test_fed_validation_flags_inconsistent_levels():
    ds = fed.parse_page(FED_HTML)[:2]
    assert fed.validate(ds) == []
    ds[0]["change_bp"] = 50
    assert len(fed.validate(ds)) == 1


def test_fed_range_change_cell_is_not_validated_as_number():
    html = (
        "<h4>2008</h4><table><tr><td>December 16</td><td>...</td><td>75-100</td><td>0-0.25</td></tr></table>"
    )
    (d,) = fed.parse_page(html)
    assert (d["lower"], d["upper"], d["change_bp"]) == (0.0, 0.25, None)
