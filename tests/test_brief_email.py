"""The morning brief as a note from your coach (2026-12-02, Harun picked design B): calm, professional and positive.
Good news first, praise from what you did, one main button, short sections, any mail app (dark mode, plain text)."""
import re
from datetime import date, datetime, timedelta

import pytest

from autoapply import brief
from autoapply.db import DB

TODAY = date(2026, 12, 2)  # a Wednesday


def _job(db, n, company, title, status="filled", submitted_at=None):
    jid = f"greenhouse:{company.lower()}:{n}"
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": title, "location": "Remote",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update(jid, status=status, **({"submitted_at": submitted_at} if submitted_at else {}))
    return jid


@pytest.fixture
def db(tmp_path):
    d = DB(tmp_path / "t.db")
    _job(d, 1, "Pinecrest", "Staff Data Engineer")
    _job(d, 2, "Northwind", "Business Analyst")
    for i, co in enumerate(("Acme", "Bolt", "Cove")):
        _job(d, 10 + i, co, "Analyst", status="submitted", submitted_at=f"2026-12-0{1 if i else 1} 10:0{i}")
    d.add_event({"id": "m1", "job_id": None, "kind": "interview", "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "sender": "Jo <jo@harbor.example>", "subject": "Let's talk"})
    d.add_event({"id": "m2", "job_id": None, "kind": "rejected", "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "sender": "Brightline <no-reply@brightline.example>", "subject": "Your application"})
    return d


def _compose(db, **kw):
    return brief.compose(db, "http://srv:8787", today=TODAY, **kw)


def test_coach_layout_header_greeting_and_date(db):
    _, _, html = _compose(db)
    assert "jobsearchPal · Wednesday, Dec 2" in html
    assert re.search(r"border-top:\s*5px solid #0f6e66", html)


def test_one_main_button(db):
    _, _, html = _compose(db)
    assert html.count('data-role="primary"') == 1
    assert "Open today&#39;s roles" in html or "Open today's roles" in html


def test_main_button_is_the_dashboard_when_nothing_is_ready(tmp_path):
    d = DB(tmp_path / "e.db")
    _, _, html = brief.compose(d, "http://srv:8787", today=TODAY)
    assert html.count('data-role="primary"') == 1 and "Open the dashboard" in html


def test_praise_comes_from_what_you_did(db):
    _, text, html = _compose(db)
    assert "You&#39;ve sent 3 applications this week" in html or "You've sent 3 applications this week" in html
    assert "You've sent 3 applications this week" in text


def test_a_quiet_week_gets_kindness_not_a_zero(tmp_path):
    d = DB(tmp_path / "q.db")
    _, text, html = brief.compose(d, "http://srv:8787", today=TODAY)
    assert "sent 0" not in text and "0 applications" not in text
    assert "Starting a search is a lot" in text or "One step today is enough" in text


def test_good_news_before_anything_closed(db):
    _, text, html = _compose(db)
    assert html.index("Jo") < html.index("Brightline")
    assert "The closed ones need nothing from you" in html


def test_no_long_application_table(db):
    _, _, html = _compose(db)
    assert "<table" not in html.split("Ready for you")[1] or html.count("<tr") < 12
    assert "still in play" in html and "/" in html


def test_todo_shows_three_then_a_count(db, monkeypatch, tmp_path):
    from autoapply import nudges
    items = [{"title": f"Reply to person {i}", "about": "a", "why": "w", "key": f"k{i}", "kind": "reply"} for i in range(6)]
    monkeypatch.setattr(nudges, "compute", lambda *a, **k: items)
    _, _, html = brief.compose(db, "http://srv:8787", today=TODAY, data_dir=tmp_path)
    assert "Worth doing today" in html and html.count("Reply to person") == 3 and "and 3 more" in html


def test_any_mail_app(db):
    _, _, html = _compose(db)
    assert '<meta name="color-scheme" content="light dark">' in html
    assert "prefers-color-scheme: dark" in html
    assert html.lstrip().lower().startswith("<!doctype html>")


def test_words_follow_the_voice(db):
    _, text, html = _compose(db)
    for bad in ("streak", "behind", "dream job", "don't give up", "!!"):
        assert bad not in text.lower() and bad not in html.lower()


def test_user_text_is_escaped(tmp_path):
    d = DB(tmp_path / "x.db")
    _job(d, 1, "Acme <script>", "Staff AE <x>")
    _, _, html = brief.compose(d, "http://srv:8787", today=TODAY)
    assert "<script>" not in html and "Staff AE &lt;x&gt;" in html
