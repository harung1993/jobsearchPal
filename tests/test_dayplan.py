"""The day plan (Coach checks in, 2026-12-01): what the person said they'd do on a day, ticked by the app when it sees
it done and by the person otherwise."""
from datetime import date

import pytest

from autoapply import coach, dayplan, goals
from autoapply.config import Settings
from autoapply.db import DB

DAY = date(2026, 12, 2)


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def settings(tmp_path):
    return Settings(root=tmp_path, raw={"data_dir": str(tmp_path / "data")}, profile={"first_name": "Alex"})


def _job(db, jid="greenhouse:fennel:1", company="Fennel", title="Analytics Engineer"):
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": title, "location": "Remote",
                   "url": "https://x", "apply_url": "https://x", "description": "dbt"})
    return jid


def test_save_and_get_round_trip(db):
    dayplan.save(db, DAY, [{"text": "Send Fennel", "kind": "apply", "job_id": "j1"}, {"text": "A walk", "kind": "you"}],
                 "evening")
    p = dayplan.get(db, DAY)
    assert p["day"] == DAY.isoformat() and p["made_from"] == "evening"
    assert [i["text"] for i in p["items"]] == ["Send Fennel", "A walk"]
    assert p["items"][0]["job_id"] == "j1" and p["items"][0]["done"] is False
    assert dayplan.get(db, date(2026, 12, 3)) is None


def test_save_twice_keeps_mood_and_made_at(db):
    dayplan.save(db, DAY, [{"text": "one", "kind": "other"}], "evening")
    dayplan.set_mood(db, DAY, "rough")
    first = dayplan.get(db, DAY)["made_at"]
    dayplan.save(db, DAY, [{"text": "two", "kind": "other"}], "dashboard")
    p = dayplan.get(db, DAY)
    assert [i["text"] for i in p["items"]] == ["two"]
    assert p["mood"] == "rough" and p["made_at"] == first


def test_bad_kind_becomes_other_and_text_is_clipped(db):
    dayplan.save(db, DAY, [{"text": "x" * 300, "kind": "nonsense"}, {"text": "  ", "kind": "you"}] +
                 [{"text": f"t{i}", "kind": "other"} for i in range(12)], "evening")
    items = dayplan.get(db, DAY)["items"]
    assert items[0]["kind"] == "other" and len(items[0]["text"]) == 120
    assert len(items) == 8  # blank rows dropped, at most 8 kept


def test_apply_item_ticks_when_job_submitted_that_day(db, settings):
    jid = _job(db)
    dayplan.save(db, DAY, [{"text": "Send Fennel", "kind": "apply", "job_id": jid}], "evening")
    db.update(jid, status="submitted", submitted_at=f"{DAY.isoformat()} 10:15")
    p = dayplan.refresh_done(db, settings, DAY)
    assert p["items"][0]["done"] is True and p["items"][0]["done_by"] == "auto"
    assert dayplan.counts(p) == (1, 1)


def test_apply_item_not_ticked_when_submitted_another_day(db, settings):
    jid = _job(db)
    dayplan.save(db, DAY, [{"text": "Send Fennel", "kind": "apply", "job_id": jid}], "evening")
    db.update(jid, status="submitted", submitted_at="2026-12-04 09:00")
    assert dayplan.refresh_done(db, settings, DAY)["items"][0]["done"] is False


def test_reach_item_ticks_from_a_contact_that_day(db, settings):
    dayplan.save(db, DAY, [{"text": "Message Sam", "kind": "reach", "person": "Sam Rivera", "company": "Tidewater Bank"}],
                 "evening")
    coach.add_contact(db, "Sam Rivera", company="Tidewater Bank", how="Email", at=DAY.isoformat())
    assert dayplan.refresh_done(db, settings, DAY)["items"][0]["done"] is True


def test_tap_is_never_undone_by_refresh(db, settings):
    dayplan.save(db, DAY, [{"text": "A walk", "kind": "you"}], "evening")
    dayplan.tick(db, DAY, 0, True)
    p = dayplan.refresh_done(db, settings, DAY)
    assert p["items"][0]["done"] is True and p["items"][0]["done_by"] == "tap"


def test_tick_prep_credits_weekly_goal_minutes(db):
    dayplan.save(db, DAY, [{"text": "Prep for Harbor AI", "kind": "prep"}], "evening")
    dayplan.tick(db, DAY, 0, True)
    assert goals.actuals(db, DAY)["prep"] > 0


def test_set_mood_rejects_unknown(db):
    dayplan.save(db, DAY, [], "evening")
    with pytest.raises(ValueError):
        dayplan.set_mood(db, DAY, "meh")
    dayplan.set_mood(db, DAY, None)
    assert dayplan.get(db, DAY)["mood"] is None


def test_target_day_after_midnight_is_today():
    from datetime import datetime
    assert dayplan.target_day(datetime(2026, 12, 3, 0, 30)) == date(2026, 12, 3)


def test_target_day_after_evening_time_is_tomorrow():
    from datetime import datetime
    assert dayplan.target_day(datetime(2026, 12, 2, 20, 0)) == date(2026, 12, 3)
    assert dayplan.target_day(datetime(2026, 12, 2, 19, 59)) == date(2026, 12, 2)
    assert dayplan.target_day(datetime(2026, 12, 2, 18, 0), "17:30") == date(2026, 12, 3)


def test_save_again_keeps_ticks_on_unchanged_items(db):
    dayplan.save(db, DAY, [{"text": "A walk", "kind": "you"}, {"text": "Prep", "kind": "prep"}], "evening")
    dayplan.tick(db, DAY, 0, True)
    dayplan.save(db, DAY, [{"text": "A walk", "kind": "you"}, {"text": "Prep", "kind": "prep"}, {"text": "New", "kind": "other"}],
                 "morning")
    items = dayplan.get(db, DAY)["items"]
    assert items[0]["done"] is True and items[0]["done_by"] == "tap" and items[2]["done"] is False
