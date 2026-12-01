"""The evening command and its schedule (Coach checks in, 2026-12-01)."""
import importlib.util
import json
from datetime import date, datetime
from pathlib import Path

import pytest

from autoapply import coach, dayplan, evening, goals, stats
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.prefs import Prefs

spec = importlib.util.spec_from_file_location("scheduler", Path(__file__).parent.parent / "scripts" / "scheduler.py")
sch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sch)

WED_EVE = datetime(2026, 12, 2, 20, 0)


@pytest.fixture
def s(tmp_path):
    (tmp_path / "data").mkdir()
    return Settings(root=tmp_path, raw={"data_dir": str(tmp_path / "data")}, profile={"first_name": "Alex"})


@pytest.fixture
def db(s):
    return DB(s.data_dir / "autoapply.db")


def _on(s, **kw):
    p = Prefs(s.data_dir)
    p.data.update({"coach_checks_in": True, **kw})
    p.save()


def test_evening_settings_off_when_setting_off(tmp_path):
    (tmp_path / "data").mkdir()
    assert sch.evening_settings(tmp_path) is None
    (tmp_path / "data" / "settings.json").write_text(json.dumps({"coach_checks_in": True, "evening_at": "21:15"}))
    assert sch.evening_settings(tmp_path) == "21:15"
    (tmp_path / "data" / "settings.json").write_text(json.dumps({"coach_checks_in": True, "evening_at": "nope"}))
    assert sch.evening_settings(tmp_path) == "20:00"


def test_next_job_picks_the_sooner_of_daily_and_evening():
    now = datetime(2026, 12, 2, 12, 0)
    assert sch.next_job(now, "06:30", {1, 2, 3, 4, 5}, "20:00") == (datetime(2026, 12, 2, 20, 0), "evening")
    assert sch.next_job(datetime(2026, 12, 2, 21, 0), "06:30", {1, 2, 3, 4, 5}, "20:00") == (datetime(2026, 12, 3, 6, 30), "daily")
    assert sch.next_job(now, "06:30", {1, 2, 3, 4, 5}, None) == (datetime(2026, 12, 3, 6, 30), "daily")


def test_evening_days_are_the_night_before_run_days(db):
    fri_eve, sun_eve = datetime(2026, 12, 4, 20, 0), datetime(2026, 12, 6, 20, 0)
    assert not evening.asks_tonight(db, fri_eve, {1, 2, 3, 4, 5})   # Saturday is not a run day
    assert evening.asks_tonight(db, sun_eve, {1, 2, 3, 4, 5})       # Monday is
    week = stats.week_start(date(2026, 12, 7))
    goals.save_week(db, week, {"apps": 4, "reach": 0, "prep": 0, "learn": 0}, ["Tue", "Thu"], "", "", week)
    assert not evening.asks_tonight(db, sun_eve, {1, 2, 3, 4, 5})   # the weekly plan's days win: Monday isn't one


def test_evening_cli_paused_sends_nothing(s, db):
    _on(s, coach_paused_until="2026-12-09")
    sent = []
    out = evening.run(db, s, push=True, now=WED_EVE, send=sent.append, sync=lambda: None, topic="t")
    assert out == "paused" and sent == []


def test_evening_cli_sends_counts_only_push(s, db):
    _on(s)
    dayplan.save(db, date(2026, 12, 2), [{"text": "Send Fennel", "kind": "apply", "done": True, "done_by": "tap"}], "evening")
    sent, synced = [], []
    out = evening.run(db, s, push=True, now=WED_EVE, send=sent.append, sync=lambda: synced.append(1), topic="t")
    assert synced == [1] and sent == ["You did 1 thing today. What's tomorrow?"] and out == "sent"


def test_evening_cli_no_push_when_plan_exists(s, db):
    _on(s)
    dayplan.save(db, date(2026, 12, 3), [{"text": "x", "kind": "other"}], "evening")
    sent = []
    assert evening.run(db, s, push=True, now=WED_EVE, send=sent.append, sync=lambda: None, topic="t") == "planned"
    assert sent == []


def test_coach_paused_exit_code(s, db):
    _on(s, coach_paused_until="2099-01-01")
    assert evening.paused_now(s) is True
    _on(s, coach_paused_until="")
    assert evening.paused_now(s) is False


def test_wait_stops_when_the_evening_time_changes(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "settings.json").write_text(json.dumps({"coach_checks_in": True, "evening_at": "20:00"}))
    t, kind = sch.next_job(datetime(2026, 12, 2, 12, 0), "06:30", {1, 2, 3, 4, 5}, sch.evening_settings(tmp_path))
    assert not sch.plan_changed(tmp_path, datetime(2026, 12, 2, 12, 5), "06:30", {1, 2, 3, 4, 5}, t, kind)
    (tmp_path / "data" / "settings.json").write_text(json.dumps({"coach_checks_in": True, "evening_at": "18:00"}))
    assert sch.plan_changed(tmp_path, datetime(2026, 12, 2, 12, 5), "06:30", {1, 2, 3, 4, 5}, t, kind)
