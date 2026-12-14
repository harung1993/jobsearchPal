"""Connection notes (2026-12-14): the people search leaves a short LinkedIn note per person; Today and the job page
show it with Copy, I sent it and Skip. Nothing sends it."""
from datetime import date, datetime, timedelta

import pytest

from autoapply import people
from test_daily import make

NOTE = "Hi Dana, I am an analytics engineer. I saw the Senior Analytics Engineer role at Acme and would love to connect."


@pytest.fixture
def env(tmp_path):
    from web_client import client
    s, db, _ = make(tmp_path)
    s.raw.pop("_from_example", None)
    return s, db, client(s, db)


def _found(db, name="Dana Wu", role="manager", note=NOTE, link="https://www.linkedin.com/in/danawu", job="gh:a:1"):
    return people.add_found(db, name, "Acme", "Head of Data", link, source="agent", why="team page", job_id=job,
                            role=role, note=note)


def test_clean_note_rules():
    assert people.clean_note("  Hi   Dana,\n would love to connect. ") == "Hi Dana, would love to connect."
    assert people.clean_note("x" * 300) and people.clean_note("x" * 301) is None
    assert people.clean_note("Hi @dana, would love to connect.") == "Hi @dana, would love to connect."
    for bad in ("", "see www.me.example", "<b>hi</b>", "mail me@me.example", "x@y.z" + "@" * 5000):
        assert people.clean_note(bad) is None
    assert "301 characters" in people.note_problem("x" * 301)


def test_open_link_is_their_profile_or_a_linkedin_search():
    assert people.open_link("https://www.linkedin.com/in/dana", "Dana Wu", "Acme") == "https://www.linkedin.com/in/dana"
    got = people.open_link("https://acme.example/team", "Dana Wu", "Acme")
    assert got.startswith("https://www.linkedin.com/search/results/people/?keywords=") and "Dana+Wu+Acme" in got


def test_the_same_person_is_saved_once(env):
    s, db, _ = env
    a = people.add_found(db, "Dana Wu", "Acme", link="https://acme.example/team", source="agent")
    b = _found(db, name="dana wu")
    assert a == b and people.known_at(db, "Acme")[0]["note"] == NOTE


def test_notes_to_send_groups_by_company_recruiter_first(env):
    s, db, _ = env
    _found(db, "Dana Wu", "manager")
    _found(db, "Sam Lee", "recruiter")
    people.add_found(db, "Old Note", "Globex", link="https://g.example", source="agent", note="Hi, would love to connect.")
    db.conn.execute("update found_people set added_at = '2026-01-01' where name = 'Old Note'")
    db.conn.commit()
    got = people.notes_to_send(db, date.today())
    assert [g["company"] for g in got] == ["Acme"]
    assert [p["name"] for p in got[0]["people"]] == ["Sam Lee", "Dana Wu"]
    assert got[0]["title"] == "Senior Analytics Engineer"


def test_today_shows_the_card_and_sent_takes_it_off(env):
    s, db, c = env
    pid = _found(db)
    html = c.get("/").text
    assert "People to connect with" in html and "Copy note and open LinkedIn" in html and NOTE in html
    assert "https://www.linkedin.com/in/danawu" in html
    r = c.post(f"/people/{pid}/note", data={"action": "sent"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/?msg=Marked")
    assert "People to connect with" not in c.get("/").text
    c.post(f"/people/{pid}/note", data={"action": "undo"})
    assert "People to connect with" in c.get("/").text
    c.post(f"/people/{pid}/note", data={"action": "skip"})
    assert "People to connect with" not in c.get("/").text


def test_edit_keeps_linkedins_limit(env):
    s, db, c = env
    pid = _found(db)
    r = c.post(f"/people/{pid}/note", data={"action": "save", "note": "x" * 400}, follow_redirects=False)
    assert "Not%20saved" in r.headers["location"]
    assert people.known_at(db, "Acme")[0]["note"] == NOTE
    c.post(f"/people/{pid}/note", data={"action": "save", "note": "Hi Dana, would love to connect."})
    assert people.known_at(db, "Acme")[0]["note"] == "Hi Dana, would love to connect."


def test_job_page_shows_the_note_and_goes_back_there(env):
    s, db, c = env
    pid = _found(db)
    db.update("gh:a:1", status="filled")
    html = c.get("/job/gh:a:1").text
    assert NOTE in html and "Hiring manager" in html and "I sent it" in html
    r = c.post(f"/people/{pid}/note", data={"action": "sent", "job_id": "gh:a:1"}, follow_redirects=False)
    assert r.headers["location"].startswith("/job/gh:a:1")
    assert "Note sent" in c.get("/job/gh:a:1").text


def test_back_cannot_leave_the_site(env):
    s, db, c = env
    pid = _found(db)
    r = c.post(f"/people/{pid}/note", data={"action": "skip", "job_id": "//evil.example/x"}, follow_redirects=False)
    assert r.headers["location"].startswith("/#") or r.headers["location"].startswith("/?")


def test_unknown_person_or_action(env):
    s, db, c = env
    assert c.post("/people/999/note", data={"action": "sent"}).status_code == 404
    pid = _found(db)
    assert c.post(f"/people/{pid}/note", data={"action": "send-it"}).status_code == 400


def test_an_old_database_gets_the_new_columns(tmp_path):
    from autoapply.db import DB
    db = DB(tmp_path / "a.db")
    db.conn.executescript("create table found_people (id integer primary key autoincrement, name text, title text, "
                          "company text, company_key text, link text, email text, source text, why text, added_at text);"
                          "insert into found_people (name, company, company_key) values ('Jo Ray', 'Acme', 'acme');")
    assert people.known_at(db, "Acme")[0]["note"] == ""
