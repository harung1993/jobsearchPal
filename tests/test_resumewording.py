"""Resume check: accepted lines feed tailoring through materials/context/resume-wording.md (2026-12-01)."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from autoapply import oneshot, resumewording
from autoapply.db import DB

NOW = datetime(2026, 12, 2, 9, 0)
TEXT = "Data Analyst | Acme 2020 - 2024\n- Responsible for weekly reports to 12 teams\n- I worked with clinicians"


@pytest.fixture
def env(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "materials" / "context").mkdir(parents=True)
    return SimpleNamespace(root=tmp_path, data_dir=tmp_path / "data"), DB(tmp_path / "data" / "autoapply.db")


def _file(s):
    return s.root / "materials" / "context" / "resume-wording.md"


def test_accept_writes_the_file(env):
    s, db = env
    resumewording.accept(db, s, "sha1", "- Responsible for weekly reports to 12 teams", "Ran weekly reports for 12 teams", TEXT, NOW)
    t = _file(s).read_text()
    assert t.startswith("Wording the person approved for their resume.")
    assert "never add a number" in t
    assert "- was: Responsible for weekly reports to 12 teams\n  use: Ran weekly reports for 12 teams" in t


def test_accept_refuses_new_numbers(env):
    s, db = env
    with pytest.raises(ValueError):
        resumewording.accept(db, s, "sha1", "- I worked with clinicians", "Worked with 40 clinicians", TEXT, NOW)
    assert not _file(s).exists()


def test_twenty_newest_kept(env):
    s, db = env
    text = "\n".join(f"line {i}" for i in range(21))
    for i in range(21):
        resumewording.accept(db, s, "sha1", f"line {i}", f"better {i}", text, NOW + timedelta(minutes=i))
    t = _file(s).read_text()
    assert t.count("- was:") == 20 and "better 20" in t and "better 0\n" not in t + "\n"
    assert t.index("better 20") < t.index("better 19")


def test_stop_rewrites_and_last_stop_removes_file(env):
    s, db = env
    resumewording.accept(db, s, "sha1", "- I worked with clinicians", "Worked with clinicians", TEXT, NOW)
    assert resumewording.accepted(db, "sha1") == {"- I worked with clinicians"}
    resumewording.stop(db, s, "- I worked with clinicians")
    assert not _file(s).exists() and resumewording.accepted(db, "sha1") == set()


def test_prune_on_new_upload(env):
    s, db = env
    resumewording.accept(db, s, "sha1", "- I worked with clinicians", "Worked with clinicians", TEXT, NOW)
    resumewording.accept(db, s, "sha1", "- Responsible for weekly reports to 12 teams", "Ran weekly reports for 12 teams", TEXT, NOW)
    resumewording.prune(db, s, "Data Analyst | Acme\n- I worked with clinicians", "sha2")
    assert resumewording.accepted(db, "sha2") == {"- I worked with clinicians"}
    assert "weekly" not in _file(s).read_text()


def test_about_you_puts_wording_first(env):
    s, db = env
    (s.root / "materials" / "context" / "about.md").write_text("x" * 20000)
    resumewording.accept(db, s, "sha1", "- I worked with clinicians", "Worked with clinicians", TEXT, NOW)
    about, _ = oneshot.about_you(s.root)
    assert about.startswith("## resume-wording.md") and "Worked with clinicians" in about


def test_new_upload_prunes_through_run_free(env):
    from autoapply import resumecheck
    from resume_fixtures import make_docx
    s, db = env
    resumewording.accept(db, s, "old", "- Built weekly reports for 12 teams", "Built reports for 12 teams",
                         "- Built weekly reports for 12 teams", NOW)
    resumewording.accept(db, s, "old", "- Gone line", "Better gone line", "- Gone line", NOW)
    make_docx(s.root / "materials")
    resumecheck.run_free(db, s, NOW)
    sha = resumecheck.sha(resumecheck.reviewed_file(s))
    assert resumewording.accepted(db, sha) == {"- Built weekly reports for 12 teams"}
