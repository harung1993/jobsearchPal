"""Resume check pages: /resume/check, the advanced review buttons, the guide, links and the Today card (2026-12-01)."""
import io
import json
import shutil
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import pytest
from docx import Document

from autoapply import config, resumecheck, resumereview, resumewording
from autoapply.db import DB
from web_client import client


class _Text(HTMLParser):
    """The page's visible text: no tags, attributes, styles or scripts."""
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("style", "script")

    def handle_endtag(self, tag):
        self.skip -= tag in ("style", "script") and self.skip > 0

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def _visible_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    return " ".join(p.out)

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    for f in ("config.example.yaml", "profile.example.yaml"):
        shutil.copy(REPO / f, tmp_path / f)
    for k in config.SECRET_KEYS:
        monkeypatch.delenv(k, raising=False)
    config.FROM_SECRETS.clear()
    s = config.load(str(tmp_path / "config.yaml"), allow_example=True)
    db = DB(s.data_dir / "t.db")
    from autoapply import setup
    monkeypatch.setattr(setup.shutil, "which", lambda n: None)
    monkeypatch.setattr(setup, "agent_ready", lambda *a, **k: {"done": False})
    monkeypatch.setattr(resumereview, "available", lambda *a, **k: (True, ""))
    monkeypatch.setattr(resumereview, "estimate_now", lambda *a, **k: 40000)
    yield s, db, client(s, db)
    config.FROM_SECRETS.clear()


LINE = "- Responsible for weekly reports to 12 teams"


def _resume(extra: str = "") -> bytes:
    d = Document()
    for line in ("Ada Lovelace", "ada@example.org | (555) 123-4567 | London", "S K I L L S", "EXPERIENCE",
                 "Analyst | Engines Ltd\t2020 - 2024", LINE, "- Worked with every stakehodler", extra):
        d.add_paragraph(line)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def _upload(c, extra=""):
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume(extra))})


def _advanced(db, s, findings=None, status="done"):
    sha = resumecheck.latest(db, s, "free")["file_sha"]
    f = findings if findings is not None else {
        "skim": {"status": "done", "findings": [{"id": "skim:0", "reviewer": "skim", "title": "Name the role you want",
                                                 "body": "b", "quote": "", "suggestion": ""}]},
        "manager": {"status": "failed", "findings": [], "error": "x"},
        "bullets": {"status": "done", "findings": [{"id": "bullets:0", "reviewer": "bullets", "title": "Lead with the result",
                                                    "body": "b", "quote": LINE, "suggestion": "Ran weekly reports for 12 teams"}]},
        "story": {"status": "done", "findings": []}}
    db.conn.execute("insert into resume_check (file_sha, kind, made_at, findings, status, started_at) values (?, 'advanced', ?, ?, ?, ?)",
                    (sha, datetime.now().isoformat(timespec="seconds"), json.dumps(f), status, datetime.now().isoformat()))
    db.conn.commit()


def test_page_groups_counts_and_no_score(fresh):
    s, db, c = fresh
    _upload(c)
    html = c.get("/resume/check").text
    assert "Fix first" in html and "Worth a look" in html and "Already right" in html
    assert "spaced out letter by letter" in html and 'Possible typo: &#34;stakehodler&#34;' in html
    assert "%" not in _visible_text(html)
    assert "score" not in html.lower()
    assert "/resume/guide" in html


def test_no_resume_yet(fresh):
    s, db, c = fresh
    html = c.get("/resume/check").text
    assert "Upload your resume" in html and 'href="/setup#resume"' in html


def test_advanced_not_available_shows_reason(fresh, monkeypatch):
    s, db, c = fresh
    _upload(c)
    monkeypatch.setattr(resumereview, "available", lambda *a, **k: (False, "The advanced review needs Claude or Codex on your own subscription."))
    html = c.get("/resume/check").text
    assert "needs Claude or Codex" in html and 'action="/resume/check/review"' not in html


def test_review_asks_first_with_estimate(fresh, monkeypatch):
    s, db, c = fresh
    _upload(c)
    started = []
    monkeypatch.setattr(resumereview, "start", lambda *a, **k: started.append(1) or "started")
    r = c.post("/resume/check/review", data={})
    assert r.status_code == 200 and "about 40,000 tokens" in r.text and not started
    r = c.post("/resume/check/review", data={"confirm": "1"}, follow_redirects=False)
    assert r.status_code == 303 and started == [1]


def test_skip_warning_is_remembered(fresh, monkeypatch):
    s, db, c = fresh
    _upload(c)
    started = []
    monkeypatch.setattr(resumereview, "start", lambda *a, **k: started.append(1) or "started")
    c.post("/resume/check/review", data={"confirm": "1", "skip_warning": "1"})
    r = c.post("/resume/check/review", data={}, follow_redirects=False)
    assert r.status_code == 303 and started == [1, 1]


def test_running_page_refreshes_and_status_json(fresh):
    s, db, c = fresh
    _upload(c)
    _advanced(db, s, findings={}, status="running")
    html = c.get("/resume/check").text
    assert 'http-equiv="refresh"' in html and "a few minutes" in html
    assert c.get("/resume/check/status").json() == {"status": "running"}


def test_results_by_reviewer_with_copy_and_tailoring(fresh):
    s, db, c = fresh
    _upload(c)
    _advanced(db, s)
    html = c.get("/resume/check").text
    assert "Recruiter skim" in html and "Lead with the result" in html
    assert 'data-copy="Ran weekly reports for 12 teams"' in html
    assert "Use in tailoring" in html and "reviewer didn't finish" in html


def test_wording_accept_uses_stored_suggestion_only(fresh):
    s, db, c = fresh
    _upload(c)
    _advanced(db, s)
    assert c.post("/resume/check/wording", data={"action": "accept", "id": "nope"}).status_code == 400
    r = c.post("/resume/check/wording", data={"action": "accept", "id": "bullets:0"}, follow_redirects=False)
    assert r.status_code == 303
    assert "Ran weekly reports for 12 teams" in resumewording.path(s).read_text()
    assert "Stop using" in c.get("/resume/check").text
    c.post("/resume/check/wording", data={"action": "stop", "id": "bullets:0"})
    assert not resumewording.path(s).exists()


def test_stale_review_says_resume_changed(fresh):
    s, db, c = fresh
    _upload(c)
    _advanced(db, s)
    _upload(c, "Volunteer tutor")
    assert "Your resume changed since this review" in c.get("/resume/check").text


def test_dismiss_hides_a_finding(fresh):
    s, db, c = fresh
    _upload(c)
    sha = resumecheck.latest(db, s, "free")["file_sha"]
    c.post("/resume/check/dismiss", data={"id": "typo:stakehodler"})
    assert "stakehodler" not in c.get("/resume/check").text
    assert "typo:stakehodler" in resumecheck.dismissed(db, sha)


def test_today_card_until_opened_and_links(fresh):
    s, db, c = fresh
    _upload(c)
    s.raw.pop("_from_example", None)  # past the welcome flow
    home = c.get("/").text
    assert 'href="/resume/check"' in home and "Your coach read your resume" in home
    c.get("/resume/check")
    assert "Your coach read your resume" not in c.get("/").text
    assert 'href="/resume/check"' in c.get("/more").text
    assert 'href="/resume/check"' in c.get("/setup").text


def test_guide_has_no_myth_figures(fresh):
    s, db, c = fresh
    html = c.get("/resume/guide").text
    assert "What ATS and recruiters look for" in html and "knockout" in html.lower()
    assert "75%" not in html and "6 seconds" not in html and "seven seconds" not in html.lower()


def test_checked_date_reads_like_the_rest_of_the_app(fresh):
    s, db, c = fresh
    _upload(c)
    now = datetime.now()
    assert f"checked {now:%b} {now.day}." in c.get("/resume/check").text
