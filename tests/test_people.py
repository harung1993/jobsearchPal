"""People the person knows at a company (Coach contacts, phase 2, 2026-12-02): LinkedIn connections and people they found."""
from datetime import date

import pytest

from autoapply import coach, people, stats
from autoapply.db import DB

# The layout of LinkedIn's "Connections.csv" from Settings > Data privacy > Get a copy of your data.
EXPORT = (
    "﻿Notes:\r\n"
    "\"When exporting your connection data, you may notice that some of the email addresses are missing. You will only "
    "see email addresses for connections who have allowed their connections to see or download their email address.\"\r\n"
    "\r\n"
    "First Name,Last Name,URL,Email Address,Company,Position,Connected On\r\n"
    "Priya,Nair,https://www.linkedin.com/in/priyanair,,Render,\"Engineering Manager, Data\",12 Mar 2024\r\n"
    "Sam,Okafor,https://www.linkedin.com/in/samokafor,sam@example.org,\"Render, Inc.\",Recruiter,03 Jan 2023\r\n"
    ",,,,,,\r\n"
    "Lee,Wong,https://www.linkedin.com/in/leewong,,,Student,01 Feb 2022\r\n"
    "Ana,Lima,https://www.linkedin.com/in/analima,,Fennel Health,Analyst,20 Jul 2021\r\n"
).encode()


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


def test_parse_reads_a_real_export_and_skips_the_notes():
    rows = people.parse_csv(EXPORT)
    assert [r["name"] for r in rows] == ["Priya Nair", "Sam Okafor", "Lee Wong", "Ana Lima"]
    assert rows[0]["position"] == "Engineering Manager, Data" and rows[0]["company"] == "Render"
    assert rows[1]["email"] == "sam@example.org" and rows[0]["email"] == ""
    assert rows[0]["url"] == "https://www.linkedin.com/in/priyanair" and rows[0]["connected_on"] == "12 Mar 2024"


def test_parse_refuses_a_file_that_is_not_the_export():
    with pytest.raises(ValueError, match="Connections.csv"):
        people.parse_csv(b"name,phone\nPriya,555\n")
    with pytest.raises(ValueError):
        people.parse_csv(b"")
    with pytest.raises(ValueError):
        people.parse_csv(b"PK\x03\x04 not a csv at all \xff\xfe")


def test_parse_keeps_only_http_links():
    rows = people.parse_csv(b"First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
                            b"Jo,Ray,javascript:alert(1),,Acme,PM,01 Jan 2024\n")
    assert rows[0]["url"] == ""


def test_import_replaces_the_set(db):
    assert people.replace_connections(db, people.parse_csv(EXPORT)) == 4
    assert people.connection_count(db) == 4 and people.imported_at(db)
    people.replace_connections(db, people.parse_csv(EXPORT)[:1])
    assert people.connection_count(db) == 1
    people.clear_connections(db)
    assert people.connection_count(db) == 0 and people.connections(db) == []


@pytest.mark.parametrize("a,b", [("Render", "Render Inc."), ("Render, Inc", "render"), ("Fennel Health LLC", "Fennel Health"),
                                 ("Acme Co.", "ACME")])
def test_company_suffixes_match(a, b):
    assert people.company_key(a) == people.company_key(b)


def test_a_prefix_or_an_empty_company_matches_no_one(db):
    people.replace_connections(db, people.parse_csv(EXPORT))
    assert people.known_at(db, "Rend") == []
    assert people.known_at(db, "") == []
    assert people.company_key("Inc.") == ""


def test_known_at_finds_connections_at_the_company(db):
    people.replace_connections(db, people.parse_csv(EXPORT))
    got = people.known_at(db, "Render Inc")
    assert [p["name"] for p in got] == ["Priya Nair", "Sam Okafor"]
    assert got[0]["kind"] == "connection" and got[0]["title"] == "Engineering Manager, Data"
    assert got[0]["link"] == "https://www.linkedin.com/in/priyanair"


def test_known_at_caps_each_company(db):
    rows = [{"first": f"P{i}", "last": "X", "name": f"P{i} X", "url": "", "email": "", "company": "Render",
             "position": "", "connected_on": ""} for i in range(9)]
    people.replace_connections(db, rows)
    assert len(people.known_at(db, "Render")) == people.PER_COMPANY == 3


def test_connections_are_never_work_search_activity(db):
    before = (coach.contacts(db), stats.dua_weeks(db, date(2026, 12, 2)))
    people.replace_connections(db, people.parse_csv(EXPORT))
    assert (coach.contacts(db), stats.dua_weeks(db, date(2026, 12, 2))) == before


def test_add_found_rules(db):
    assert people.add_found(db, "", "Render") is None                          # no name
    assert people.add_found(db, "Dana Wu", "Inc.") is None                    # no company
    assert people.add_found(db, "Dana Wu", "Render", source="agent") is None  # the agent must say where it saw them
    assert people.add_found(db, "Dana Wu", "Render", link="ftp://x", source="agent") is None
    pid = people.add_found(db, "Dana  Wu", "Render", link="https://render.example/team", email="not an email", source="agent",
                           why="Leads the data team (team page)")
    assert pid
    got = people.known_at(db, "Render Inc")[0]
    assert got["name"] == "Dana Wu" and got["email"] == "" and got["source"] == "agent" and got["kind"] == "found"
    people.add_found(db, "Jo Ray", "Render", email="jo@render.example")
    assert people.known_at(db, "Render")[1]["email"] == "jo@render.example"


def test_search_links_are_web_addresses_for_the_company():
    links = people.search_links({"company": "Render Inc.", "title": "Analytics Engineer"})
    assert all(u.startswith("https://") for _, u in links) and len(links) == 4
    assert any("linkedin.com/search/results/people" in u and "Render" in u for _, u in links)
    assert people.search_links({"company": ""}) == []


@pytest.mark.parametrize("data", [
    b"First Name,Last Name,URL,Email Address,Company,Position,Connected On\r\n",                     # header only
    "First Name;Last Name;URL;Email Address;Company;Position;Connected On\nPriya;Nair;;;Render;EM;1 Jan 2024\n".encode(),
    b"Notes:\n\"Columns: First Name, Last Name, Company and more\"\n\n"
    b"First Name,Last Name,URL,Email Address,Company,Position,Connected On\nPriya,Nair,,,Render,EM,1 Jan 2024\n",
])
def test_a_file_that_reads_as_no_rows_never_wipes_the_set(db, data):
    people.replace_connections(db, people.parse_csv(EXPORT))
    try:
        rows = people.parse_csv(data)
    except ValueError:
        rows = None
    if rows is None:
        assert people.connection_count(db) == 4
    else:   # a semicolon file or a note naming the columns must still read the real rows
        assert [r["name"] for r in rows] == ["Priya Nair"] and rows[0]["company"] == "Render"


def test_people_the_search_found_are_not_people_you_know(db):
    people.add_found(db, "Dana Wu", "Render", link="https://render.example/team", source="agent")
    assert people.known_at(db, "Render", known_only=True) == []
    people.add_found(db, "Jo Ray", "Render", source="you")
    assert [p["name"] for p in people.known_at(db, "Render", known_only=True)] == ["Jo Ray"]
    assert [p["name"] for p in people.known_at(db, "Render")] == ["Dana Wu", "Jo Ray"]


def test_email_check_is_fast_on_hostile_input(db):
    import time
    t = time.monotonic()
    people.add_found(db, "Jo Ray", "Render", email="a@" + "!." * 5000 + "!")
    people.add_found(db, "Jo Ray", "Render", email="!" * 20000)
    assert time.monotonic() - t < 0.5
    assert all(p["email"] == "" for p in people.known_at(db, "Render", limit=10))
