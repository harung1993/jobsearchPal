"""Known people reach the coach's digest and the evening plan (Coach contacts, phase 2, 2026-12-02)."""
from datetime import datetime

from autoapply import coachday, dayplan, people
from test_dayplan_suggest import WED, _job, db, settings  # noqa: F401  (fixtures)


def _connect(db, name, company, title="Engineering Manager"):
    first, last = name.split()
    rows = people.connections(db)
    rows.append({"first": first, "last": last, "name": name, "url": f"https://www.linkedin.com/in/{first.lower()}",
                 "email": "", "company": company, "position": title, "connected_on": "01 Jan 2024"})
    people.replace_connections(db, [{k: r.get(k, "") for k in ("first", "last", "name", "url", "email", "company",
                                                                 "position", "connected_on")} for r in rows])


def test_digest_people_include_a_connection_at_a_candidate(db):
    _connect(db, "Priya Nair", "Acme Inc.")
    _connect(db, "Lee Wong", "Elsewhere")
    got = coachday.people(db, [{"company": "Acme", "description": ""}], datetime(2026, 12, 2, 7))
    named = {p["name"]: p for p in got}
    assert "Priya Nair" in named and "Lee Wong" not in named
    assert named["Priya Nair"]["link"] == "LinkedIn connection" and named["Priya Nair"]["ref"].startswith("p")


def test_digest_people_cap_each_company(db):
    for n in ("Ana Lima", "Bo Chen", "Cy Dee", "Di Eve", "Ed Fox"):
        _connect(db, n, "Acme")
    got = coachday.people(db, [{"company": "Acme", "description": ""}], datetime(2026, 12, 2, 7))
    assert sum(1 for p in got if p["link"] == "LinkedIn connection") == people.PER_COMPANY


def test_evening_plan_asks_someone_you_know_at_a_choice(db, settings):
    _job(db, 1, "Acme")
    _connect(db, "Priya Nair", "Acme")
    items = dayplan.suggest(db, settings, WED, datetime(2026, 12, 1, 20, 0))
    asks = [i for i in items if i["kind"] == "reach" and i["text"].startswith("Ask ")]
    assert [i["text"] for i in asks] == ["Ask Priya Nair about Acme"]


def test_evening_plan_asks_at_most_two(db, settings):
    for n, co in enumerate(("Acme", "Brightwater", "Cobalt"), 1):
        _job(db, n, co)
        _connect(db, f"Per Son{n}", co)
    items = dayplan.suggest(db, settings, WED, datetime(2026, 12, 1, 20, 0))
    assert sum(1 for i in items if i["text"].startswith("Ask ")) == 2


def test_no_ask_after_a_rough_day(db, settings):
    _job(db, 1, "Acme")
    _connect(db, "Priya Nair", "Acme")
    dayplan.set_mood(db, date_of(WED) , "rough")
    items = dayplan.suggest(db, settings, WED, datetime(2026, 12, 1, 20, 0))
    assert not any(i["text"].startswith("Ask ") for i in items)


def date_of(d):
    from datetime import timedelta
    return d - timedelta(days=1)


def test_no_ask_for_someone_the_search_found(db, settings):
    _job(db, 1, "Acme")
    people.add_found(db, "Dana Wu", "Acme", link="https://acme.example/team", source="agent")
    items = dayplan.suggest(db, settings, WED, datetime(2026, 12, 1, 20, 0))
    assert not any(i["text"].startswith("Ask ") for i in items)
