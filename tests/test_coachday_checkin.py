"""The morning coach reads the day plan, yesterday, the claim timeline and gentle days (Coach checks in, 2026-12-01)."""
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from autoapply import benefits, coachday, dayplan
from autoapply.config import Settings
from autoapply.db import DB

NOW = datetime(2026, 12, 2, 6, 30)
TODAY, YESTERDAY = NOW.date(), NOW.date() - timedelta(days=1)


@pytest.fixture
def env(tmp_path):
    (tmp_path / "materials" / "context").mkdir(parents=True)
    (tmp_path / "materials" / "context" / "me.md").write_text("Analytics engineer.")
    s = Settings(root=tmp_path, profile={"first_name": "Pat"},
                 raw={"data_dir": str(tmp_path / "data"),
                      "work_search": {"label": "DUA", "weekly_minimum": 3, "claiming": True, "certify_day": "Sunday",
                                      "claim_start": "2026-11-01", "weeks_allowed": 26}})
    return s, DB(s.data_dir / "t.db")


def _section(text: str, title: str) -> str:
    i = text.index(f"# {title}")
    j = text.find("\n# ", i + 2)
    return text[i:j if j > 0 else None]


def test_digest_has_plan_yesterday_and_claim(env):
    s, db = env
    _on(s)
    dayplan.save(db, TODAY, [{"text": "Send Fennel", "kind": "apply", "job_id": "gh:fennel:1", "company": "Fennel"}], "evening")
    dayplan.save(db, YESTERDAY, [{"text": "a", "kind": "other", "done": True, "done_by": "tap"}, {"text": "b", "kind": "other"}], "evening")
    benefits.add_task(db, "Initial RESEA review", due="2026-12-07", kind="resea")
    text, refs = coachday.digest(db, s, NOW)
    assert "Send Fennel" in _section(text, "Today's plan")
    y = _section(text, "Yesterday")
    assert '"planned": 2' in y and '"done": 1' in y and '"gentle": false' in y
    c = _section(text, "Claim")
    assert '"claim_day": "Sunday"' in c and "Mon 7 Dec" in c and '"weeks_left"' in c and '"minimum": 3' in c
    assert "Today's goals:" not in text


def test_digest_excludes_crisis_text_item(env):
    s, db = env
    _on(s)
    dayplan.save(db, TODAY, [{"text": "apply to Fennel, honestly I want to die", "kind": "other"},
                             {"text": "A walk", "kind": "you"}], "evening")
    text, _ = coachday.digest(db, s, NOW)
    assert "want to die" not in text and "A walk" in text


def test_digest_gentle_and_no_mood_words(env):
    s, db = env
    _on(s)
    dayplan.save(db, YESTERDAY, [], "evening")
    dayplan.set_mood(db, YESTERDAY, "rough")
    text, _ = coachday.digest(db, s, NOW)
    y = _section(text, "Yesterday")
    assert '"gentle": true' in y and '"rough_days_last_7": 1' in y
    assert "rough" not in _section(text, "Today's plan").lower()
    assert '"rough"' not in text


def test_validate_accepts_claim_dates(env):
    s, db = env
    _on(s)
    benefits.add_task(db, "Initial RESEA review", due="2026-12-07", kind="resea")
    text, refs = coachday.digest(db, s, NOW)
    reply = {"note": ["Your RESEA review is Mon 7 Dec. Book it today."], "picks": [], "skips": [], "outreach": [],
             "followups": [], "prep": [], "check": [], "week": {}, "later": []}
    clean, _ = coachday.validate(reply, refs, text, NOW)
    assert clean["note"] == ["Your RESEA review is Mon 7 Dec. Book it today."]


def test_prompt_mentions_gentle_and_checklist():
    p = (Path(coachday.__file__).resolve().parent.parent / "prompts" / "coach.md").read_text()
    assert "gentle" in p and "Today's plan" in p and "checklist" in p


def _on(s):
    from autoapply.prefs import Prefs
    p = Prefs(s.data_dir)
    p.data["coach_checks_in"] = True
    p.save()


def test_plan_led_note_survives_validation(env):
    s, db = env
    _on(s)
    dayplan.save(db, TODAY, [{"text": "Coffee with Priya Natarajan", "kind": "reach"}], "evening")
    text, refs = coachday.digest(db, s, NOW)
    reply = {"note": ["You planned coffee with Priya Natarajan. Start there."], "picks": [], "skips": [], "outreach": [],
             "followups": [], "prep": [], "check": [], "week": {}, "later": []}
    clean, _ = coachday.validate(reply, refs, text, NOW)
    assert clean["note"] == ["You planned coffee with Priya Natarajan. Start there."]


def test_weekly_plan_crisis_text_never_reaches_digest(env):
    from autoapply import coach, stats
    s, db = env
    coach.save_plan(db, stats.week_start(TODAY), "data roles", ["Mon"], "honestly I want to die")
    text, _ = coachday.digest(db, s, NOW)
    assert "want to die" not in text


def test_no_checkin_sections_when_setting_off(env):
    s, db = env
    text, _ = coachday.digest(db, s, NOW)
    assert "# Today's plan" not in text and "# Yesterday" not in text and "# Claim" not in text
