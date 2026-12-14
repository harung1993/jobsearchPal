"""Sturdy database (2026-12-14): a run and the dashboard share one SQLite file without "database is locked" pages."""
import sqlite3
import threading
import time

from autoapply.db import DB
from test_daily import make


def test_the_database_is_in_wal_mode_with_a_long_wait(tmp_path):
    db = DB(tmp_path / "a.db")
    assert db.conn.execute("pragma journal_mode").fetchone()[0] == "wal"
    assert db.conn.execute("pragma busy_timeout").fetchone()[0] >= 30000


def test_a_page_can_write_while_a_run_is_reading(tmp_path):
    """The old journal let a run's open read block every write; with WAL the write goes through at once."""
    run = DB(tmp_path / "a.db")
    page = DB(tmp_path / "a.db")
    run.upsert_job({"id": "gh:a:1", "ats": "greenhouse", "company": "Acme", "title": "AE", "location": "",
                    "url": "u", "apply_url": "u", "description": ""})
    run.conn.execute("begin")
    run.conn.execute("select * from jobs").fetchall()   # a read transaction left open, as a long loop does
    t = time.monotonic()
    page.set_nudge("seen:today", "done")
    assert time.monotonic() - t < 2
    run.conn.rollback()


def test_a_page_waits_for_a_short_write_instead_of_failing(tmp_path):
    run = DB(tmp_path / "a.db")
    page = DB(tmp_path / "a.db")
    run.conn.execute("begin immediate")
    run.conn.execute("insert into nudge_state (key, state) values ('x', 'done')")
    threading.Timer(1.0, run.conn.commit).start()
    page.set_nudge("y", "done")   # waits for the run's commit instead of raising after 5 s
    assert {"x", "y"} <= set(page.nudge_states())


def test_a_busy_database_shows_a_try_again_page_not_a_crash(tmp_path, monkeypatch):
    import web_client
    from fastapi.testclient import TestClient
    from autoapply.web import make_app
    s, db, _ = make(tmp_path)
    s.raw.pop("_from_example", None)
    web_client.client(s, db)  # makes the sign-in
    c = TestClient(make_app(s, db), raise_server_exceptions=False)
    c.post("/login", data={"email": web_client.EMAIL, "password": web_client.PASSWORD})

    def busy(*a, **k):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(db, "nudge_states", busy)
    r = c.get("/", headers={"accept": "text/html"})
    assert r.status_code == 503 and "busy saving a run" in r.text and "location.reload" in r.text
    assert c.get("/", headers={"accept": "application/json"}).status_code == 503


def test_each_thread_gets_its_own_connection_and_parallel_reads_work(tmp_path):
    """The dashboard serves requests on several threads; one shared connection failed with "bad parameter or other
    API misuse" when two read at once (PR #142's browser tests, 2026-12-14)."""
    db = DB(tmp_path / "a.db")
    for i in range(50):
        db.upsert_job({"id": f"gh:a:{i}", "ats": "greenhouse", "company": "Acme", "title": "AE", "location": "",
                       "url": "u", "apply_url": "u", "description": "x" * 200})
    errors, conns = [], set()

    def work():
        try:
            conns.add(id(db.conn))
            for _ in range(40):
                assert len(db.by_status("new")) == 50
        except Exception as e:  # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=work) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert errors == [] and len(conns) == 8
