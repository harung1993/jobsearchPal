"""The guide on every page (2026-12-02): the kit loads from a versioned path, each page names its guide key."""
import re

import pytest

from autoapply import guide
from autoapply.config import Settings
from autoapply.db import DB
from web_client import client

KIT = f"/static/vendor/palstack-guide-kit/{guide.KIT_VERSION}"


@pytest.fixture
def env(tmp_path):
    (tmp_path / "data").mkdir()
    db = DB(tmp_path / "data" / "autoapply.db")
    s = Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})
    return s, db, client(s, db)


def _page_key(html):
    m = re.search(r'<main class="main" data-guide-page="([^"]*)"', html)
    assert m, "no data-guide-page on <main>"
    return m.group(1)


@pytest.mark.parametrize("url, key", [("/", "today"), ("/dua", "worksearch"), ("/dua?tab=people", "people"),
                                      ("/setup", ""), ("/leads", "")])
def test_each_page_names_its_guide(env, url, key):
    s, db, c = env
    assert _page_key(c.get(url).text) == key


def test_job_page_is_job(env):
    s, db, c = env
    db.upsert_job({"id": "greenhouse:acme:1", "ats": "greenhouse", "company": "Acme", "title": "Analyst", "location": "Remote",
                   "url": "https://boards.greenhouse.io/acme/1", "apply_url": "https://boards.greenhouse.io/acme/1", "description": "x"})
    assert _page_key(c.get("/job/greenhouse:acme:1").text) == "job"


def test_kit_loads_from_a_versioned_path(env):
    s, db, c = env
    html = c.get("/").text
    assert f'href="{KIT}/guide.css"' in html
    assert f"from '{KIT}/guide.js'" in html
    assert c.get(f"{KIT}/guide.js").status_code == 200
    assert c.get(f"{KIT}/guide.css").status_code == 200


def test_words_are_the_apps_own(env):
    s, db, c = env
    html = c.get("/").text
    for words in ("Skip the tour", "Step {n} of {total}", "Help for this page", "Skip, do it later"):
        assert words in html


def test_targets_are_marked_on_today(env):
    s, db, c = env
    html = c.get("/").text
    for target in ('data-guide="ready"', 'data-guide="coach"', 'data-guide="worksearch"'):
        assert target in html, target


def test_first_today_visit_gives_the_tour_room(env):
    s, db, c = env
    assert 'id="plan-pop"' not in c.get("/").text  # the tour plays first; the planning question waits
    guide.save(s.data_dir, {"seen": {"tour:today": "2026-12-02"}})
    assert 'id="plan-pop"' in c.get("/").text
