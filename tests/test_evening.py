"""The evening's words (Coach checks in, 2026-12-01): how today went, the push strings, the thanks line."""
from datetime import date, datetime

import pytest

from autoapply import coach, dayplan, evening
from autoapply.config import Settings
from autoapply.db import DB

DAY = date(2026, 12, 2)
BANNED = ("missed", "behind", "didn't", "did not", "streak", "!!")


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def settings(tmp_path):
    return Settings(root=tmp_path, raw={"data_dir": str(tmp_path / "data")}, profile={"first_name": "Alex"})


def _plan(db, n_done, n=4):
    items = [{"text": f"thing {i}", "kind": "other", "done": i < n_done, "done_by": "tap" if i < n_done else None}
             for i in range(n)]
    dayplan.save(db, DAY, items, "evening")


def test_how_today_all_done(db, settings):
    _plan(db, 4)
    assert evening.how_today(db, settings, DAY) == "You did all 4 you planned."


def test_how_today_some_done(db, settings):
    _plan(db, 2)
    assert evening.how_today(db, settings, DAY).endswith("You did 2 of the 4 you planned, and they count.")
    _plan(db, 1)
    assert evening.how_today(db, settings, DAY) == "thing 0: done. You did 1 of the 4 you planned, and it counts."


def test_how_today_names_up_to_two_done_items(db, settings):
    dayplan.save(db, DAY, [{"text": "Send Brightwater", "kind": "apply", "done": True, "done_by": "auto"},
                           {"text": "Message Sam Rivera", "kind": "reach", "done": True, "done_by": "tap"},
                           {"text": "Prep", "kind": "prep"}], "evening")
    line = evening.how_today(db, settings, DAY)
    assert line.startswith("Send Brightwater and Message Sam Rivera: done.") and "2 of the 3" in line


def test_how_today_quiet(db, settings):
    assert evening.how_today(db, settings, DAY) in evening.QUIET


def test_how_today_logged_activity_without_plan(db, settings):
    coach.add_contact(db, "Sam Rivera", company="Tidewater", how="Email", at=DAY.isoformat())
    coach.set_note(db, "ws:count_contacts", True)
    assert evening.how_today(db, settings, DAY) == "You logged 1 work-search activity today."


@pytest.mark.parametrize("done", [0, 1, 4])
def test_how_today_never_says_missed(db, settings, done):
    _plan(db, done)
    line = evening.how_today(db, settings, DAY).lower()
    assert not any(b in line for b in BANNED)


def test_push_strings_carry_no_names(db):
    dayplan.save(db, DAY, [{"text": "Send Fennel", "kind": "apply", "done": True, "done_by": "tap"},
                           {"text": "Message Sam Rivera", "kind": "reach", "person": "Sam Rivera", "done": True,
                            "done_by": "tap"}], "evening")
    s = evening.push_evening(db, DAY)
    assert s == "You did 2 things today. What's tomorrow?"
    assert "Fennel" not in s and "Sam" not in s
    assert evening.push_evening(db, date(2026, 12, 9)) == "A quiet day. That's allowed. What's one thing for tomorrow?"
    assert evening.push_morning_ask() == "What's today's plan? It takes a minute."


def test_thanks_rotates_and_has_a_rough_set():
    a, b = evening.thanks(date(2026, 12, 2), False), evening.thanks(date(2026, 12, 3), False)
    assert a in evening.THANKS and b in evening.THANKS and a != b
    assert evening.thanks(DAY, True) in evening.THANKS_ROUGH


def test_should_ask_respects_pause_and_existing_plan(db):
    on = {"coach_checks_in": True, "coach_paused_until": "", "evening_at": "20:00"}
    eve = datetime(2026, 12, 2, 20, 30)
    assert evening.should_ask(db, on, eve)
    assert not evening.should_ask(db, {**on, "coach_checks_in": False}, eve)
    assert not evening.should_ask(db, {**on, "coach_paused_until": "2026-12-05"}, eve)
    dayplan.save(db, date(2026, 12, 3), [{"text": "x", "kind": "other"}], "evening")
    assert not evening.should_ask(db, on, eve)
