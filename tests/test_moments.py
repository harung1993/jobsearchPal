"""Coach moments (2026-12-13): the library of what the coach says first, and the engine that picks one a day."""
import re
import string
from datetime import date, timedelta

from autoapply import moments

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def _slots(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text or "") if f}


def _copy(e: dict) -> list[str]:
    a = e.get("action") or {}
    fb = a.get("fallback") or {}
    return [e.get("title", ""), e.get("body", ""), e.get("why", ""), a.get("label", ""), fb.get("label", "")]


def test_library_entries_are_well_formed():
    entries = moments.load()
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))
    for e in entries:
        assert e["kind"] in ("moment", "tip"), e["id"]
        assert e["trigger"] in (moments.TRIGGERS if e["kind"] == "moment" else moments.STAGES), e["id"]
        assert isinstance(e["priority"], int) and e["title"] and e["body"] and e["why"], e["id"]
        assert e["once"] in ("event", "day", "week"), e["id"]
        assert isinstance(e["approved"], bool), e["id"]
        for t in _copy(e):
            assert _slots(t) <= moments.SLOTS, (e["id"], _slots(t) - moments.SLOTS)


def test_approved_entries_have_a_fresh_source():
    for e in moments.load():
        if not e["approved"]:
            continue
        src = e["source"]
        assert src["name"] and str(src["url"]).startswith("https://"), e["id"]
        assert date.today() - src["checked"] <= timedelta(days=365), e["id"]


def test_no_emoji_and_one_exclamation_at_most():
    for e in moments.load():
        text = " ".join(_copy(e))
        assert not EMOJI.search(text), e["id"]
        assert text.count("!") <= 1, e["id"]


# ---- Task 2: what the coach notices -----------------------------------------------------------------------------

import pytest

from autoapply import benefits, coach
from autoapply.config import Settings
from autoapply.db import DB

WED = date(2026, 12, 16)  # weeks run Sunday 12-13 to Saturday 12-19


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def s(tmp_path):
    return Settings(root=tmp_path, profile={"first_name": "Alex"},
                    raw={"data_dir": str(tmp_path / "data"),
                         "work_search": {"label": "DUA", "weekly_minimum": 3, "claiming": True, "certify_day": "Sunday"}})


def _sent(db, jid, day, company="Hooli"):
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update(jid, status="submitted", submitted_at=f"{day.isoformat()} 10:00")


def test_quiet_days_counts_from_last_activity(s, db):
    _sent(db, "gh:a:1", WED - timedelta(days=4))
    assert moments.signals(db, s, WED)["quiet_days"] == 4
    coach.add_contact(db, "Sam Lee", "Hooli", at=(WED - timedelta(days=1)).isoformat())
    sig = moments.signals(db, s, WED)
    assert sig["quiet_days"] == 1 and sig["contact"] == "Sam"


def test_rejection_today_is_seen(s, db):
    _sent(db, "gh:a:1", WED - timedelta(days=9), company="Initech")
    db.add_event({"id": "e1", "job_id": "gh:a:1", "kind": "rejected", "at": f"{WED.isoformat()} 09:00",
                  "sender": "Initech <no@initech.com>", "subject": "Your application"})
    r = moments.signals(db, s, WED)["rejection"]
    assert r == {"id": "e1", "company": "Initech"}
    assert moments.signals(db, s, WED + timedelta(days=2))["rejection"] is None


def test_resea_within_three_days(s, db):
    benefits.add_task(db, "Initial RESEA review", due=(WED + timedelta(days=3)).isoformat(), kind="resea")
    assert moments.signals(db, s, WED)["resea"]["days"] == 3
    assert moments.signals(db, s, WED - timedelta(days=2))["resea"] is None


def test_signals_when_not_claiming(s, db):
    s.raw["work_search"]["claiming"] = False
    sig = moments.signals(db, s, WED)
    assert sig["ws"] is None and sig["applied"] == 0 and sig["search_week"] == 0
