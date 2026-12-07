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


def test_nav_says_today_and_phone_bar_has_more(s, db):
    html = _client(s, db).get("/").text
    side = html[html.find('<nav class="nav"'):html.find("</nav>")]
    tab = html[html.find('<nav class="tabbar"'):]
    tab = tab[:tab.find("</nav>")]
    assert ">Today<" in side and ">Today<" in tab
    assert 'href="/more"' in tab and 'href="/coach"' not in tab and ">People<" in tab


def test_more_page_lists_the_rest(s, db):
    html = _client(s, db).get("/more").text
    for href in ("/stats", "/skills", "/emails", "/setup"):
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


def test_phone_more_carries_badges_and_people_highlights(s, db):
    c = _client(s, db)
    html = c.get("/dua?tab=people").text
    tab = html[html.find('<nav class="tabbar"'):]
    tab = tab[:tab.find("</nav>")]
    people = tab[tab.find('href="/dua?tab=people'):]
    assert people[:people.find(">")].count('aria-current="page"') == 1
    html = c.get("/").text
    tab = html[html.find('<nav class="tabbar"'):]
    tab = tab[:tab.find("</nav>")]
    more = tab[tab.find('href="/more"'):]
    assert 'class="tb-dot"' in more[:more.find("</a>")]  # setup isn't finished in a test install
