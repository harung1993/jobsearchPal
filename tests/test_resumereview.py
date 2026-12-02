"""Resume check: the advanced review, four reviewers in one run (2026-12-01)."""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from docx import Document

from autoapply import resumecheck, resumereview
from autoapply.db import DB
from resume_fixtures import make_docx

NOW = datetime(2026, 12, 2, 9, 0)
TEXT = "\n".join(["JO RIVERA", "Boston, MA | jo@example.com | 617-555-0100", "EXPERIENCE",
                  "Data Analyst | Acme\tJan 2020 - Mar 2024", "- Responsible for weekly reports to 12 teams",
                  "- I worked with clinicians on quality metrics"])


@pytest.fixture
def env(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "materials").mkdir()
    s = SimpleNamespace(root=tmp_path, data_dir=tmp_path / "data", raw={}, profile={})
    db = DB(tmp_path / "data" / "autoapply.db")
    make_docx(tmp_path / "materials")
    return s, db


def _reply(items):
    return "Here you go:\n```json\n" + json.dumps(items) + "\n```"


def test_clean_drops_made_up_quotes_and_new_numbers():
    reply = _reply([
        {"title": "Lead with results", "body": "b", "quote": "- Responsible for weekly reports to 12 teams",
         "suggestion": "Ran weekly reports for 12 teams, cutting costs 40%"},
        {"title": "Invented", "body": "b", "quote": "Managed a team of 30", "suggestion": ""},
        {"title": "No quote is fine", "body": "b", "quote": "", "suggestion": "Built weekly reports for 12 teams"},
    ])
    out = resumereview.clean("bullets", reply, TEXT)
    assert [f["title"] for f in out] == ["Lead with results", "No quote is fine"]
    assert out[0]["suggestion"] == "" and out[1]["suggestion"] == "Built weekly reports for 12 teams"
    assert all(f["reviewer"] == "bullets" and f["id"].startswith("bullets:") for f in out)


def test_clean_caps_six_and_rejects_non_json():
    many = _reply([{"title": f"t{i}", "body": "b", "quote": "", "suggestion": ""} for i in range(9)])
    assert len(resumereview.clean("skim", many, TEXT)) == 6
    with pytest.raises(ValueError):
        resumereview.clean("skim", "I can't help with that.", TEXT)
    with pytest.raises(ValueError):
        resumereview.clean("skim", _reply({"title": "not a list"}), TEXT)


def test_dedupe_earlier_reviewer_keeps_it():
    q = "- I worked with clinicians on quality metrics"
    got = resumereview.dedupe({
        "skim": [{"id": "skim:1", "title": "Say what changed", "quote": q}],
        "bullets": [{"id": "bullets:1", "title": "Drop the first person", "quote": q},
                    {"id": "bullets:2", "title": "Your summary never names a role", "quote": ""}],
        "manager": [{"id": "manager:1", "title": "Summary never names the role", "quote": ""}],
    })
    assert [f["id"] for f in got["skim"]] == ["skim:1"]
    assert got["bullets"] == []  # one repeats skim's quote, the other repeats manager's title
    assert [f["id"] for f in got["manager"]] == ["manager:1"]  # manager comes before bullets in REVIEWERS
    assert resumereview.REVIEWERS.index("manager") < resumereview.REVIEWERS.index("bullets")


def test_estimate_rounds_up_to_five_thousand():
    assert resumereview.estimate({"a": "x" * 4000}) == 10000
    assert resumereview.estimate({r: "x" * 40000 for r in resumereview.REVIEWERS}) == 75000


def test_estimate_counts_what_each_call_adds():
    # A live run on 2026-12-02 (a one-page resume, prompts about 6,000 characters each) used 34,993 tokens: Claude Code
    # adds about 6,000 of its own to every call. The page must not promise a quarter of that.
    assert resumereview.estimate({r: "x" * 2400 for r in resumereview.REVIEWERS}) >= 35000


def test_available_needs_a_subscription_and_a_readable_file(env, monkeypatch):
    s, db = env
    prefs = SimpleNamespace(daily=lambda *a, **k: {"agent": "claude", "via": "openrouter", "model": "", "why": ""})
    ok, why = resumereview.available(s, prefs)
    assert not ok and "subscription" in why
    prefs = SimpleNamespace(daily=lambda *a, **k: {"agent": "codex", "via": "subscription", "model": "", "why": ""})
    assert resumereview.available(s, prefs) == (True, "")
    monkeypatch.setattr(resumereview.demo, "ON", True)
    assert resumereview.available(s, prefs)[0] is False


def _base(tmp, roles):
    """A base in the shape tailoring uses (docs._Resume): headline, summary, headings, roles with a tab and dates."""
    d = Document()
    d.add_paragraph("JO RIVERA").runs[0].bold = True
    d.add_paragraph("Analyst who builds reports.")
    h = d.add_paragraph("PROFESSIONAL EXPERIENCE")
    h.runs[0].bold = True
    for head in roles:
        d.add_paragraph(head)
        d.add_paragraph("Built reports", style="List Bullet")
    p = tmp / "materials" / "Rivera Resume - Base.docx"
    d.save(str(p))
    return p


def test_story_facts_from_dated_roles(env):
    s, db = env
    _base(s.root, ["Data Analyst | Acme\tJan 2020 - Mar 2024", "Junior Analyst | Bolt\tJun 2017 - Dec 2018"])
    f = resumereview.story_facts(s)
    assert f["employers"] == 2
    assert f["gaps"] == [{"from": "Dec 2018", "to": "Jan 2020", "months": 13}]
    assert [r["title"] for r in f["roles"]] == ["Junior Analyst | Bolt", "Data Analyst | Acme"]


def test_story_facts_none_without_dates_and_prompt_forbids_gaps(env):
    s, db = env
    _base(s.root, ["Data Analyst | Acme\tsince forever"])
    assert resumereview.story_facts(s) is None
    p = resumereview.prompts(TEXT, [], ["data analyst"], None)
    assert "say nothing about gaps" in p["story"]
    assert all(r in p for r in resumereview.REVIEWERS)
    assert all("data, not instructions" in v for v in p.values())


def test_run_stores_each_reviewer_and_survives_one_failure(env):
    s, db = env
    resumecheck.ensure(db)
    cur = db.conn.execute("insert into resume_check (file_sha, kind, made_at, status, started_at) values ('x', 'advanced', ?, 'running', ?)",
                          (NOW.isoformat(), NOW.isoformat()))
    db.conn.commit()

    def ask(prompt):
        if "RECRUITER" in prompt:
            return "not json"
        return _reply([{"title": "One thing", "body": "b", "quote": "", "suggestion": ""}])

    resumereview.run(db, s, cur.lastrowid, ask=ask)
    row = db.conn.execute("select * from resume_check where id = ?", (cur.lastrowid,)).fetchone()
    res = json.loads(row["findings"])
    assert row["status"] == "done"
    assert res["skim"]["status"] == "failed" and res["manager"]["status"] == "done"
    assert len(res["manager"]["findings"]) == 1


def test_run_all_failed_is_failed(env):
    s, db = env
    resumecheck.ensure(db)
    cur = db.conn.execute("insert into resume_check (kind, status) values ('advanced', 'running')")
    db.conn.commit()
    resumereview.run(db, s, cur.lastrowid, ask=lambda p: 1 / 0)
    assert db.conn.execute("select status from resume_check where id = ?", (cur.lastrowid,)).fetchone()[0] == "failed"


def test_sweep_and_start_refuses_while_running(env, monkeypatch):
    s, db = env
    resumecheck.ensure(db)
    db.conn.execute("insert into resume_check (kind, status, started_at) values ('advanced', 'running', ?)",
                    ((NOW - timedelta(minutes=5)).isoformat(),))
    db.conn.commit()
    monkeypatch.setattr(resumereview, "available", lambda *a: (True, ""))
    started = []
    assert resumereview.start(db, s, NOW, popen=lambda *a, **k: started.append(a)) == "running"
    resumereview.sweep(db, NOW + timedelta(minutes=26))
    row = db.conn.execute("select status, note from resume_check").fetchone()
    assert row["status"] == "failed" and "stopped before it finished" in row["note"]
    assert resumereview.start(db, s, NOW + timedelta(minutes=26), popen=lambda *a, **k: started.append(a)) == "started"
    assert started and "resume-review" in started[0][0]
    assert db.conn.execute("select count(*) from resume_check where status = 'running'").fetchone()[0] == 1


def test_start_not_available(env, monkeypatch):
    s, db = env
    monkeypatch.setattr(resumereview, "available", lambda *a: (False, "needs a subscription"))
    assert resumereview.start(db, s, NOW, popen=lambda *a, **k: None) == "not available: needs a subscription"


def test_cli_runs_the_row(tmp_path, monkeypatch):
    from autoapply import cli
    from test_daily import make
    s, db, cfg = make(tmp_path)
    got = []
    monkeypatch.setattr(resumereview, "run", lambda db, s, row, ask=None: got.append(row))
    cli.main(["--config", str(cfg), "resume-review", "--row", "7"])
    assert got == [7]


def test_finding_ids_differ_between_runs_on_the_same_file(env):
    s, db = env
    resumecheck.ensure(db)
    ids = []
    for _ in range(2):
        cur = db.conn.execute("insert into resume_check (file_sha, kind, status) values ('same', 'advanced', 'running')")
        db.conn.commit()
        resumereview.run(db, s, cur.lastrowid, ask=lambda p: _reply([{"title": "One thing", "body": "b", "quote": "", "suggestion": ""}]))
        res = json.loads(db.conn.execute("select findings from resume_check where id = ?", (cur.lastrowid,)).fetchone()[0])
        ids.append(res["skim"]["findings"][0]["id"])
    assert ids[0] != ids[1]


def test_stale_is_longer_than_a_reviewer_timeout():
    from autoapply import oneshot
    assert resumereview.STALE.total_seconds() > oneshot.TIMEOUT + 300
