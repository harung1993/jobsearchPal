"""Resume check: results stored per file, run on upload, dismissals (2026-12-01)."""
import io
import json
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from docx import Document

from autoapply import config, resumecheck
from autoapply.db import DB
from web_client import client

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, 9, 0)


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
    monkeypatch.setattr(setup.shutil, "which", lambda n: None)  # no LibreOffice in the test
    monkeypatch.setattr(setup, "agent_ready", lambda *a, **k: {"done": False})  # never a real AI rebuild in a test
    yield s, db, client(s, db)
    config.FROM_SECRETS.clear()


def _resume(extra: str = "") -> bytes:
    d = Document()
    for line in ("Ada Lovelace", "ada@example.org | (555) 123-4567 | London", "EXPERIENCE",
                 "Analyst | Engines Ltd\t2020 - 2024", "- Worked with every stakehodler", extra):
        d.add_paragraph(line)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def _rows(db, kind="free"):
    resumecheck.ensure(db)
    return db.conn.execute("select * from resume_check where kind = ? order by id", (kind,)).fetchall()


def test_upload_stores_one_free_row(fresh):
    s, db, c = fresh
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume())})
    rows = _rows(db)
    assert len(rows) == 1 and rows[0]["status"] == "done"
    ids = {f["id"] for f in json.loads(rows[0]["findings"])}
    assert "typo:stakehodler" in ids and "tables" in ids


def test_same_file_twice_stores_once(fresh):
    s, db, c = fresh
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume())})
    assert resumecheck.run_free(db, s, NOW)["id"] == _rows(db)[0]["id"]
    assert len(_rows(db)) == 1


def test_new_file_new_row_and_old_advanced_is_stale(fresh):
    s, db, c = fresh
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume())})
    sha1 = _rows(db)[0]["file_sha"]
    db.conn.execute("insert into resume_check (file_sha, kind, made_at, findings, status) values (?, 'advanced', ?, '{}', 'done')",
                    (sha1, NOW.isoformat()))
    db.conn.commit()
    assert resumecheck.latest(db, s, "advanced")["stale"] is False
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume("Volunteer tutor"))})
    assert len(_rows(db)) == 2
    assert resumecheck.latest(db, s, "advanced")["stale"] is True
    assert resumecheck.latest(db, s, "free")["stale"] is False


def test_dismissed_finding_hidden(fresh):
    s, db, c = fresh
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume())})
    row = resumecheck.latest(db, s, "free")
    resumecheck.dismiss(db, row["file_sha"], "typo:stakehodler")
    groups = resumecheck.visible(row["findings"], resumecheck.dismissed(db, row["file_sha"]))
    assert "typo:stakehodler" not in {f["id"] for g in groups.values() for f in g}
    assert set(groups) == set(resumecheck.GROUPS)


def test_dismissed_typo_word_joins_allowlist_on_next_upload(fresh):
    s, db, c = fresh
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume())})
    resumecheck.dismiss(db, resumecheck.latest(db, s, "free")["file_sha"], "typo:stakehodler")
    c.post("/setup/resume", files={"docx": ("cv.docx", _resume("Volunteer tutor"))})
    ids = {f["id"] for f in resumecheck.latest(db, s, "free")["findings"]}
    assert "typo:stakehodler" not in ids


def test_check_failure_never_breaks_upload(fresh, monkeypatch):
    s, db, c = fresh
    monkeypatch.setattr(resumecheck, "check_file", lambda p: 1 / 0)
    r = c.post("/setup/resume", files={"docx": ("cv.docx", _resume())})
    assert r.status_code in (200, 303)


def test_own_file_found_after_a_rebuild_renames_it(fresh):
    s, db, c = fresh
    data = _resume()
    c.post("/setup/resume", files={"docx": ("cv.docx", data)})
    mat = s.root / "materials"
    base = next(mat.glob("* - Base.docx"))
    kept = mat / base.name.replace(" - Base", " - Original")
    base.rename(kept)               # what resume_rebuild.rebuild does with the upload
    Document().save(str(base))      # and the rebuilt base it writes
    assert resumecheck.reviewed_file(s) == kept
