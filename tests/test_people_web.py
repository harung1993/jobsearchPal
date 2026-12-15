"""The People tab's LinkedIn import, the job page's known people and Find someone there (Coach contacts, 2026-12-02)."""
import pytest

from autoapply import people
from autoapply.config import Settings
from autoapply.db import DB
from test_people import EXPORT
from web_client import client


@pytest.fixture
def env(tmp_path):
    (tmp_path / "data").mkdir()
    db = DB(tmp_path / "data" / "autoapply.db")
    s = Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})
    return s, db, client(s, db)


def _job(db, company="Render Inc.", title="Senior Analytics Engineer", desc="Join the data platform team."):
    jid = f"greenhouse:{people.company_key(company).replace(' ', '')}:1"
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": title, "location": "Remote",
                   "url": "https://boards.greenhouse.io/x/1", "apply_url": "https://boards.greenhouse.io/x/1",
                   "description": desc})
    return jid


def test_people_tab_offers_the_import(env):
    s, db, c = env
    html = c.get("/dua?tab=people").text
    assert "People you know on LinkedIn" in html and 'action="/people/connections"' in html
    assert "Get a copy of your data" in html


def test_upload_shows_the_count_and_never_logs_activity(env):
    s, db, c = env
    r = c.post("/people/connections", files={"file": ("Connections.csv", EXPORT, "text/csv")}, follow_redirects=False)
    assert r.status_code == 303 and "tab=people" in r.headers["location"]
    html = c.get(r.headers["location"]).text
    assert "4 connections" in html
    assert people.connection_count(db) == 4
    assert db.conn.execute("select count(*) from contacts").fetchone()[0] == 0


def test_a_wrong_file_keeps_the_old_set_and_says_why(env):
    s, db, c = env
    c.post("/people/connections", files={"file": ("Connections.csv", EXPORT, "text/csv")})
    r = c.post("/people/connections", files={"file": ("contacts.csv", b"name,phone\nA,1\n", "text/csv")})
    assert "isn&#39;t LinkedIn&#39;s Connections.csv" in r.text or "isn't LinkedIn's Connections.csv" in r.text
    assert people.connection_count(db) == 4


def test_remove_all(env):
    s, db, c = env
    c.post("/people/connections", files={"file": ("Connections.csv", EXPORT, "text/csv")})
    c.post("/people/connections/clear")
    assert people.connection_count(db) == 0


def test_job_page_names_who_you_know(env):
    s, db, c = env
    people.replace_connections(db, people.parse_csv(EXPORT))
    jid = _job(db)
    html = c.get(f"/job/{jid}").text
    assert "You know 2 people at Render Inc." in html
    assert "Priya Nair" in html and "https://www.linkedin.com/in/priyanair" in html


def test_job_page_with_no_one_known_offers_ways_to_find_someone(env):
    s, db, c = env
    jid = _job(db, company="Pinecrest")
    html = c.get(f"/job/{jid}").text
    assert "Find someone there" in html and "linkedin.com/search/results/people" in html
    assert 'action="/people/found"' in html


def test_adding_someone_found_makes_them_known(env):
    s, db, c = env
    jid = _job(db, company="Pinecrest")
    r = c.post("/people/found", data={"job_id": jid, "name": "Dana Wu", "title": "Head of Data",
                                      "link": "https://pinecrest.example/team", "email": ""}, follow_redirects=False)
    assert r.status_code == 303
    html = c.get(f"/job/{jid}").text
    assert "You know 1 person at Pinecrest" in html and "Dana Wu" in html
    assert db.conn.execute("select count(*) from contacts").fetchone()[0] == 0


def test_a_found_link_must_be_a_web_address(env):
    s, db, c = env
    jid = _job(db, company="Pinecrest")
    c.post("/people/found", data={"job_id": jid, "name": "Dana Wu", "link": "javascript:alert(1)"})
    assert people.known_at(db, "Pinecrest")[0]["link"] == ""


def test_the_demo_never_imports_or_adds_people():
    from autoapply import demo
    for path in ("/people/connections", "/people/connections/clear", "/people/found"):
        assert not demo.post_allowed(path)


def test_today_names_who_you_know_at_a_ready_role(env):
    s, db, c = env
    s.raw.pop("_from_example", None)
    people.replace_connections(db, people.parse_csv(EXPORT))
    jid = _job(db)
    db.update(jid, status="filled")
    html = c.get("/").text
    assert "You know Priya Nair there" in html


def test_tomorrow_choices_name_who_you_know(env):
    from autoapply import dayplan
    s, db, c = env
    people.replace_connections(db, people.parse_csv(EXPORT))
    jid = _job(db)
    db.update(jid, status="filled")
    got = dayplan.apply_choices(db, s)
    assert got and got[0]["know"] == "Priya Nair"


def test_a_searched_person_is_found_not_known_on_the_job_page_and_today(env):
    s, db, c = env
    s.raw.pop("_from_example", None)
    jid = _job(db, company="Pinecrest")
    db.update(jid, status="filled")
    people.add_found(db, "Dana Wu", "Pinecrest", link="https://pinecrest.example/team", source="agent")
    html = c.get(f"/job/{jid}").text
    assert "You know" not in html and "Dana Wu" in html and "found, not known yet" in html
    assert "You know Dana Wu there" not in c.get("/").text


def test_adding_someone_for_an_unknown_job_goes_home(env):
    s, db, c = env
    r = c.post("/people/found", data={"job_id": "//evil.example/x", "name": "Dana Wu"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_find_someone_sits_outside_the_jobs_own_form(env):
    """A form inside the job page's main form is dropped by the browser, so its required Name blocked
    "I applied by hand" (Harun, 2026-12-08). No form may open inside another, and the fields join people-form."""
    import re
    s, db, c = env
    jid = _job(db)
    html = c.get(f"/job/{jid}").text
    depth = 0
    for tag in re.findall(r"<form\b|</form>", html):
        depth += 1 if tag == "<form" else -1
        assert depth in (0, 1), "a form opens inside another form"
    assert 'id="people-form"' in html and 'form="people-form" type="text" name="name" required' in html


def test_job_page_offers_find_people_for_me_and_folds_the_rest(env, monkeypatch):
    """2026-12-15: a role with no one known offers the people search for that company, the ways to look on your
    own fold away once someone was found, and the button starts a run for that job only."""
    s, db, c = env
    jid = _job(db, company="Prominence Advisors")
    html = c.get(f"/job/{jid}").text
    assert "Find people for me" in html and 'action="/people-search/' in html
    assert '<details class="ppl-more" open>' in html
    people.add_found(db, "Dana Wu", "Prominence Advisors", title="Head of Data", link="https://example.com/team",
                     source="agent", job_id=jid, role="manager", note="Hi Dana, I would love to connect.")
    html = c.get(f"/job/{jid}").text
    assert "People to reach at Prominence Advisors" in html and "Dana Wu" in html
    assert '<details class="ppl-more" >' in html or '<details class="ppl-more">' in html
    started = {}
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.update(env=k.get("env")))
    r = c.post(f"/people-search/{jid}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("#people")
    assert started["env"]["AUTOAPPLY_PEOPLE"] == jid


def test_one_target_ignores_recent_searches(env):
    s, db, c = env
    jid = _job(db, company="Pinecrest")
    from datetime import date
    people.mark_searched(db, ["Pinecrest"], date.today())
    assert people.search_targets(db, date.today(), picks=[jid]) == []
    assert [t["job_id"] for t in people.one_target(db, jid)] == [jid]
    assert people.searched_on(db, "Pinecrest") == date.today().isoformat()
