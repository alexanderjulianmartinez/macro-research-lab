"""Release calendar: parsers (SYNTHETIC payloads shaped like the official feeds), time zones, revisions, status."""

import json
from datetime import date, datetime

from macro_lab import release_calendar as rc
from macro_lab.sources import schedules as S
from macro_lab.store import Obs

BEA_ICS = (
    "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:GDP (Advance Estimate)\\, 4th Quarter and Year 2026\r\n"
    "DTSTART;VALUE=DATE-TIME:20270128T133000Z\r\nUID:a\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nSUMMARY:Personal Income and Outlays\\, Decem\r\n ber 2026\r\nDTSTART:20270128T133000Z\r\nUID:b\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nSUMMARY:GDP by County and Personal Income by County\\, 2026\r\nDTSTART:20271201T133000Z\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nSUMMARY:U.S. International Trade in Goods and Services\\, May 2027\r\nDTSTART:20270707T123000Z\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nSUMMARY:GDP (Second Estimate) and Corporate Profits\\, 1st Quarter 2027\r\nDTSTART:20270527T123000Z\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)


def test_bea_ics_parse_folding_escapes_and_periods():
    rel = S.bea_releases(BEA_ICS)
    by = {r.release_id: r for r in rel}
    assert set(by) == {"bea:gdp-advance:2026-Q4", "bea:pio:2026-12", "bea:gdp-second:2027-Q1"}
    assert by["bea:pio:2026-12"].release_name == "Personal Income and Outlays, December 2026"
    assert by["bea:gdp-advance:2026-Q4"].scheduled_local_text == "2027-01-28 08:30 EST"
    assert "GDP" in by["bea:gdp-second:2027-Q1"].indicator_keys and by["bea:pio:2026-12"].data_source == "bea"


def test_et_to_utc_across_dst():
    winter = S.et(date(2027, 1, 13), 8, 30)
    summer = S.et(date(2027, 7, 14), 8, 30)
    r1 = S.ScheduledRelease("x:1", "cpi", "BLS", "CPI", winter, "official_calendar", "t", "u")
    r2 = S.ScheduledRelease("x:2", "cpi", "BLS", "CPI", summer, "official_calendar", "t", "u")
    assert r1.scheduled_utc == datetime(2027, 1, 13, 13, 30)
    assert r2.scheduled_utc == datetime(2027, 7, 14, 12, 30)
    # DST transition day (2027-03-14): 8:30 ET is already EDT
    assert S.ScheduledRelease(
        "x:3", "cpi", "BLS", "CPI", S.et(date(2027, 3, 14), 8, 30), "official_calendar", "t", "u"
    ).scheduled_utc == datetime(2027, 3, 14, 12, 30)


CENSUS_HTML = """
<tr height="20"> <td height="20"><a href="/retail">Advance Monthly Sales for Retail and Food Services</a></td>
<td sorttable_customkey="202701150830">January 15, 2027</td> <td>8:30 AM</td> <td>December 2026</td> </tr>
<tr height="20"> <td height="20"><a href="/construction/nrc">New Residential Construction (Building Permits,
   Housing Starts, and Housing Completions)</a></td> <td sorttable_customkey="202701200830">January 20, 2027</td>
<td>8:30 AM</td> <td>December 2026</td> </tr>
<tr height="20"> <td height="20"><a href="/wholesale/">Monthly Wholesale Trade</a></td>
<td sorttable_customkey="202701081000">January 8, 2027</td> <td>10:00 AM</td> <td>November 2026</td> </tr>
"""


def test_census_calendar_parse():
    rel = S.census_releases(CENSUS_HTML)
    assert [(r.release_id, r.scheduled_utc) for r in rel] == [
        ("census:retail-sales:2026-12", datetime(2027, 1, 15, 13, 30)),
        ("census:new-residential-construction:2026-12", datetime(2027, 1, 20, 13, 30)),
    ]
    assert rel[1].indicator_keys == ["HOUSING_STARTS", "PERMITS"]
    assert "\n" not in rel[1].release_name


FOMC_HTML = """
<h4><a id="1">2027 FOMC Meetings</a></h4>
<div class="row fomc-meeting"><div class="fomc-meeting__month col-xs-5"><strong>January</strong></div>
<div class="fomc-meeting__date col-xs-4">26-27</div></div>
<div class="row fomc-meeting"><div class="fomc-meeting__month col-xs-5"><strong>Apr/May</strong></div>
<div class="fomc-meeting__date col-xs-4">30-1*</div></div>
<div class="row fomc-meeting"><div class="fomc-meeting__month col-xs-5"><strong>August</strong></div>
<div class="fomc-meeting__date col-xs-4">16 (unscheduled)</div></div>
"""


def test_fomc_statement_day_spanning_months_and_sep():
    rel = S.fomc_releases(FOMC_HTML)
    assert [r.release_id for r in rel] == ["fed:fomc:2027-01", "fed:fomc:2027-05"]
    assert rel[0].scheduled_utc == datetime(2027, 1, 27, 19, 0)
    assert (
        rel[1].scheduled_et.date() == date(2027, 5, 1)
        and "Summary of Economic Projections" in rel[1].release_name
    )


def test_fed_statcal_and_h41_rule_reconciliation():
    payload = json.dumps(
        {
            "events": [
                {
                    "title": "H.4.1 - Factors Affecting Reserve Balances",
                    "time": "4:30 p.m.",
                    "month": "2026-12",
                    "days": "3, 10, 28",
                    "type": "Stat",
                },
                {
                    "title": "G.19 - Consumer Credit",
                    "time": "3:00 p.m.",
                    "month": "2026-12",
                    "days": "7",
                    "type": "Stat",
                },
                {
                    "title": "Z.1 - Financial Accounts",
                    "time": "12:00 p.m.",
                    "month": "2026-12",
                    "days": "9",
                    "type": "Stat",
                },
            ]
        }
    )
    rel, cov = S.fed_statcal_releases(payload)
    assert sorted(r.release_id for r in rel) == [
        "fed:g19:2026-12-07",
        "fed:h41:2026-12-03",
        "fed:h41:2026-12-10",
        "fed:h41:2026-12-28",
    ]
    assert cov["h41"] == {"2026-12"}
    rule = S.h41_rule(date(2026, 12, 1), cov["h41"], weeks=10)
    assert all(not r.release_id.startswith("fed:h41:2026-12") for r in rule)
    assert all(r.schedule_basis == "official_rule" for r in rule)


def test_h41_rule_shifts_thanksgiving_dol_does_not():
    h = S.h41_rule(date(2027, 11, 22), set(), weeks=1)
    assert h[0].scheduled_et.date() == date(2027, 11, 26)  # Thanksgiving Thu 25 Nov -> Fri
    d = S.dol_rule(date(2027, 11, 22), weeks=1)
    assert d[0].scheduled_et.date() == date(2027, 11, 25) and "unverified" in d[0].notes


def test_g17_dates_and_treasury_auctions():
    g = S.g17_releases(
        "January 2027   15-January-2027\nOctober 2025   NA\nDecember 2025   03-December-2025 and 23-December-2025"
    )
    assert [r.release_id for r in g] == ["fed:g17:2027-01-15", "fed:g17:2025-12-03", "fed:g17:2025-12-23"]
    assert all(r.reference_period is None for r in g)
    t = S.treasury_auctions(
        [
            {
                "securityType": "Bill",
                "type": "Bill",
                "securityTerm": "13-Week",
                "competitiveAuctionCloseDate": "2026-12-21T00:00:00",
                "competitiveAuctionCloseTime": "11:30 AM",
            },
            {
                "securityType": "Note",
                "type": "TIPS",
                "securityTerm": "4-Year 10-Month",
                "cusip": "X1",
                "reopening": "Yes",
                "competitiveAuctionCloseDate": "2026-12-23T00:00:00",
                "competitiveAuctionCloseTime": "01:00 PM",
                "announcementDate": "2026-12-17T00:00:00",
            },
        ]
    )
    assert len(t) == 1 and t[0].scheduled_utc == datetime(2026, 12, 23, 18, 0) and t[0].indicator_keys == []


def test_bls_ics_import_with_tzid():
    ics = (
        "BEGIN:VEVENT\nSUMMARY:Consumer Price Index for December 2026\nDTSTART;TZID=US-Eastern:20270113T083000\nEND:VEVENT\n"
        "BEGIN:VEVENT\nSUMMARY:Productivity and Costs for Fourth Quarter 2026\nDTSTART;TZID=US-Eastern:20270204T083000\nEND:VEVENT\n"
        "BEGIN:VEVENT\nSUMMARY:Real Earnings for December 2026\nDTSTART;TZID=US-Eastern:20270113T083000\nEND:VEVENT\n"
    )
    rel = S.bls_releases(ics)
    assert [(r.release_id, r.scheduled_utc) for r in rel] == [
        ("bls:consumer-price-index:2026-12", datetime(2027, 1, 13, 13, 30)),
        ("bls:productivity-and-costs:2026-Q4", datetime(2027, 2, 4, 13, 30)),
    ]


def _rel(rid="bea:pio:2026-11", when=datetime(2026, 12, 23, 8, 30), period="2026-11", kind="pio"):
    return S.ScheduledRelease(
        rid,
        kind,
        "BEA",
        "Personal Income and Outlays",
        when.replace(tzinfo=S.ET),
        "official_calendar",
        "bea_ics",
        "u",
        period,
    )


def test_revised_date_preserved_in_history(store):
    rc.upsert(store, [_rel()], "bea_ics", seen_at=datetime(2026, 12, 1))
    c = rc.upsert(store, [_rel(when=datetime(2027, 1, 7, 8, 30))], "bea_ics", seen_at=datetime(2026, 12, 10))
    assert c["rescheduled"] == 1
    h = rc.history(store, "bea:pio:2026-11")
    assert h["scheduled_at_utc"].tolist() == [datetime(2026, 12, 23, 13, 30), datetime(2027, 1, 7, 13, 30)]
    row = store.con.execute("SELECT scheduled_at_utc, previous_scheduled_at FROM release_schedule").fetchone()
    assert row == (datetime(2027, 1, 7, 13, 30), datetime(2026, 12, 23, 13, 30))


def test_vanished_future_entry_is_withdrawn_not_deleted(store):
    rc.upsert(
        store,
        [_rel(), _rel("bea:pio:2026-12", datetime(2027, 1, 28, 8, 30), "2026-12")],
        "bea_ics",
        seen_at=datetime(2026, 12, 1),
    )
    c = rc.upsert(store, [_rel()], "bea_ics", seen_at=datetime(2026, 12, 2))
    assert c["withdrawn"] == 1
    df = rc.releases(store, datetime(2026, 1, 1), datetime(2028, 1, 1), now=datetime(2026, 12, 2))
    assert dict(zip(df["release_id"], df["status"], strict=True))["bea:pio:2026-12"] == "withdrawn"


def test_rule_never_overrides_official_calendar(store):
    official = S.ScheduledRelease(
        "fed:h41:2026-12-28",
        "h41",
        "Federal Reserve Board",
        "H.4.1",
        S.et(date(2026, 12, 28), 16, 30),
        "official_calendar",
        "fed_statcal",
        "u",
    )
    rule = S.ScheduledRelease(
        "fed:h41:2026-12-28",
        "h41",
        "Federal Reserve Board",
        "H.4.1",
        S.et(date(2026, 12, 28), 17, 0),
        "official_rule",
        "fed_h41_rule",
        "u",
    )
    rc.upsert(store, [official], "fed_statcal", seen_at=datetime(2026, 12, 1))
    rc.upsert(store, [rule], "fed_h41_rule", seen_at=datetime(2026, 12, 1), reconcile=False)
    assert (
        store.con.execute("SELECT schedule_basis FROM release_schedule").fetchone()[0] == "official_calendar"
    )


def test_status_logic_and_publication_time_never_inferred(store):
    sched_utc = datetime(2026, 12, 23, 13, 30)
    rc.upsert(store, [_rel()], "bea_ics", seen_at=datetime(2026, 12, 1))
    # An observation seen BEFORE the scheduled time (e.g. backfill) must not mark the release observed.
    store.write_observations([Obs("PCE_REAL", date(2026, 10, 1), 1.0)], "r0", datetime(2026, 12, 1))
    store.write_observations([Obs("PCE_REAL", date(2026, 11, 1), 2.0)], "r1", datetime(2026, 12, 20))
    status = lambda now: rc.releases(store, datetime(2026, 12, 1), datetime(2027, 1, 1), now).iloc[0]  # noqa: E731
    assert status(datetime(2026, 12, 22))["status"] == "scheduled"
    assert status(datetime(2026, 12, 23, 14))["status"] == "due"  # value for 2026-11 seen before release time
    assert rc.due_sources(store, datetime(2026, 12, 23, 14)) == {"bea"}
    store.write_observations([Obs("PCE_REAL", date(2026, 11, 1), 2.1)], "r2", datetime(2026, 12, 23, 14, 5))
    row = status(datetime(2026, 12, 23, 15))
    assert row["status"] == "observed" and row["first_observed_at"] == datetime(2026, 12, 23, 14, 5)
    assert row["first_observed_at"] > sched_utc
    assert row["actual_published_at"] is None or str(row["actual_published_at"]) in ("NaT", "None")
    assert rc.due_sources(store, datetime(2026, 12, 23, 15)) == set()
    # As of an earlier `now`, the later observation is invisible (reproducible status).
    assert status(datetime(2026, 12, 23, 14))["status"] == "due"


def test_due_sources_only_same_et_day(store):
    rc.upsert(store, [_rel(when=datetime(2026, 12, 22, 8, 30))], "bea_ics", seen_at=datetime(2026, 12, 1))
    assert rc.due_sources(store, datetime(2026, 12, 22, 20)) == {"bea"}  # 15:00 ET same day
    assert rc.due_sources(store, datetime(2026, 12, 23, 14)) == set()  # next ET day
    assert rc.due_sources(store, datetime(2026, 12, 22, 13)) == set()  # 08:00 ET, before release


def test_unlinked_and_upcoming(store):
    t = S.ScheduledRelease(
        "treasury:auction:X",
        "auction",
        "U.S. Treasury",
        "Auction",
        S.et(date(2026, 12, 23), 13, 0),
        "official_calendar",
        "treasurydirect",
        "u",
        indicator_keys=[],
    )
    rc.upsert(store, [t], "treasurydirect", seen_at=datetime(2026, 12, 1))
    assert rc.upcoming(store, 14, now=datetime(2026, 12, 20))["status"].tolist() == ["scheduled"]
    assert rc.releases(store, datetime(2026, 12, 1), datetime(2027, 1, 1), datetime(2026, 12, 24))[
        "status"
    ].tolist() == ["unlinked"]


def test_period_start_tolerates_null_from_pandas():
    from macro_lab.release_calendar import _period_start

    assert _period_start(float("nan")) is None and _period_start(None) is None
    assert _period_start("2026-Q3") == date(2026, 7, 1) and _period_start("2026-11") == date(2026, 11, 1)
