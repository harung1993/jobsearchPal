"""The Today page (Coach checks in, 2026-12-01): today's plan, the DUA strip, the asks, the Talk card, navigation."""
import re
from datetime import date, datetime, timedelta

import pytest

from autoapply import benefits, coach, dayplan
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.prefs import Prefs


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def s(tmp_path):
    return Settings(root=tmp_path, profile={"first_name": "Alex"},
                    raw={"data_dir": str(tmp_path / "data"),
                         "work_search": {"label": "DUA", "weekly_minimum": 3, "claiming": True, "certify_day": "Sunday",
                                         "claim_start": (date.today() - timedelta(weeks=4)).isoformat(),
                                         "weeks_allowed": 26}})


def _client(s, db, on=True, **prefs):
    from web_client import client
    p = Prefs(s.data_dir)
    p.data.update({"coach_checks_in": on, "evening_at": "23:59", **prefs})
    p.save()
    return client(s, db)


def _visible(html: str) -> str:
    return re.sub(r"<(style|script|template|dialog)\b.*?</\1>", "", html, flags=re.S)


def test_today_shows_plan_then_ready_and_benefits_in_support(s, db):
    dayplan.save(db, date.today(), [{"text": "Message Sam Rivera", "kind": "reach"}], "evening")
    html = _visible(_client(s, db).get("/").text)
    i_plan, i_ready, i_sup = html.find('id="today-plan"'), html.find('id="ready-h"'), html.find('id="support"')
    assert -1 < i_plan < i_ready < i_sup and ">Your benefits<" in html[i_sup:]
    assert "Message Sam Rivera" in html and "Today's plan" in html.replace("&#39;", "'")


def test_tick_route_toggles_and_redirects(s, db):
    dayplan.save(db, date.today(), [{"text": "A walk", "kind": "you"}], "evening")
    c = _client(s, db)
    r = c.post("/plan/today/tick", data={"i": "0", "done": "1"}, follow_redirects=False)
    assert r.status_code == 303 and dayplan.get(db, date.today())["items"][0]["done"] is True
    c.post("/plan/today/tick", data={"i": "0", "done": "0"})
    assert dayplan.get(db, date.today())["items"][0]["done"] is False
    assert c.post("/plan/today/tick", data={"i": "9", "done": "1"}, follow_redirects=False).status_code == 400


def test_old_coach_link_lands_on_today(s, db):
    c = _client(s, db)
    assert c.get("/coach").status_code == 200 and 'id="coach"' in c.get("/coach").text
    assert 'href="/coach"' not in _visible(c.get("/").text)


def test_nav_says_today_and_phone_bar_has_the_five_places(s, db):
    """Redesign 2026-12-09: the phone bar has the same five places as the rail; the coach and More are not tabs."""
    html = _client(s, db).get("/").text
    side = html[html.find('<nav class="nav"'):html.find("</nav>")]
    tab = html[html.find('<nav class="tabbar"'):]
    tab = tab[:tab.find("</nav>")]
    assert ">Today<" in side and ">Today<" in tab and ">Inbox<" in tab
    assert 'href="/more"' not in tab and 'href="/coach"' not in tab


def test_more_page_lists_the_rest(s, db):
    """/more is the phone's account page now; Stats, Skills and Emails moved to Progress and Inbox."""
    html = _client(s, db).get("/more").text
    for href in ("/setup", "/resume/check", "/letters"):
        assert f'href="{href}"' in html


def test_talk_card_after_three_rough_of_five_and_once_per_14_days(s, db):
    for i, m in enumerate(["rough", "ok", "rough", "rough"]):
        d = date.today() - timedelta(days=4 - i)
        dayplan.save(db, d, [], "evening")
        dayplan.set_mood(db, d, m)
    c = _client(s, db)
    html = _visible(c.get("/").text)
    assert "A rough few days" in html and "988" in html
    assert not dayplan.talk_due(db, date.today(), {"coach_checks_in": True})       # shown: not again for 14 days
    assert dayplan.talk_due(db, date.today() + timedelta(days=15), {"coach_checks_in": True})
    assert not dayplan.talk_due(db, date.today() + timedelta(days=15), {"coach_checks_in": False})


def test_morning_ask_when_no_plan_and_active(s, db):
    html = _visible(_client(s, db).get("/").text)
    assert "What&#39;s today&#39;s plan?" in html or "What's today's plan?" in html
    assert 'href="/plan/tomorrow"' in html


def test_paused_line_and_no_ask(s, db):
    html = _visible(_client(s, db, coach_paused_until=(date.today() + timedelta(days=3)).isoformat()).get("/").text)
    assert "Coach paused until" in html and "Resume" in html
    assert "today's plan?" not in html.replace("&#39;", "'")


def test_nothing_asks_when_setting_off(s, db):
    html = _visible(_client(s, db, on=False).get("/").text).replace("&#39;", "'")
    assert "today's plan?" not in html and 'id="today-plan"' not in html and 'id="ready-h"' in html


def test_dua_strip_none_when_not_claiming(s, db):
    s.raw["work_search"]["claiming"] = False
    assert dayplan.dua_strip(db, s, date.today()) is None


def test_dua_strip_values(s, db):
    benefits.add_task(db, "Initial RESEA review", due=(date.today() + timedelta(days=5)).isoformat(), kind="resea")
    d = dayplan.dua_strip(db, s, date.today())
    assert d["label"] == "DUA" and d["floor"] == 3 and d["done"] == 0
    assert d["claim_day"] == "Sunday" and d["next_step"]["title"] == "Initial RESEA review"
    assert d["weeks_allowed"] == 26 and 0 < d["weeks_left"] <= 26


def _sent(db, jid, day):
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update(jid, status="submitted", submitted_at=f"{day.isoformat()} 10:00")


def test_dua_week_says_what_this_week_needs(s, db):
    """The sheet behind the work-search tile (2026-12-13): how many more by Saturday, what's logged, what counts."""
    wed = date(2026, 12, 16)
    _sent(db, "gh:hooli:1", date(2026, 12, 14))
    w = dayplan.dua_week(db, s, wed)
    assert (w["done"], w["left"], w["days_left"]) == (1, 2, 3)
    assert w["start"] == date(2026, 12, 13) and w["end"] == date(2026, 12, 19)
    assert [r["company"] for r in w["rows"]] == ["Hooli"] and w["zip"] == "/dua/2026-12-13.zip"
    assert not w["claim_today"] and w["last"] is None
    assert w["rule"] is None and w["ideas"]  # no state picked: the usual list
    s.raw["work_search"]["state"] = "MA"
    w = dayplan.dua_week(db, s, wed)
    assert w["rule"]["name"] == "Massachusetts" and w["rule"]["minimum"] == 3 and not w["rule"]["rule"].endswith(".")


def test_dua_week_on_claim_day_leads_with_the_week_being_claimed(s, db):
    """Claim day (Sunday here) certifies the week that just ended, so it comes first, with its proof."""
    _sent(db, "gh:hooli:2", date(2026, 12, 10))
    w = dayplan.dua_week(db, s, date(2026, 12, 13))
    assert w["claim_today"] and w["done"] == 0
    assert w["last"]["start"] == date(2026, 12, 6) and w["last"]["count"] == 1
    assert w["last"]["zip"] == "/dua/2026-12-06.zip" and w["zip"] == ""


def test_dua_tile_opens_the_week_sheet(s, db):
    html = _client(s, db).get("/").text
    tiles = html[html.index('class="tiles"'):html.index("</dl>")]
    assert 'data-open="dua-week"' in tiles
    sheet = html[html.index('id="dua-week"'):]
    sheet = sheet[:sheet.index("</dialog>")]
    assert "DUA this week" in sheet and "What counts" in sheet and "more by Saturday" in sheet or "more today" in sheet


def test_phone_bar_highlights_progress_for_people_and_avatar_shows_setup_left(s, db):
    """People (in the work-search log) belongs to Progress; unfinished setup shows as a dot on the account avatar."""
    c = _client(s, db)
    html = c.get("/dua?tab=people").text
    tab = html[html.find('<nav class="tabbar"'):]
    tab = tab[:tab.find("</nav>")]
    cur = [a for a in tab.split("<a ")[1:] if 'aria-current="page"' in a[:a.find(">")]]
    assert len(cur) == 1 and 'data-place="progress"' in cur[0]
    html = c.get("/").text
    assert 'class="acct-av has-dot"' in html  # setup isn't finished in a test install


# ---- The calm top of Today (redesign, 2026-12-09) ---------------------------------------------------------------------

def _section(html: str, cls: str) -> str:
    m = re.search(rf'<section class="card {cls}[^"]*"[^>]*>(.*?)</section>', html, re.S)
    assert m, f"no section.{cls}"
    return m.group(1)


def test_next_move_leads_today_with_one_filled_button(s, db):
    s.raw["work_search"]["certify_day"] = ""  # the fixture claims on Sundays: on a real Sunday claim day leads (2026-12-13)
    html = _client(s, db).get("/").text
    card = _section(html, "next-move")
    assert "Look at new roles" in card and 'href="/roles"' in card  # nothing waiting in a fresh install
    assert card.count("btn primary") == 1
    assert html.find('class="card next-move') < html.find('id="today-grid"')


def test_notes_for_you_holds_the_banners(s, db):
    html = _client(s, db).get("/").text
    notes = re.search(r'<details class="notes"[^>]*>(.*?)</details>', html, re.S)
    assert notes, "no Notes for you"
    assert "Setup isn't finished" in notes.group(1)  # a test install always has setup left
    assert _visible(html).count("Setup isn't finished") == 1


def test_counts_count_up_and_read_as_their_final_value(s, db):
    html = _client(s, db).get("/").text
    counts = re.findall(r'<dd data-count="(\d+)" aria-label="([^"]+)">', html)
    assert len(counts) >= 3
    for n, label in counts:
        assert label.startswith(n)
    assert '/static/count.js' in html


def test_a_reply_as_next_move_keeps_its_actions(s, db):
    """The row leaves To do, so the card carries its Reply in Gmail link, its draft, Snooze and Done."""
    at = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M")
    db.add_event({"id": "r1", "job_id": None, "kind": "recruiter", "at": at, "sender": "Dana Lee <dana@talentco.example>",
                  "subject": "Analytics role", "body": "Free to chat?", "reviewed": 1})
    from autoapply import nudges
    key = nudges.compute(db, s.data_dir)[0]["key"]
    card = _section(_client(s, db).get("/").text, "next-move")
    assert "Reply to Dana Lee" in card
    assert "mail.google.com/mail/?view=cm" in card and ">Reply in Gmail<" in card
    assert f'action="/nudge/{key}"' in card and 'value="snooze"' in card and 'value="done"' in card
    assert card.count("btn primary") == 1


def test_the_greetings_news_can_be_marked_done_from_the_card(s, db):
    from autoapply import nudges
    at = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
    db.add_event({"id": "i9", "job_id": None, "kind": "interview", "at": at, "sender": "Jordan Lee <j@harbor.example>",
                  "subject": "Next steps", "body": "", "reviewed": 1})
    c = _client(s, db)
    card = _section(c.get("/").text, "next-move")
    key = nudges._key("reply", "i9")
    assert "about an interview" in card and f'action="/nudge/{key}"' in card and 'value="done"' in card
    c.post(f"/nudge/{key}", data={"action": "done"})
    assert "about an interview" not in _section(c.get("/").text, "next-move")


def test_progress_puts_the_work_search_log_one_click_away(s, db):
    html = _client(s, db).get("/progress").text
    main = html[html.index('<main class="main"'):]
    log = main.find('href="/dua"')
    assert log != -1 and log < main.find('role="tablist"')


def test_the_job_sources_line_waits_in_notes(s, db, monkeypatch):
    """Polish follow-up (2026-12-10): "You're using 6 of 18 job sources" sat between the tiles and the plan."""
    from autoapply import jobsources, setup
    real = setup.status
    monkeypatch.setattr(setup, "status", lambda *a, **k: {**real(*a, **k), "left": []})  # setup finished
    real_ov = jobsources.overview
    monkeypatch.setattr(jobsources, "overview", lambda *a, **k: {**real_ov(*a, **k), "on": 6, "total": 18})
    html = _client(s, db).get("/").text
    notes = re.search(r'<details class="notes"[^>]*>(.*?)</details>', html, re.S)
    assert notes and "6 of 18 job sources" in notes.group(1)
    assert _visible(html).count("6 of 18 job sources") == 1
