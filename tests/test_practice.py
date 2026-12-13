"""Interview practice (2026-12-13): a sourced question bank, questions from the roles applied to, a ten-minute session,
stories kept, minutes on the plan. No AI unless the person turned chat on (feedback, a separate step)."""
import re
from datetime import date, timedelta

import pytest

from autoapply import practice
from autoapply.config import Settings
from autoapply.db import DB

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
WED = date(2026, 12, 16)


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def s(tmp_path):
    return Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})


def test_bank_is_sourced_and_unique():
    qs = practice.bank()
    assert len(qs) >= 10 and len({q["id"] for q in qs}) == len(qs)
    for q in qs:
        assert q["kind"] in ("traditional", "behavioral", "situational"), q["id"]
        assert q["text"].endswith(("?", ".")) and len(q["tip"]) < 160, q["id"]
        assert str(q["source"]["url"]).startswith("https://") and q["source"]["checked"], q["id"]
        assert not EMOJI.search(q["text"] + q["tip"]), q["id"]


def _applied(db, jid, company, desc, day=WED):
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": desc})
    db.update(jid, status="submitted", submitted_at=f"{day.isoformat()} 10:00")


def test_role_questions_from_applied_postings(db):
    _applied(db, "gh:h:1", "Hooli", "You will write SQL every day and build dashboards.")
    _applied(db, "gh:i:1", "Initech", "Strong SQL and Python required.")
    qs = practice.role_questions(db)
    sql = next(q for q in qs if q["skill"] == "SQL" and q["id"].endswith(":tell"))
    assert sql["text"] == "Tell me about a time you used SQL." and set(sql["companies"]) == {"Hooli", "Initech"}
    assert qs[0]["skill"] == "SQL"                                    # most frequent first


def test_session_without_applications_is_all_bank(db, s):
    out = practice.session(db, s, WED)
    assert len(out) == 3 and all(q["kind"] != "role" for q in out)


def test_session_skips_recent_questions(db, s):
    _applied(db, "gh:h:1", "Hooli", "SQL and Python.")
    first = practice.session(db, s, WED)
    assert [q["kind"] == "role" for q in first] == [False, True, True]
    practice.log(db, WED, [q["id"] for q in first], 10)
    again = practice.session(db, s, WED + timedelta(days=1))
    assert not {q["id"] for q in first} & {q["id"] for q in again}


def test_for_unknown_job_falls_back(db, s):
    out = practice.session(db, s, WED, for_job="nope:1")
    assert len(out) == 3
    _applied(db, "gh:h:1", "Hooli", "Kubernetes and Terraform daily.")
    _applied(db, "gh:i:1", "Initech", "SQL.")
    out = practice.session(db, s, WED, for_job="gh:h:1")
    assert {q.get("skill") for q in out if q["kind"] == "role"} <= {"Kubernetes", "Terraform / IaC"}
