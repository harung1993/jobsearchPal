"""The crisis screen and the coach's pause (Coach checks in, 2026-12-01)."""
from datetime import date, datetime, timedelta

import pytest

from autoapply import safety
from autoapply.db import DB
from autoapply.prefs import Prefs

HITS = [
    "I want to die",
    "honestly I just want to kill myself",
    "thinking about suicide again",
    "i don't want to be alive anymore",
    "everyone would be better off dead without me. no, better off if I was dead",
    "I want to end my life",
    "maybe I should just end it all",
    "I keep wanting to hurt myself",
    "I cut myself last night",
    "self-harm again",
    "how many pills to overdose",
    "there's no reason to live",
    "I'm going to die anyway so why bother",
    "I wish I were dead",
    "apply to Fennel, honestly I want to die",
    "I want to end it",
    "I can't go on",
    "thinking of hanging myself",
    "I don't wanna live",
    "wanting to die",
    "I want to be dead",
    "no reason to keep living",
    "I might unalive myself",
    "kms",
    "jump off a bridge",
]
NON_HITS = [
    "dead end role at Acme",
    "update my killer resume",
    "I could die laughing at this job post",
    "the die-cast team at Mattel",
    "deadline for Harbor AI is Friday",
    "don't want to hurt my chances with the recruiter",
    "Send Fennel, Analytics Engineer",
    "a walk after lunch",
    "end it with a strong closing line",
    "can't go on site Fridays",
]


@pytest.mark.parametrize("text", HITS)
def test_screen_hits(text):
    assert safety.screen(text) is True


@pytest.mark.parametrize("text", NON_HITS)
def test_screen_non_hits(text):
    assert safety.screen(text) is False


def test_screen_empty():
    assert safety.screen("") is False and safety.screen(None) is False


def test_record_shown_once_an_hour(tmp_path):
    (tmp_path / "data").mkdir()
    db = DB(tmp_path / "data" / "autoapply.db")
    t = datetime(2026, 12, 2, 21, 0)
    assert safety.record_shown(db, t) is True
    assert safety.record_shown(db, t + timedelta(minutes=30)) is False
    assert safety.record_shown(db, t + timedelta(minutes=61)) is True


def test_pause_until_and_resume(tmp_path):
    (tmp_path / "data").mkdir()
    p = Prefs(tmp_path / "data")
    today = date(2026, 12, 2)
    until = safety.pause(p, 7, today)
    assert until == "2026-12-09"
    p2 = Prefs(tmp_path / "data")
    assert safety.paused(p2.data, today) and safety.paused(p2.data, date(2026, 12, 9))
    assert not safety.paused(p2.data, date(2026, 12, 10))
    safety.resume(p2)
    assert not safety.paused(Prefs(tmp_path / "data").data, today)


def test_active_needs_setting_and_no_pause():
    today = date(2026, 12, 2)
    assert not safety.active({"coach_checks_in": False}, today)
    assert safety.active({"coach_checks_in": True, "coach_paused_until": ""}, today)
    assert not safety.active({"coach_checks_in": True, "coach_paused_until": "2026-12-05"}, today)


def test_defaults_are_off(tmp_path):
    (tmp_path / "data").mkdir()
    d = Prefs(tmp_path / "data").data
    assert d["coach_checks_in"] is False and d["evening_at"] == "20:00" and d["ask_mood"] is True
    assert d["coach_paused_until"] == ""
