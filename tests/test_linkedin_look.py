"""Find on LinkedIn (2026-12-15): reading the people search showing in the jobsearchPal window, only when asked."""
import time

import pytest

from autoapply import linkedin_look as li, people
from autoapply.config import Settings
from autoapply.db import DB
from web_client import client

ROWS = [
    {"link": "https://www.linkedin.com/in/jane-doe-123/?miniProfileUrn=x", "name": "Jane Doe",
     "lines": ["Jane Doe", "View Jane Doe’s profile", "• 2nd", "Senior Technical Recruiter at Render", "Boston, MA",
               "Connect", "Alex Smith is a mutual connection"]},
    {"link": "https://www.linkedin.com/in/jane-doe-123/", "name": "Jane Doe", "lines": ["Jane Doe"]},  # same person
    {"link": "https://www.linkedin.com/in/ACoAAB12345/", "name": "LinkedIn Member",
     "lines": ["LinkedIn Member", "Data Engineer"]},  # out of network: hidden
    {"link": "https://www.linkedin.com/in/raj-p/", "name": "",
     "lines": ["Raj Patel", "• 3rd+", "Director of Data Engineering", "Remote", "Follow"]},
    {"link": "https://evil.example/in/x/", "name": "Not LinkedIn", "lines": ["Not LinkedIn"]},
    {"link": "https://www.linkedin.com/in/kim-lee/", "name": "Kim Lee",
     "lines": ["Kim Lee", "1st", "Analytics Engineer at Render", "Message"]},
]
JOB = {"id": "greenhouse:render:1", "company": "Render Inc.", "title": "Senior Analytics Engineer"}


def test_clean_reads_one_per_profile_and_skips_hidden_names():
    got = li.clean(ROWS)
    assert [p["name"] for p in got] == ["Jane Doe", "Raj Patel", "Kim Lee"]
    jane = got[0]
    assert jane["link"] == "https://www.linkedin.com/in/jane-doe-123/"
    assert jane["title"] == "Senior Technical Recruiter at Render" and jane["location"] == "Boston, MA"
    assert jane["degree"] == "2nd" and got[1]["degree"] == "3rd+"
    assert got[1]["title"] == "Director of Data Engineering"


def test_clean_stops_at_the_cap():
    many = [{"link": f"https://www.linkedin.com/in/p{i}/", "name": f"Person {i}", "lines": []} for i in range(30)]
    assert len(li.clean(many)) == li.PER_READ


def test_roles_from_headlines():
    assert li.role_for("Talent Acquisition Partner") == "recruiter"
    assert li.role_for("Director of Data Engineering") == "manager"
    assert li.role_for("Analytics Engineer at Render") == "peer"


def test_notes_fit_linkedin():
    for role in ("recruiter", "manager", "peer"):
        n = li.draft_note({"name": "Jane Doe", "role": role}, JOB, "Alex")
        assert n.startswith("Hi Jane,") and n.endswith("Alex") and len(n) <= people.NOTE_MAX
        assert people.clean_note(n) == n
    long = li.draft_note({"name": "Jane"}, {**JOB, "title": "x" * 400}, "Alex")
    assert long and len(long) <= people.NOTE_MAX


def test_where_the_window_is():
    assert li.is_people_search("https://www.linkedin.com/search/results/people/?keywords=Render")
    assert not li.is_people_search("https://www.linkedin.com/in/jane/")
    assert not li.is_people_search("https://linkedin.com.evil.example/search/results/people/")
    assert li.needs_sign_in("https://www.linkedin.com/login?session_redirect=x")
    assert li.needs_sign_in("https://www.linkedin.com/checkpoint/challenge/abc")
    assert not li.needs_sign_in("https://www.linkedin.com/search/results/people/?keywords=x")
    assert li.search_url("Render Inc.") == li.SEARCH + "Render+Inc."


@pytest.fixture
def db(tmp_path):
    return DB(tmp_path / "autoapply.db")


def test_save_adds_found_people_with_notes(db):
    assert li.save(db, JOB, li.clean(ROWS), "Alex") == 3
    found = people.found_by_search(db, "Render")
    assert {p["source"] for p in found} == {"linkedin"}
    jane = next(p for p in found if p["name"] == "Jane Doe")
    assert jane["role"] == "recruiter" and jane["note"].startswith("Hi Jane,") and "2nd" in jane["why"]
    assert li.save(db, JOB, li.clean(ROWS), "Alex") == 0  # the same people again: nothing new


def test_reads_are_counted_per_day(db):
    assert li.reads_today(db) == 0
    li.count_read(db)
    li.count_read(db)
    assert li.reads_today(db) == 2


# ---- the window, with a fake browser -------------------------------------------------------------------------------

class FakePage:
    def __init__(self):
        self.url, self.closed, self.evaluated, self.visits = "", False, 0, []

    def set_default_timeout(self, ms):
        pass

    def goto(self, url, **kw):
        self.visits.append(url)
        self.url = url

    def bring_to_front(self):
        pass

    def is_closed(self):
        return self.closed

    def evaluate(self, js):
        self.evaluated += 1
        return ROWS


class FakeCtx:
    def __init__(self, page):
        self.pages, self.closed = [page], False

    def close(self):
        self.closed = True


def _wait(look, state, t=5):
    end = time.time() + t
    while time.time() < end and look.status()["state"] != state:
        time.sleep(0.02)
    return look.status()["state"]


def test_window_reads_only_when_asked(monkeypatch):
    page = FakePage()
    ctx = FakeCtx(page)
    look = li.Look(local=object(), launcher=lambda p, local: (ctx, "Chrome"))
    look.open("j1", "Render")
    assert _wait(look, "ready") == "ready"
    time.sleep(1.2)
    assert page.evaluated == 0 and page.visits == [li.search_url("Render")]  # opened, not read
    r = look.read()
    assert [p["name"] for p in r["people"]] == ["Jane Doe", "Raj Patel", "Kim Lee"] and page.evaluated == 1
    page.url = "https://www.linkedin.com/in/jane-doe-123/"
    assert "people search" in look.read()["error"] and page.evaluated == 1  # not on a search: nothing read
    page.url = "https://www.linkedin.com/checkpoint/challenge/x"
    assert "sign in" in look.read()["error"]
    look.close()
    end = time.time() + 5
    while time.time() < end and not ctx.closed:
        time.sleep(0.02)
    assert ctx.closed


def test_a_busy_profile_says_so():
    def busy(p, local):
        raise li.ProfileBusy("SingletonLock")
    look = li.Look(local=object(), launcher=busy)
    look.open("j1", "Render")
    assert _wait(look, "error") == "error" and "already open" in look.status()["error"]


# ---- the job page ----------------------------------------------------------------------------------------------------

class StubLook:
    def __init__(self):
        self.st = {"job_id": "", "state": "closed", "error": "", "last": 0.0}
        self.opened, self.reads = [], 0

    def status(self):
        return dict(self.st)

    def open(self, job_id, company):
        self.opened.append((job_id, company))
        self.st.update(job_id=job_id, state="ready")

    def read(self):
        self.reads += 1
        return {"people": li.clean(ROWS)}

    def close(self):
        self.st["state"] = "closed"


def _env(tmp_path, monkeypatch, local=True):
    if local:
        monkeypatch.setenv("AUTOAPPLY_FINISH_LOCAL", "1")
    else:
        monkeypatch.delenv("AUTOAPPLY_FINISH_LOCAL", raising=False)
    monkeypatch.delenv("AUTOAPPLY_DEMO", raising=False)
    (tmp_path / "data").mkdir()
    db = DB(tmp_path / "data" / "autoapply.db")
    s = Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})
    db.upsert_job({"id": JOB["id"], "ats": "greenhouse", "company": JOB["company"], "title": JOB["title"],
                   "location": "Remote", "url": "https://boards.greenhouse.io/x/1",
                   "apply_url": "https://boards.greenhouse.io/x/1", "description": "Data team."})
    c = client(s, db)
    return db, c


def test_button_only_in_the_desktop_app(tmp_path, monkeypatch):
    db, c = _env(tmp_path, monkeypatch, local=False)
    html = c.get("/job/" + JOB["id"]).text
    assert "Find on LinkedIn" not in html
    assert c.post("/linkedin-look/" + JOB["id"], follow_redirects=False).status_code == 404


def test_open_read_and_save(tmp_path, monkeypatch):
    db, c = _env(tmp_path, monkeypatch)
    stub = StubLook()
    c.app.state.linkedin_look = stub
    html = c.get("/job/" + JOB["id"]).text
    assert "Find on LinkedIn" in html and "LinkedIn&#39;s terms" in html or "LinkedIn's terms" in html
    r = c.post("/linkedin-look/" + JOB["id"], follow_redirects=False)
    assert r.status_code == 303 and stub.opened == [(JOB["id"], JOB["company"])]
    html = c.get("/job/" + JOB["id"]).text
    assert "Read this page" in html and "10 reads left today" in html
    r = c.post("/linkedin-look/read/" + JOB["id"])
    assert "Read 3 people from LinkedIn" in r.text and "Jane Doe" in r.text and "Hi Jane," in r.text
    assert li.reads_today(db) == 1 and stub.reads == 1


def test_daily_cap(tmp_path, monkeypatch):
    db, c = _env(tmp_path, monkeypatch)
    stub = StubLook()
    c.app.state.linkedin_look = stub
    for _ in range(li.READS_PER_DAY):
        li.count_read(db)
    r = c.post("/linkedin-look/read/" + JOB["id"])
    assert "Try again tomorrow" in r.text and stub.reads == 0
