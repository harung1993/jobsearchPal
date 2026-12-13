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


# ---- Task 3: one moment a day ------------------------------------------------------------------------------------

def _entry(id_, trigger, priority, **kw):
    e = {"id": id_, "kind": "moment", "trigger": trigger, "priority": priority, "once": "event", "approved": True,
         "title": kw.pop("title", f"{id_} title"), "body": kw.pop("body", "Body."), "why": "Why.",
         "action": kw.pop("action", {"label": "Go", "href": "/"}),
         "source": {"name": "S", "url": "https://example.org", "checked": date.today()}}
    e.update(kw)
    return e


@pytest.fixture
def fake_triggers(monkeypatch):
    t = {"always": lambda sig: "x", "never": lambda sig: None, "daily": lambda sig: sig["today"].isoformat()}
    monkeypatch.setattr(moments, "TRIGGERS", t)
    return t


def test_highest_priority_wins_and_seen_never_repeats(s, db, fake_triggers):
    es = [_entry("low", "always", 10), _entry("high", "always", 90), _entry("off", "never", 99)]
    m = moments.today(db, s, WED, entries=es)
    assert m["id"] == "high" and m["key"] == "moment:high:x" and m["fresh"]
    assert moments.unseen(db, s, WED, entries=es)["id"] == "high"
    moments.seen(db, m["key"], WED)
    again = moments.today(db, s, WED, entries=es)          # one a day: the seen one stays in the drawer today
    assert again["id"] == "high" and not again["fresh"] and moments.unseen(db, s, WED, entries=es) is None
    nxt = WED + timedelta(days=1)
    assert moments.unseen(db, s, nxt, entries=es)["id"] == "low"   # the next one waits for tomorrow
    moments.seen(db, "moment:low:x", nxt)
    assert moments.unseen(db, s, nxt + timedelta(days=1), entries=es) is None


def test_missing_slot_uses_fallback_or_skips(s, db, fake_triggers):
    a = {"label": "Message {contact}", "href": "/dua?tab=people", "fallback": {"label": "Find one role", "href": "/roles"}}
    m = moments.today(db, s, WED, entries=[_entry("q", "always", 10, action=a)])
    assert m["action"] == {"label": "Find one role", "href": "/roles"}
    bare = _entry("q2", "always", 10, body="Write to {contact} today.")
    assert moments.today(db, s, WED, entries=[bare]) is None


def test_paused_coach_has_no_moment(s, db, fake_triggers):
    from autoapply.prefs import Prefs
    p = Prefs(s.data_dir, s.raw)
    p.data["coach_paused_until"] = (WED + timedelta(days=3)).isoformat()
    p.save()
    assert moments.today(db, s, WED, entries=[_entry("a", "always", 10)]) is None


def test_unapproved_entries_never_show_by_default(s, db, fake_triggers):
    es = [_entry("a", "always", 10, approved=False)]
    assert moments.today(db, s, WED, entries=es) is None
    assert moments.today(db, s, WED, entries=es, approved_only=False)["id"] == "a"


def test_older_event_moments_dont_pile_up(s, db, fake_triggers):
    es = [_entry("d", "daily", 10)]
    moments.seen(db, moments.today(db, s, WED, entries=es)["key"], WED)
    assert moments.today(db, s, WED + timedelta(days=1), entries=es)["key"] == f"moment:d:{(WED + timedelta(days=1)).isoformat()}"


# ---- Task 4: the work-search week -------------------------------------------------------------------------------

SUN = date(2026, 12, 13)


def _ws_entries():
    return [e for e in moments.load() if e["trigger"].startswith(("ws_", "resea_"))]


def _pick(db, s, day):
    return moments.today(db, s, day, entries=_ws_entries(), approved_only=False)


def test_week_start_on_monday(s, db):
    s.raw["work_search"]["certify_day"] = "Thursday"
    m = _pick(db, s, SUN + timedelta(days=1))
    assert m["id"] == "ws-week-start" and "3" in m["body"]


def test_claim_day_beats_week_start(s, db):
    assert _pick(db, s, SUN)["id"] == "ws-claim-day"


def test_midweek_only_when_behind(s, db):
    s.raw["work_search"]["certify_day"] = ""
    _sent(db, "gh:a:1", SUN + timedelta(days=1))
    m = _pick(db, s, WED)
    assert m["id"] == "ws-midweek" and m["title"] == "Midweek: 1 of 3 so far." and m["action"]["href"] == "#log"
    for i in (2, 3):
        _sent(db, f"gh:a:{i}", SUN + timedelta(days=2))
    assert _pick(db, s, WED)["id"] == "ws-covered"


def test_friday_ask(s, db):
    s.raw["work_search"]["certify_day"] = ""
    m = _pick(db, s, SUN + timedelta(days=5))
    assert m["id"] == "ws-friday" and m["title"] == "3 more this week covers it."


def test_covered_shows_once(s, db):
    s.raw["work_search"]["certify_day"] = ""
    for i in (1, 2, 3):
        _sent(db, f"gh:c:{i}", SUN + timedelta(days=1))
    m = _pick(db, s, WED)
    assert m["id"] == "ws-covered"
    moments.seen(db, m["key"], WED)
    assert moments.unseen(db, s, SUN + timedelta(days=5), entries=_ws_entries(), approved_only=False) is None


def test_resea_three_days_then_the_day_before(s, db):
    s.raw["work_search"]["certify_day"] = ""
    due = WED + timedelta(days=3)
    benefits.add_task(db, "Initial RESEA review", due=due.isoformat(), kind="resea")
    first = _pick(db, s, WED)
    assert first["title"] == "Initial RESEA review: Sat Dec 19."
    moments.seen(db, first["key"], WED)
    assert moments.unseen(db, s, WED + timedelta(days=1), entries=_ws_entries(), approved_only=False)["id"] != "resea-soon"
    assert moments.unseen(db, s, due - timedelta(days=1), entries=_ws_entries(), approved_only=False)["id"] == "resea-soon"


def test_not_claiming_or_floor_zero_has_no_work_search_moment(s, db):
    s.raw["work_search"]["weekly_minimum"] = 0
    assert _pick(db, s, WED) is None
    s.raw["work_search"].update(weekly_minimum=3, claiming=False)
    assert _pick(db, s, WED) is None


# ---- Task 6: mentor moments and the midweek push line -----------------------------------------------------------

def _mentor():
    return [e for e in moments.load() if not e["trigger"].startswith(("ws_", "resea_")) and e["kind"] == "moment"]


def _calm(s):
    s.raw["work_search"]["claiming"] = False  # keep the work-search week out of these


def test_mentor_triggers_fire(s, db):
    _calm(s)
    _sent(db, "gh:a:1", WED - timedelta(days=5), company="Initech")
    pick = lambda day: moments.today(db, s, day, entries=_mentor(), approved_only=False)  # noqa: E731
    assert pick(WED)["id"] == "quiet-days"
    db.add_event({"id": "r1", "job_id": "gh:a:1", "kind": "rejected", "at": f"{WED.isoformat()} 09:00",
                  "sender": "Initech <no@initech.com>", "subject": "Update"})
    m = pick(WED)
    assert m["id"] == "rejection" and "Initech" in m["title"]


def test_long_search_week_and_first_reply(s, db):
    _calm(s)
    start = WED - timedelta(weeks=7)
    _sent(db, "gh:a:1", start)
    for i in range(2, 9):
        _sent(db, f"gh:a:{i}", WED - timedelta(days=i % 3))
    assert moments.signals(db, s, WED)["search_week"] == 8
    assert moments.today(db, s, WED, entries=_mentor(), approved_only=False)["id"] == "long-search"
    db.add_event({"id": "f1", "job_id": "gh:a:2", "kind": "recruiter", "at": f"{WED.isoformat()} 08:00",
                  "sender": "Hooli <hr@hooli.com>", "subject": "Hello"})
    assert moments.today(db, s, WED, entries=_mentor(), approved_only=False)["id"] == "first-reply"


def test_push_line_counts_only_midweek(s, db, monkeypatch):
    from autoapply.prefs import Prefs
    p = Prefs(s.data_dir, s.raw)
    p.data["coach_checks_in"] = True
    p.save()
    s.raw["work_search"]["certify_day"] = ""
    _sent(db, "gh:a:1", SUN + timedelta(days=1), company="Initech")
    entries = [{**e, "approved": True} for e in _ws_entries()]
    monkeypatch.setattr(moments, "load", lambda path=None: entries)
    line = moments.push_line(db, s, WED)
    assert line == "Work search: 1 of 3 this week."
    assert moments.push_line(db, s, SUN + timedelta(days=1)) == ""   # not midweek or Friday: nothing new to push
    p.data["coach_checks_in"] = False
    p.save()
    assert moments.push_line(db, s, WED) == ""


def test_each_moment_names_its_own_company(s, db):
    """Antigravity review (2026-12-13): a no from Initech yesterday must not name Initech in today's interview line."""
    s.raw["work_search"]["claiming"] = False
    _sent(db, "gh:i:1", WED - timedelta(days=9), company="Initech")
    _sent(db, "gh:h:1", WED - timedelta(days=9), company="Hooli")
    db.add_event({"id": "r1", "job_id": "gh:i:1", "kind": "rejected", "at": f"{(WED - timedelta(days=1)).isoformat()} 09:00",
                  "sender": "Initech <no@i.com>", "subject": "Update"})
    db.add_event({"id": "i1", "job_id": "gh:h:1", "kind": "interview", "at": f"{WED.isoformat()} 09:00",
                  "sender": "Hooli <hr@h.com>", "subject": "Interview"})
    sig = moments.signals(db, s, WED)
    iv = [e for e in moments.load() if e["id"] == "interview-invite"][0]
    assert moments.render(iv, sig, "x")["title"] == "An interview with Hooli."
    assert sig["first_reply"] is None or sig["first_reply"]["company"] == "Hooli"   # a no is never a 'first reply'
# ---- Task 8: tip for today ---------------------------------------------------------------------------------------

def _tip(id_, stage):
    return {"id": id_, "kind": "tip", "trigger": stage, "priority": 0, "once": "day", "approved": True,
            "title": f"{id_} tip", "body": "Body.", "why": "Why.",
            "source": {"name": "S", "url": "https://example.org", "checked": date.today()}}


def test_stage_order():
    base = {"interview": None, "ws": None, "quiet_days": 0, "search_week": 1, "applied": 2, "today": WED}
    assert moments.stage(base) == ["early", "any"]
    assert moments.stage({**base, "interview": {"job_id": "x", "company": "Hooli"}})[0] == "interview_soon"
    assert moments.stage({**base, "applied": 30, "search_week": 9}) == ["long_search", "no_interviews_yet", "any"]
    assert moments.stage({**base, "quiet_days": 5})[0] == "quiet_week"


def test_same_tip_all_day_and_rotates_tomorrow(s, db):
    tips = [_tip("a", "any"), _tip("b", "any"), _tip("c", "early")]
    t1 = moments.tip_for_today(db, s, WED, entries=tips)
    assert t1 == moments.tip_for_today(db, s, WED, entries=tips)
    assert t1["id"] == "c"                                       # no record yet: 'early' is the most specific match
    _sent(db, "gh:a:1", WED)
    for i in range(2, 31):
        _sent(db, f"gh:a:{i}", WED - timedelta(weeks=10))
    ids = {moments.tip_for_today(db, s, WED + timedelta(days=d), entries=tips)["id"] for d in range(4)}
    assert ids == {"a", "b"}                                     # 'any' tips rotate by day


def test_no_approved_tips_no_block(s, db):
    assert moments.tip_for_today(db, s, WED, entries=[{**_tip("a", "any"), "approved": False}]) is None


# ---- Interview practice invites (2026-12-13) ---------------------------------------------------------------------

def test_practice_weekly_fires_after_three_applications_and_not_after_practice(s, db):
    from autoapply import practice
    s.raw["work_search"]["claiming"] = False
    entries = [e for e in moments.load() if e["id"] == "practice-weekly"]
    for i in (1, 2):
        _sent(db, f"gh:p:{i}", SUN + timedelta(days=1))
    assert moments.today(db, s, WED, entries=entries, approved_only=False) is None
    _sent(db, "gh:p:3", SUN + timedelta(days=2))
    m = moments.today(db, s, WED, entries=entries, approved_only=False)
    assert m["id"] == "practice-weekly" and "3 applications" in m["title"] and m["action"]["href"] == "/practice"
    practice.log(db, WED - timedelta(days=2), ["x"], 10)
    assert moments.today(db, s, WED, entries=entries, approved_only=False) is None


def test_interview_invite_links_to_practice_for_that_job(s, db):
    s.raw["work_search"]["claiming"] = False
    _sent(db, "gh:h:1", WED - timedelta(days=9), company="Hooli")
    db.add_event({"id": "i1", "job_id": "gh:h:1", "kind": "interview", "at": f"{WED.isoformat()} 09:00",
                  "sender": "Hooli <hr@h.com>", "subject": "Interview"})
    iv = [e for e in moments.load() if e["id"] == "interview-invite"]
    m = moments.today(db, s, WED, entries=iv, approved_only=False)
    assert m["action"] == {"label": "Practise for it", "href": "/practice?for=gh%3Ah%3A1"}
