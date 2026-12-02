"""First-run guidance (2026-12-02): the vendored palstack-guide-kit, the saved state, the Getting started list."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from autoapply import guide
from autoapply.config import Settings
from autoapply.db import DB
from web_client import client

ROOT = Path(__file__).resolve().parents[1]
KIT_PY = ROOT / "autoapply" / "palstack_guide_kit"
KIT_WEB = ROOT / "autoapply" / "static" / "vendor" / "palstack-guide-kit"


@pytest.mark.parametrize("copy", [KIT_PY, *sorted(KIT_WEB.iterdir())])
def test_vendored_copies_are_untouched(copy):
    r = subprocess.run([sys.executable, str(KIT_PY / "check_vendored.py"), str(copy)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_one_web_copy_and_it_matches_the_python_side():
    versions = [p.name for p in KIT_WEB.iterdir() if p.is_dir()]
    assert versions == [(KIT_PY / "VERSION").read_text().strip()]
    assert guide.KIT_VERSION == versions[0]


def test_fresh_install_starts_empty(tmp_path):
    st = guide.first_read(tmp_path, ready=False, today="2026-12-02")
    assert st["seen"] == {} and (tmp_path / "guide.json").exists()  # marked as a new install


def test_install_that_was_already_set_up_starts_seen(tmp_path):
    st = guide.first_read(tmp_path, ready=True, today="2026-12-02")
    assert set(st["seen"]) == set(guide.KEYS) and st["checklist_hidden"] is True
    assert json.loads((tmp_path / "guide.json").read_text())["seen"] == st["seen"]
    st2 = guide.first_read(tmp_path, ready=True, today="2026-12-09")
    assert st2["seen"]["tour:today"] == "2026-12-02"  # read once, never seeded again


def test_save_and_load_round_trip(tmp_path):
    guide.save(tmp_path, {"v": 1, "seen": {"tour:job": "2026-12-02"}, "tips_off": True, "checklist_hidden": False})
    assert guide.load(tmp_path)["tips_off"] is True
    assert not list(tmp_path.glob("*.tmp"))


def test_a_broken_file_reads_as_empty(tmp_path):
    (tmp_path / "guide.json").write_text("{not json")
    assert guide.load(tmp_path)["seen"] == {}


def _steps(**done):
    names = ("resume", "profile", "interests", "agent", "gmail")
    return {"steps": {n: {"done": done.get(n, False)} for n in names}}


def test_checklist_items_and_order():
    items = guide.checklist(_steps(resume=True), sent=False)
    assert [i["key"] for i in items] == ["resume", "profile", "interests", "agent", "gmail", "sent"]
    assert items[0]["done"] is True and items[1]["done"] is False
    assert all(i["title"] and i["href"] for i in items)


def test_checklist_disappears_when_everything_needed_is_done():
    assert guide.checklist(_steps(resume=True, profile=True, interests=True, agent=True), sent=True) == []
    assert guide.checklist(_steps(resume=True, profile=True, interests=True, agent=True), sent=False) != []


def test_checklist_words_are_plain():
    words = " ".join(i["title"] for i in guide.checklist(_steps(), sent=False)).lower()
    for bad in ("configure", "token", "oauth", "cli", "api"):
        assert bad not in words.split()


@pytest.fixture
def env(tmp_path):
    (tmp_path / "data").mkdir()
    db = DB(tmp_path / "data" / "autoapply.db")
    s = Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})
    return s, db


def test_api_needs_sign_in(env):
    s, db = env
    c = client(s, db, signed_in=False)
    assert c.get("/api/guide").status_code in (401, 303)


def test_api_get_and_put(env):
    s, db = env
    c = client(s, db)
    r = c.get("/api/guide")
    assert r.status_code == 200 and "state" in r.json() and isinstance(r.json()["checklist"], list)
    r = c.put("/api/guide", json={"seen": "tour:job"})
    assert r.status_code == 200 and "tour:job" in r.json()["state"]["seen"]
    assert "tour:job" in json.loads((s.data_dir / "guide.json").read_text())["seen"]


def test_api_refuses_unknown_keys(env):
    s, db = env
    c = client(s, db)
    assert c.put("/api/guide", json={"seen": "tour:nope"}).status_code == 400


def test_demo_never_writes(env, monkeypatch):
    s, db = env
    from autoapply import demo
    monkeypatch.setattr(demo, "ON", True)
    c = client(s, db, signed_in=False)
    r = c.put("/api/guide", json={"seen": "tour:job"})
    assert r.status_code == 200 and r.json()["state"]["seen"] == {}
    assert not (s.data_dir / "guide.json").exists()


def test_demo_reads_as_fresh_and_writes_nothing(env, monkeypatch):
    s, db = env
    from autoapply import demo, setup
    monkeypatch.setattr(demo, "ON", True)
    monkeypatch.setattr(setup, "status", lambda *a, **k: {"steps": {}, "left": [], "ready": True})
    c = client(s, db, signed_in=False)
    assert c.get("/api/guide").json()["state"]["seen"] == {}
    assert not (s.data_dir / "guide.json").exists()


def test_new_person_who_finishes_setup_still_gets_the_tours(tmp_path):
    guide.first_read(tmp_path, ready=False, today="2026-12-02")  # first look, during the welcome steps
    st = guide.first_read(tmp_path, ready=True, today="2026-12-02")  # setup done: still a new person
    assert st["seen"] == {} and st["checklist_hidden"] is False


def test_old_install_whose_ai_login_expired_still_counts_as_old(tmp_path):
    st = guide.first_read(tmp_path, ready=False, today="2026-12-02", used=True)  # it has found jobs before
    assert set(st["seen"]) == set(guide.KEYS) and st["checklist_hidden"] is True
