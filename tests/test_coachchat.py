"""Chat with your coach (2026-12-13): off by default, on the person's own model, never sees their private text,
and never answers a crisis with a model."""
from datetime import date, timedelta

import pytest

from autoapply import benefits, coach, coachchat, dayplan
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.prefs import Prefs

TODAY = date(2026, 12, 16)


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def s(tmp_path):
    return Settings(root=tmp_path, profile={"first_name": "Alex"},
                    raw={"data_dir": str(tmp_path / "data"),
                         "work_search": {"label": "DUA", "weekly_minimum": 3, "claiming": True, "certify_day": "Sunday"}})


def test_context_never_holds_private_text(s, db):
    dayplan.save(db, TODAY, [{"text": "call mum MARKER-PLAN", "kind": "you"}], "evening")
    dayplan.set_mood(db, TODAY - timedelta(days=1), "rough")
    coach.set_note(db, "reflect:values", "MARKER-THINK")
    coach.add_contact(db, "Sam Lee", "Hooli", note_text="MARKER-CONTACT", at=TODAY.isoformat())
    db.add_event({"id": "e1", "job_id": None, "kind": "recruiter", "at": f"{TODAY.isoformat()} 09:00",
                  "sender": "Recruiter <r@x.com>", "subject": "Role", "body": "MARKER-EMAIL"})
    benefits.add_task(db, "Initial RESEA review", due=(TODAY + timedelta(days=2)).isoformat(), kind="resea")
    text = coachchat.context(db, s, TODAY)
    for m in ("MARKER-PLAN", "MARKER-THINK", "MARKER-CONTACT", "MARKER-EMAIL", "rough", "mum"):
        assert m not in text, m
    assert "Initial RESEA review" in text and "DUA" in text and "1 of 3" in text  # the recruiter email counts toward the week


def test_setting_saves_and_settings_shows_the_switch(s, db):
    from web_client import client
    c = client(s, db)
    assert Prefs(s.data_dir, s.raw).data["coach_chat"] is False
    html = c.get("/settings?tab=daily").text
    assert 'name="coach_chat"' in html and "never your check-ins" in html
    c.post("/settings", data={"chat_form": "1", "coach_chat": "1"})
    assert Prefs(s.data_dir, s.raw).data["coach_chat"] is True
