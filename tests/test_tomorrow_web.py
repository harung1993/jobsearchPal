"""The evening check-in page, the crisis card and the pause (Coach checks in, 2026-12-01)."""
import re
from datetime import date, datetime, timedelta

import pytest

from autoapply import dayplan
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.prefs import Prefs

BANNED = ("missed", "behind", "streak", "you didn't", "you are not alone")
CLOCK = (21, 0)  # the page's clock in these tests: 9 pm, the evening check-in


class _Clock(datetime):
    """datetime with a fixed now(): before 4 am the page plans today, so a real clock made CI fail after midnight."""
    @classmethod
    def now(cls, tz=None):
        return datetime.combine(date.today(), datetime.min.time()).replace(hour=CLOCK[0], minute=CLOCK[1])


@pytest.fixture(autouse=True)
def _fixed_clock(monkeypatch):
    from autoapply import web
    monkeypatch.setattr(web, "datetime", _Clock)


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def s(tmp_path):
    return Settings(root=tmp_path, profile={"first_name": "Alex"},
                    raw={"data_dir": str(tmp_path / "data"),
                         "work_search": {"label": "DUA", "weekly_minimum": 3, "claiming": True}})


def _client(s, db, **prefs):
    from web_client import client
    p = Prefs(s.data_dir)
    p.data.update({"coach_checks_in": True, "evening_at": "00:00", **prefs})  # 00:00: it's always evening in a test
    p.save()
    return client(s, db)


def _visible(html: str) -> str:
    return re.sub(r"<(style|script)\b.*?</\1>", "", html, flags=re.S)


def _job(db, company="Fennel", status="filled"):
    jid = f"greenhouse:{company.lower()}:1"
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": "Analytics Engineer", "location": "Remote",
                   "url": "https://x", "apply_url": "https://x", "description": "dbt"})
    db.update(jid, status=status)
    return jid


def _tomorrow():
    return dayplan.target_day(_Clock.now(), "00:00")


def test_tomorrow_page_shows_how_today_and_choices(s, db):
    _job(db)
    html = _visible(_client(s, db).get("/plan/tomorrow").text)
    assert "How was today?" in html and "Fennel" in html and "Ready to submit" in html
    assert "Save tomorrow&#39;s plan" in html or "Save tomorrow's plan" in html
    assert "See more roles that fit" in html


def test_save_plan_with_apply_choices(s, db):
    jid = _job(db)
    c = _client(s, db)
    r = c.post("/plan/tomorrow", data={"apply": [jid], "text": ["A walk", ""], "kind": ["you", "other"], "mood": "ok"},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/?planned_tomorrow=1")
    p = dayplan.get(db, _tomorrow())
    assert [(i["kind"], i["job_id"]) for i in p["items"]] == [("apply", jid), ("you", None)]
    today = dayplan.get(db, _tomorrow() - timedelta(days=1))
    assert today["mood"] == "ok"


def test_crisis_text_shows_card_and_still_saves(s, db):
    c = _client(s, db)
    r = c.post("/plan/tomorrow", data={"text": ["apply to Fennel, honestly I want to die"], "kind": ["other"]},
               follow_redirects=False)
    assert r.status_code == 200 and "Call 988" in r.text
    assert dayplan.get(db, _tomorrow())["items"][0]["text"].startswith("apply to Fennel")


def test_crisis_card_has_988_links_and_no_you_are_not_alone(s, db):
    r = _client(s, db).post("/plan/tomorrow", data={"text": ["I want to kill myself"], "kind": ["other"]})
    html = _visible(r.text)
    assert 'href="tel:988"' in html and 'href="sms:988"' in html and "call 911" in html
    assert "an app, not a person" in html and "Pause the coach for a week" in html
    assert "you are not alone" not in html.lower()


def test_weekly_plan_note_is_screened_too(s, db):
    from autoapply import stats
    r = _client(s, db).post("/plan/note", data={"week": stats.week_start(date.today()).isoformat(),
                                                 "text": "no reason to live"})
    assert r.status_code == 200 and "Call 988" in r.text


def test_mood_hidden_when_ask_mood_off(s, db):
    html = _visible(_client(s, db, ask_mood=False).get("/plan/tomorrow").text)
    assert "How was today?" not in html


def test_pause_and_resume_routes(s, db):
    c = _client(s, db)
    r = c.post("/coach/pause", data={"days": "7"}, follow_redirects=False)
    assert r.status_code == 303
    assert Prefs(s.data_dir).data["coach_paused_until"] == (date.today() + timedelta(days=7)).isoformat()
    c.post("/coach/resume", follow_redirects=False)
    assert Prefs(s.data_dir).data["coach_paused_until"] == ""


def test_settings_saves_evening_time_and_rejects_bad_time(s, db):
    c = _client(s, db)
    c.post("/settings", data={"checkin_form": "1", "coach_checks_in": "1", "evening_at": "21:30", "ask_mood": "1"})
    d = Prefs(s.data_dir).data
    assert d["coach_checks_in"] is True and d["evening_at"] == "21:30" and d["ask_mood"] is True
    c.post("/settings", data={"checkin_form": "1", "evening_at": "25:99"})
    d = Prefs(s.data_dir).data
    assert d["evening_at"] == "21:30" and d["coach_checks_in"] is False and d["ask_mood"] is False


def test_think_it_through_saves_and_screens(s, db):
    c = _client(s, db)
    assert "What happened?" in c.get("/think").text
    r = c.post("/think", data={"what": "Fernwood said no", "other": "they hired inside", "next": "send Fennel"},
               follow_redirects=False)
    assert r.status_code == 303
    r = c.post("/think", data={"what": "I want to end it all", "other": "", "next": ""})
    assert "Call 988" in r.text


def test_page_copy_has_no_banned_words(s, db):
    _job(db)
    html = _visible(_client(s, db).get("/plan/tomorrow").text).lower()
    assert not any(b in html for b in BANNED)


def test_daytime_page_plans_today_without_mood(s, db):
    html = _visible(_client(s, db, evening_at="23:59").get("/plan/tomorrow").text).replace("&#39;", "'")
    assert "Save today's plan" in html and "Save tomorrow's plan" not in html
    assert "How was today?" not in html


def test_existing_apply_choice_stays_checked(s, db):
    _job(db, "Fennel")
    acme = _job(db, "Acme", status="new")
    dayplan.save(db, _tomorrow(), [{"text": "Send Acme", "kind": "apply", "job_id": acme}], "evening")
    html = _client(s, db).get("/plan/tomorrow").text
    checked = re.findall(r'name="apply" value="([^"]+)" checked', html)
    assert checked == [acme]
