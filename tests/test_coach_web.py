"""The coach on the dashboard: outreach the person sends themselves, sent detection, undo a skip, the card, the brief."""
import json
from datetime import datetime

import pytest

from autoapply import coach, coachday
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.prefs import Prefs

NOW = datetime(2026, 11, 21, 6, 30)


@pytest.fixture
def env(tmp_path):
    (tmp_path / "materials" / "context").mkdir(parents=True)
    s = Settings(root=tmp_path, raw={"data_dir": str(tmp_path / "data")}, profile={"first_name": "Pat"})
    db = DB(s.data_dir / "autoapply.db")
    coachday.ensure(db)
    db.upsert_job({"id": "gh:render:1", "ats": "greenhouse", "company": "Render", "title": "Senior Analytics Engineer",
                   "location": "Remote", "url": "u", "apply_url": "u", "description": ""})
    return s, db


def _outreach(db, person="Dana Wu", email="", day="2026-11-21", kind="hiring_team", job="gh:render:1", state="suggested"):
    key = coachday.outreach_key(person, kind, job)
    db.conn.execute("insert into outreach (key, day, person, email, company, job_id, kind, why, draft_path, state) "
                    "values (?, ?, ?, ?, 'Render', ?, ?, 'Dana Wu leads the team', '', ?)", (key, day, person, email, job, kind, state))
    db.conn.commit()
    return key


def _state(db, key):
    return db.conn.execute("select state from outreach where key = ?", (key,)).fetchone()[0]


def _client(s, db):
    from web_client import client
    return client(s, db)


def test_sent_detected_from_mail(env):
    s, db = env
    k1 = _outreach(db, email="dana@render.com")
    k2 = _outreach(db, person="Sam Lee", email="sam@hooli.com", kind="check_in", job=None)
    db.add_sent("<s1>", "2026-11-21 09:00", ["dana@render.com"], "Hello", "")
    db.add_sent("<s0>", "2026-11-19 09:00", ["sam@hooli.com"], "Old", "")  # before the suggestion: doesn't count
    assert coachday.mark_sent_from_mail(db) == 1
    assert _state(db, k1) == "sent" and _state(db, k2) == "suggested"


def test_set_state_records_change(env):
    s, db = env
    k = _outreach(db)
    coachday.set_state(db, k, "not_now")
    row = db.conn.execute("select state, changed from outreach where key = ?", (k,)).fetchone()
    assert row[0] == "not_now" and row[1]
    with pytest.raises(ValueError):
        coachday.set_state(db, k, "teleported")


def test_dismiss_post(env):
    s, db = env
    k = _outreach(db)
    r = _client(s, db).post(f"/outreach/{k}", data={"action": "dismiss"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("#coach")
    assert _state(db, k) == "dismissed"
    assert k in coachday.dismissed_keys(db)


def test_save_email_fills_compose(env, monkeypatch):
    s, db = env
    monkeypatch.setenv("EMAIL_PROVIDER", "gmail")
    k = _outreach(db)
    path = s.data_dir / "drafts" / f"{k}.md"
    db.conn.execute("update outreach set draft_path = ? where key = ?", (str(path), k))
    db.conn.commit()
    c = _client(s, db)
    c.post(f"/outreach/{k}", data={"action": "save", "email": "dana@render.com", "link": "https://example.org/dana",
                                    "draft": "Hi Dana,\n\nHello.\n\nPat"}, follow_redirects=False)
    assert path.read_text().startswith("Hi Dana")
    row = dict(db.conn.execute("select * from outreach where key = ?", (k,)).fetchone())
    assert row["email"] == "dana@render.com"
    assert any(x["email"] == "dana@render.com" for x in coach.contacts(db))
    url = coachday.compose_url(row, path.read_text(), gmail=True)
    assert url.startswith("https://mail.google.com/mail/?view=cm") and "dana%40render.com" in url and "Hi%20Dana" in url


def test_mailto_for_non_gmail(env):
    s, db = env
    row = {"email": "", "person": "Dana Wu", "company": "Render", "job_id": "gh:render:1", "role": "Senior Analytics Engineer"}
    url = coachday.compose_url(row, "Hi Dana", gmail=False, first_name="Pat")
    assert url.startswith("mailto:?subject=") and "Senior%20Analytics%20Engineer%20at%20Render" in url
    url = coachday.compose_url({**row, "job_id": None, "role": ""}, "Hi", gmail=False, first_name="Pat")
    assert "Hello%20from%20Pat" in url


def test_undo_skip_only_for_coach_skips(env):
    s, db = env
    db.update("gh:render:1", status="skipped", error="coach: Not a close fit")
    db.upsert_job({"id": "gh:hooli:1", "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update("gh:hooli:1", status="skipped", error="already applied")
    c = _client(s, db)
    c.post("/coach/undo-skip/gh:render:1", follow_redirects=False)
    c.post("/coach/undo-skip/gh:hooli:1", follow_redirects=False)
    assert db.get("gh:render:1")["status"] == "new" and not db.get("gh:render:1")["error"]
    assert db.get("gh:hooli:1")["status"] == "skipped"


def test_contacts_form_takes_email(env):
    s, db = env
    _client(s, db).post("/contacts", data={"action": "add", "name": "Ann Bo", "company": "Acme", "how": "Email",
                                            "email": "ann@acme.com", "link": "https://example.org/ann"}, follow_redirects=False)
    assert any(x["name"] == "Ann Bo" and x["email"] == "ann@acme.com" for x in coach.contacts(db))


def test_not_now_hides_three_days(env):
    from datetime import date, timedelta
    s, db = env
    today = date.today()
    k = _outreach(db, day=today.isoformat())
    assert [r["key"] for r in coachday.rows(db, s, today)] == [k]
    coachday.set_state(db, k, "not_now")
    assert coachday.rows(db, s, today) == []
    db.conn.execute("update outreach set changed = ? where key = ?",
                    ((datetime.now() - timedelta(days=4)).strftime("%Y-%m-%d %H:%M"), k))
    db.conn.commit()
    assert [r["key"] for r in coachday.rows(db, s, today)] == [k]


# ---- Task 9: the card, the to-do order, the brief, the setting ----------------------------------

def _coach_row(db, day=None):
    from datetime import date
    day = day or date.today()
    db.conn.execute("insert into coach_day (day, json) values (?, ?)", (day.isoformat(), json.dumps({
        "note": ["Priya Rao wrote back on Thu 12 Nov. Reply to her first.", "Your screens were analytics roles."],
        "picks": [{"id": "gh:render:1", "why": "Close to your Scribd screen", "angle": "your dbt work"}],
        "skips": [{"id": "gh:hooli:9", "reason": "On-site in New York", "company": "Hooli", "title": "Data Engineer"}],
        "outreach": [], "followups": ["b", "a"], "prep": [{"job": "gh:render:1", "items": ["Your dbt migration story"]}],
        "check": ["Render lists Remote; confirm the time zone."]})))
    db.conn.commit()


def test_card_renders_note_people_and_undo(env):
    from datetime import date
    s, db = env
    _coach_row(db)
    db.upsert_job({"id": "gh:hooli:9", "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update("gh:hooli:9", status="skipped", error="coach: On-site in New York")
    _outreach(db, day=date.today().isoformat())
    html = _client(s, db).get("/").text
    assert 'id="coach"' in html
    assert "Priya Rao wrote back on Thu 12 Nov." in html
    assert "Dana Wu" in html and ">Send<" in html and "add their address" in html
    assert 'action="/coach/undo-skip/gh%3Ahooli%3A9"' in html
    _client(s, db).post("/coach/undo-skip/gh%3Ahooli%3A9", follow_redirects=False)
    assert db.get("gh:hooli:9")["status"] == "new"
    assert "Your dbt migration story" in html and "confirm the time zone" in html
    assert html.count("yc-btn primary") == 1


def test_no_card_without_row(env):
    s, db = env
    html = _client(s, db).get("/").text
    assert 'class="card coach-empty"' in html and 'class="yc-sec"' not in html


def test_todo_ordered_by_followups():
    todo = [{"key": "a"}, {"key": "c"}, {"key": "b"}]
    assert [n["key"] for n in coachday.order_todo(todo, ["b", "a"])] == ["b", "a", "c"]
    assert coachday.order_todo(todo, []) == todo


def test_brief_opens_with_coach_note(env):
    from datetime import date
    from autoapply import brief
    s, db = env
    _coach_row(db)
    subject, text, html = brief.compose(db, "http://x", today=date.today(), data_dir=s.data_dir, settings=s)
    assert "Priya Rao wrote back on Thu 12 Nov." in text
    assert text.index("Priya Rao wrote back") < text.index("READY FOR YOU")
    assert "Priya Rao wrote back" in html


def test_settings_toggle_saves(env):
    s, db = env
    c = _client(s, db)
    c.post("/settings", data={"coach_form": "1", "coach": "1", "coach_model": "opus", "drafts_model": "haiku"}, follow_redirects=False)
    p = Prefs(s.data_dir, s.raw)
    assert p.data["coach"] is True and p.data["coach_model"] == "opus" and p.data["drafts_model"] == "haiku"
    c.post("/settings", data={"coach_form": "1", "coach_model": "nope"}, follow_redirects=False)
    p = Prefs(s.data_dir, s.raw)
    assert p.data["coach"] is False and p.data["coach_model"] == "opus"



# ---- Task 13, then Today (2026-12-07): the coach lives on Today --------------------------------------

def test_old_coach_and_plan_links_land_on_today(env):
    """Your coach and Your week moved onto Today (2026-12-07); bookmarks and the morning email still land."""
    s, db = env
    c = _client(s, db)
    r = c.get("/plan?planned=1", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?planned=1#plan"
    r = c.get("/coach", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/#coach"


def test_today_shows_note_today_and_later(env):
    from datetime import date
    s, db = env
    _coach_row(db)
    row = json.loads(db.conn.execute("select json from coach_day").fetchone()[0])
    row["later"] = [{"day": "Wed", "text": "Thank Priya Rao after your screen."}]
    db.conn.execute("update coach_day set json = ?", (json.dumps(row),))
    db.conn.commit()
    _outreach(db, day=date.today().isoformat())
    html = _client(s, db).get("/").text
    assert "This week&#39;s shift" in html or "This week's shift" in html  # the coach's note sits in the greeting
    assert html.index("Priya Rao wrote back") < html.index(">Where to aim<") < html.index(">Getting ready<")
    assert "Thank Priya Rao after your screen." in html and "Dana Wu" in html
    assert "Your coach</span>" not in html and 'href="/coach"' not in html  # no separate page in the nav


def test_coach_page_offers_suggested_week_when_no_plan(env):
    s, db = env
    _coach_row(db)
    row = json.loads(db.conn.execute("select json from coach_day").fetchone()[0])
    row["week"] = {"apps": 4, "reach": 120, "prep": 60, "learn": 0, "why": "Your screens came after reaching people."}
    db.conn.execute("update coach_day set json = ?", (json.dumps(row),))
    db.conn.commit()
    html = _client(s, db).get("/").text
    assert "Here's a week that fits your search" in html and "Your screens came after reaching people." in html
    import re
    assert re.search(r'name="apps"[^>]*value="4"', html)
    assert "Use this plan" in html


def test_today_carries_the_coach(env):
    s, db = env
    _coach_row(db)
    html = _client(s, db).get("/").text
    assert 'id="coach"' in html and 'data-guide="coach"' in html
    assert "Priya Rao wrote back on Thu 12 Nov." in html


# ---- Task 15: direction A ------------------------------------------------------------------------

def _row_with(db, **extra):
    _coach_row(db)
    row = json.loads(db.conn.execute("select json from coach_day").fetchone()[0])
    row.update(extra)
    db.conn.execute("update coach_day set json = ?", (json.dumps(row),))
    db.conn.commit()


def test_page_order_is_note_today_later_more(env):
    from datetime import date
    s, db = env
    _row_with(db, later=[{"day": "Sat", "text": "Check in with Render."}])
    _outreach(db, day=date.today().isoformat())
    html = _client(s, db).get("/").text
    marks = ['class="tiles"', 'class="shift"', ">Where to aim<", ">People who can help<", ">Getting ready<", ">Worth checking", ">Your plan for the week"]
    at = [html.index(m) for m in marks]
    assert at == sorted(at), dict(zip(marks, at))


def test_one_filled_button_in_today(env):
    from datetime import date
    s, db = env
    _coach_row(db)
    _outreach(db, day=date.today().isoformat())
    html = _client(s, db).get("/").text
    body = html[html.index(">Where to aim<"):html.index(">Worth checking")]
    assert body.count("yc-btn primary") == 1 and body.count("yc-btn") >= 2


def test_more_menu_holds_person_actions(env):
    from datetime import date
    s, db = env
    _coach_row(db)
    k = _outreach(db, day=date.today().isoformat())
    html = _client(s, db).get("/").text
    menu = html[html.index('aria-label="More for Dana Wu"'):]
    menu = menu[:menu.index("</details>")]
    for v in ("sent", "not_now", "dismiss"):
        assert f'value="{v}"' in menu
    assert f'action="/outreach/{k}"' in menu


def test_plan_disclosure_stays_folded_for_suggested_week(env):
    """On Today the week's editor stays put away (a sheet since 2026-12-13); its line says a suggested week is waiting."""
    s, db = env
    _row_with(db, week={"apps": 4, "reach": 120, "prep": 0, "learn": 0, "why": "Keep the pace."})
    c = _client(s, db)
    html = c.get("/").text
    tag = html[html.index('id="plan"'):]
    assert not tag[:tag.index(">")].endswith("open")
    assert "Your coach suggested a week." in c.get("/ask/week").text  # the week lives in Ask since 2026-12-13


def test_planner_opens_in_a_sheet(env):
    """Plan it, Change and the weekly question open the planner in a side sheet (Harun 2026-12-13), never a page jump;
    the sheet holds the form once, so its ids stay unique."""
    s, db = env
    _row_with(db, week={"apps": 4, "reach": 120, "prep": 0, "learn": 0, "why": "Keep the pace."})
    html = _client(s, db).get("/").text
    sheet = html[html.index('id="plan"'):]
    sheet = sheet[:sheet.index("</dialog>")]
    assert 'action="/plan"' in sheet and "Use this plan" in sheet
    assert html.count('id="plan-h"') == 1
    assert 'data-open="plan"' in html and "document.getElementById('plan').open=true" not in html


def test_week_numbers_in_the_greeting(env):
    s, db = env
    _coach_row(db)
    html = _client(s, db).get("/").text
    tiles = html[html.index('class="tiles"'):]
    tiles = tiles[:tiles.index("</dl>")]
    assert "sent</dt>" in tiles and "this week</dt>" in tiles


def test_each_week_tile_opens_what_it_counts(env):
    """The greeting's tiles are links (2026-12-13): applications to Applied, replies to the inbox's replies, and with no
    interview yet the interviews tile goes to the replies too."""
    s, db = env
    _coach_row(db)
    html = _client(s, db).get("/").text
    tiles = html[html.index('class="tiles"'):]
    tiles = tiles[:tiles.index("</dl>")]
    assert 'class="tile-go" href="/roles?view=applied"' in tiles
    assert tiles.count('href="/inbox?show=replies"') == 2
    assert tiles.count('class="tile-go"') == tiles.count('class="tile"')


# ---- refocus (2026-11-22): the coach is strategy; replies and follow-ups stay in the dashboard's To do ----

def test_reply_rows_stay_in_to_do(env, monkeypatch):
    from autoapply import nudges
    s, db = env
    _coach_row(db)
    monkeypatch.setattr(nudges, "compute", lambda *a, **k: [{"key": "k1", "kind": "reply", "title": "Reply to Jason Spaar",
                                                            "why": "They wrote 2 days ago.", "to": "j@x.org", "subject": "Hi",
                                                            "draft": "", "job": None, "event": None}])
    html = _client(s, db).get("/").text
    coach = html[html.index('id="coach"'):html.index('id="rep-h"')]  # Ready for you sits inside the coach card since 2026-12-10
    assert "Reply to Jason Spaar" not in coach and html.count("Reply to Jason Spaar") == 1


def test_people_section_invites_contacts_when_empty(env):
    s, db = env
    _coach_row(db)
    html = _client(s, db).get("/").text
    sec = html[html.index(">People who can help<"):]
    assert 'href="/dua#people"' in sec[:1500]


def test_layout_hero_focus_then_strategy_beside_side(env):
    """Today = dashboard + coach (2026-12-07): the greeting with the week's shift and numbers, then even rows of
    cards: To do beside the coach's day (one card, with Ready for you's roles under Today's three as "Also ready" since
    2026-12-10), then replies and strategy, insights and Support for you full width. The week is in Ask (2026-12-13)."""
    from datetime import date
    s, db = env
    _row_with(db, later=[{"day": "Sat", "text": "Check in with Render."}])
    _outreach(db, day=date.today().isoformat())
    html = _client(s, db).get("/").text
    assert 'class="card welcome"' in html and 'class="today-grid" id="today-grid"' in html
    assert 'class="card coach-card"' in html and "gridRowEnd" not in html
    assert 'aria-labelledby="ready-h" data-guide="ready"' not in html  # no separate Ready for you card beside the coach
    marks = ['class="shift"', ">Today's ", ">Where to aim<", ">People who can help<", ">Getting ready<",
             ">Replies and recruiters<", ">What your search is telling us<",
             ">Your strategy<", ">Support for you<"]  # This week's plan moved into Ask (2026-12-13)
    at = [html.replace("&#39;", "'").index(m) for m in marks]
    assert at == sorted(at), dict(zip(marks, at))
    focus = html[html.index(">Today's "):html.index(">Getting ready<")]
    assert '<span class="yc-ic" aria-hidden="true">1</span>' in focus and "is-first" in focus


def test_strategy_saved_shown_and_fed_to_the_coach(env):
    from autoapply import strategy
    s, db = env
    c = _client(s, db)
    html = c.get("/").text
    assert ">Your strategy<" in html and "Write yours" in html
    r = c.post("/coach/strategy", data={"aim": "Senior analytics engineer, remote", "channels": "Referrals first",
                                        "edge": "", "not_now": ""}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("#strategy")
    assert strategy.load(s)["aim"] == "Senior analytics engineer, remote"
    html = c.get("/?strategy=saved").text
    assert "Referrals first" in html and ">Saved<" in html and ">Edit<" in html
    text, refs = coachday.digest(db, s, NOW)
    assert "# Their strategy" in text and "Referrals first" in text and refs["has_strategy"]
    c.post("/coach/strategy", data={k: "" for k in strategy.KEYS})  # all blank clears it
    assert strategy.load(s) == {}


def test_strategy_read_adjust_and_suggest_are_checked(env):
    s, db = env
    text, refs = coachday.digest(db, s, NOW)
    assert "None written yet" in text and not refs["has_strategy"]
    reply = {"strategy": {"read": "Your applications are steady.", "adjust": "Reach 99 people at Zorblax.",
                          "suggest": {"aim": "Senior analytics engineer roles", "edge": "", "bogus": "x"}}}
    clean, dropped = coachday.validate(reply, refs, text, NOW)
    st = clean["strategy"]
    assert st["read"] == "Your applications are steady."
    assert "adjust" not in st and any("strategy adjust" in d for d in dropped)  # an invented number and name
    assert st["suggest"] == {"aim": "Senior analytics engineer roles"}
    refs["has_strategy"] = True  # never suggest over the person's own
    assert "suggest" not in coachday.validate(reply, refs, text, NOW)[0]["strategy"]



def test_lower_sections_sit_in_cards(env):
    s, db = env
    _row_with(db, later=[{"day": "Sat", "text": "Check in with Render."}])
    db.upsert_job({"id": "gh:hooli:9", "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update("gh:hooli:9", status="skipped", error="coach: On-site in New York")
    html = _client(s, db).get("/").text
    assert 'class="yc-card yc-ready"' in html and 'class="yc-card yc-fold"' in html
    assert '<dialog class="side-sheet yc-plansheet" id="plan"' in html
    assert 'class="yc-badge"' in html and ">Show<" not in html


def test_coach_steps_on_the_next_move_card_can_be_closed(env):
    """Redesign follow-up (2026-12-10): an apply step gets Not for me (a decline), a reach-out gets I sent it and Not now,
    each the same action as the step's row."""
    import re
    from datetime import date
    s, db = env
    _coach_row(db)
    c = _client(s, db)
    card = re.search(r'<section class="card next-move.*?</section>', c.get("/").text, re.S).group(0)
    assert "Apply to Render" in card and 'action="/decline/gh%3Arender%3A1"' in card and ">Not for me<" in card
    r = c.post("/decline/gh%3Arender%3A1", data={"reason": "fit", "back": "/"}, follow_redirects=False)
    assert r.headers["location"] == "/"  # back to the top of Today, where the next move is
    assert c.post("/decline/gh%3Ahooli%3A9", data={"back": "//evil.example"}, follow_redirects=False).status_code in (303, 404)
    key = _outreach(db, day=date.today().isoformat(), email="dana@render.example")
    card = re.search(r'<section class="card next-move.*?</section>', c.get("/").text, re.S).group(0)
    assert "Reach out to Dana Wu" in card and f'action="/outreach/{key}"' in card
    assert 'value="sent"' in card and 'value="not_now"' in card and card.count("btn primary") == 1


def test_your_week_lives_in_ask_not_on_today(env):
    """Harun 2026-12-13: Ask isn't just questions, it's also the coach. Today drops This week's plan; /ask/week gives
    the strip, the plan in a few words and the way into the planner, which stays on Today as a sheet."""
    s, db = env
    _coach_row(db)
    c = _client(s, db)
    html = c.get("/").text
    assert ">This week's plan<" not in html and 'class="yc-plan-open"' not in html
    assert '<dialog class="side-sheet yc-plansheet" id="plan"' in html
    week = c.get("/ask/week").text
    assert ">Your week<" in week and 'class="g-strip"' in week and 'data-plan-open' in week and 'href="/plan"' in week


# ---- Coach speaks first (moments, 2026-12-13) --------------------------------------------------------------------

def _one_moment(monkeypatch):
    from datetime import date as _d
    from autoapply import moments
    entry = {"id": "t-hello", "kind": "moment", "trigger": "t_always", "priority": 50, "once": "day", "approved": True,
             "title": "A thought for today.", "body": "One small thing counts.", "why": "Because.",
             "action": {"label": "Find one role", "href": "/roles"},
             "source": {"name": "A study", "url": "https://example.org/s", "checked": _d.today()}}
    monkeypatch.setattr(moments, "load", lambda path=None: [entry])
    monkeypatch.setitem(moments.TRIGGERS, "t_always", lambda sig: sig["today"].isoformat())


def test_coach_peek_and_seen(env, monkeypatch):
    s, db = env
    _one_moment(monkeypatch)
    c = _client(s, db)
    assert c.get("/coach/peek").json() == {"has": True, "preview": "A thought for today."}
    week = c.get("/ask/week").text
    assert 'data-moment-key="moment:t-hello:' in week and "Why I say this" in week and 'href="https://example.org/s"' in week
    key = week.split('data-moment-key="')[1].split('"')[0]
    assert c.post("/coach/seen", data={"key": key}).status_code == 204
    assert c.get("/coach/peek").json()["has"] is False
    assert "A thought for today." in c.get("/ask/week").text  # it stays the day's moment


def test_paused_coach_shows_no_moment_but_keeps_your_week(env, monkeypatch):
    from datetime import date as _d, timedelta as _td
    s, db = env
    _one_moment(monkeypatch)
    p = Prefs(s.data_dir, s.raw)
    p.data["coach_paused_until"] = (_d.today() + _td(days=3)).isoformat()
    p.save()
    c = _client(s, db)
    assert c.get("/coach/peek").json()["has"] is False
    week = c.get("/ask/week").text
    assert "data-moment-key" not in week and ">Your week<" in week


def test_record_tips_skip_the_headline(env, monkeypatch):
    """Tips from your record (2026-12-13): the insight cards in Coach, without the headline stat, two at most."""
    from autoapply import insights
    s, db = env
    cards = [{"k": "Your record", "t": "12 applications sent", "m": "", "href": "/stats", "a": "Open Stats"},
             {"k": "Where replies come from", "t": "Greenhouse answers you most", "m": "3 of 5 got an answer.",
              "href": "/stats?tab=sources", "a": "See by platform"},
             {"k": "Timing", "t": "Replies take about 6 days", "m": "A quiet week after that is common.",
              "href": "/stats?tab=pipeline", "a": "See reply times"},
             {"k": "People", "t": "People you know were behind 2 of your 3 interviews", "m": "", "href": "/dua", "a": "Open"}]
    monkeypatch.setattr(insights, "cards", lambda *a, **k: cards)
    week = _client(s, db).get("/ask/week").text
    assert ">From your record<" in week and "Greenhouse answers you most" in week and "Replies take about 6 days" in week
    assert "12 applications sent" not in week and "People you know were behind" not in week


def test_tip_for_today_shows_with_its_source(env, monkeypatch):
    from datetime import date as _d
    from autoapply import moments
    s, db = env
    tip = {"id": "t-tip", "kind": "tip", "trigger": "any", "priority": 0, "once": "day", "approved": True,
           "title": "Keep a short list.", "body": "Who and when.", "why": "It helps you follow up.",
           "source": {"name": "CareerOneStop", "url": "https://www.careeronestop.org/x", "checked": _d.today()}}
    monkeypatch.setattr(moments, "load", lambda path=None: [tip])
    week = _client(s, db).get("/ask/week").text
    assert ">Tip for today<" in week and "Keep a short list." in week and 'href="https://www.careeronestop.org/x"' in week
