"""Vintage integrity: revisions are appended, never overwritten; as-of queries reproduce what we knew."""

from datetime import date, datetime

import pytest

from macro_lab.store import Obs

T1, T2, T3 = datetime(2026, 1, 10), datetime(2026, 2, 10), datetime(2026, 3, 10)


def test_first_load_is_backfill_then_new_and_revision(store):
    r1 = store.write_observations(
        [Obs("X", date(2025, 11, 1), 1.0), Obs("X", date(2025, 12, 1), 2.0)], "r1", T1
    )
    assert (r1.backfill, r1.new, r1.revised) == (2, 0, 0)
    r2 = store.write_observations(
        [Obs("X", date(2025, 11, 1), 1.0), Obs("X", date(2025, 12, 1), 2.5), Obs("X", date(2026, 1, 1), 3.0)],
        "r2",
        T2,
    )
    assert (r2.unchanged, r2.revised, r2.new, r2.backfill) == (1, 1, 1, 0)
    # A period older than our latest that we had never seen is history, not a forward observation.
    r3 = store.write_observations([Obs("X", date(2020, 1, 1), 0.5)], "r3", T3)
    assert r3.backfill == 1 and r3.new == 0


def test_revision_preserves_prior_vintage_and_as_of_reproduces_it(store):
    store.write_observations([Obs("X", date(2025, 12, 1), 2.0)], "r1", T1)
    store.write_observations([Obs("X", date(2025, 12, 1), 2.5)], "r2", T2)
    latest = store.series("X")
    assert latest["value"].tolist() == [2.5]
    assert latest["n_vintages"].tolist() == [2]
    assert store.series("X", as_of=T1)["value"].tolist() == [2.0]
    assert store.series("X", as_of=datetime(2025, 1, 1)).empty
    v = store.vintages("X", date(2025, 12, 1))
    assert v["value"].tolist() == [2.0, 2.5]
    assert v["change_kind"].tolist() == ["backfill", "revision"]


def test_unchanged_refresh_writes_nothing(store):
    obs = [Obs("X", date(2025, 12, 1), 2.0)]
    store.write_observations(obs, "r1", T1)
    r = store.write_observations(obs, "r2", T2)
    assert r.unchanged == 1
    assert store.con.execute("select count(*) from observations").fetchone()[0] == 1


def test_missing_value_is_null_not_zero_and_later_fill_is_a_revision(store):
    store.write_observations([Obs("X", date(2025, 10, 1), None, "unavailable")], "r1", T1)
    df = store.series("X")
    assert df["value"].isna().all() and df["footnote"].iloc[0] == "unavailable"
    r = store.write_observations([Obs("X", date(2025, 10, 1), 1.5)], "r2", T2)
    assert r.revised == 1


def test_duplicate_period_in_batch_is_rejected(store):
    with pytest.raises(ValueError):
        store.write_observations([Obs("X", date(2025, 1, 1), 1.0), Obs("X", date(2025, 1, 1), 2.0)], "r", T1)
