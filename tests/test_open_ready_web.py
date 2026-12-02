"""Open it ready to send (2026-12-02): with the server's browser on, the job page fills the form once, when you open it,
and shows the job site's emailed code beside it. With it off, the job page is as it was."""
import re

from test_finish_here_web import ON, _health, _setup


def _bar(html):
    return html[html.index('aria-label="Review and decide"'):html.index("</form>", html.index('aria-label="Review and decide"'))]


def test_box_on_offers_open_it_ready_to_send(tmp_path, monkeypatch):
    _health(monkeypatch)
    _, c, _ = _setup(tmp_path, ON)
    bar = _bar(c.get("/job/manual:gh").text)
    assert "Open it ready to send" in bar and 'value="open"' in bar
    assert 'value="submit"' not in bar and 'value="refill"' not in bar
    assert 'value="save"' in bar


def test_box_off_keeps_todays_page(tmp_path):
    _, c, _ = _setup(tmp_path)
    bar = _bar(c.get("/job/manual:gh").text)
    assert "Open it ready to send" not in bar
    assert 'value="submit"' in bar and 'value="refill"' in bar


def test_box_down_keeps_todays_page(tmp_path, monkeypatch):
    _health(monkeypatch, ok=False)
    _, c, _ = _setup(tmp_path, ON)
    assert "Open it ready to send" not in _bar(c.get("/job/manual:gh").text)


def test_save_keeps_answers_without_filling(tmp_path, monkeypatch):
    import json
    _health(monkeypatch)
    db, c, _ = _setup(tmp_path, ON)
    from autoapply import web
    monkeypatch.setattr(web, "fill", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Save must not fill")))
    r = c.post("/job/manual:gh", data={"action": "save", "ans::Why here?": "Because."}, follow_redirects=False)
    assert r.status_code == 303
    assert db.get("manual:gh")["status"] == "filled"


def test_opening_starts_a_code_watcher_when_an_inbox_is_connected(tmp_path, monkeypatch):
    _health(monkeypatch)
    monkeypatch.setenv("GMAIL_USER", "me@example.org")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
    _, c, fake = _setup(tmp_path, ON)
    c.post("/finish-here/manual:gh", follow_redirects=False)
    from autoapply.codes import Watcher
    assert isinstance(fake.watcher, Watcher) and fake.watcher.job["company"] == "Acme"


def test_opening_without_an_inbox_has_no_watcher(tmp_path, monkeypatch):
    _health(monkeypatch)
    monkeypatch.delenv("GMAIL_USER", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    _, c, fake = _setup(tmp_path, ON)
    c.post("/finish-here/manual:gh", follow_redirects=False)
    assert fake.watcher is None


def test_viewer_shows_the_code_card_and_the_no_inbox_line(tmp_path, monkeypatch):
    _health(monkeypatch)
    _, c, fake = _setup(tmp_path, ON)
    fake.st.update(state="ready", inbox=True, code=None)
    html = c.get("/finish-here/manual:gh").text
    assert 'id="fh-code"' in html and "Put it in the form" in html
    fake.st.update(inbox=False)
    html = c.get("/finish-here/manual:gh").text
    assert "Check your email" in html


def test_open_keeps_unsaved_edits_then_opens(tmp_path, monkeypatch):
    import json
    _health(monkeypatch)
    from autoapply import preflight
    monkeypatch.setattr(preflight, "for_job", lambda *a, **k: [])
    db, c, fake = _setup(tmp_path, ON)
    r = c.post("/job/manual:gh", data={"action": "open", "ans::Why here?": "Because I build these."}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/finish-here/")
    assert json.loads(db.get("manual:gh")["plan_json"])["answers"]["Why here?"] == "Because I build these."
    job_id, plan, _ = fake.started[-1]
    assert job_id == "manual:gh" and plan["answers"]["Why here?"] == "Because I build these."


def test_open_is_held_while_something_must_be_fixed(tmp_path, monkeypatch):
    _health(monkeypatch)
    from autoapply import preflight
    stop = [{"group": "Resume", "name": "over two pages", "ok": False, "hard": True, "detail": ""}]
    monkeypatch.setattr(preflight, "for_job", lambda *a, **k: stop)
    db, c, fake = _setup(tmp_path, ON)
    html = c.get("/job/manual:gh").text
    bar = _bar(html)
    assert re.search(r'value="open"[^>]*disabled', bar)
    r = c.post("/job/manual:gh", data={"action": "open"}, follow_redirects=False)
    assert r.status_code == 303 and "/finish-here/" not in r.headers["location"]
    assert not fake.started


def test_a_checked_form_says_answered_not_filled(tmp_path):
    db, c, _ = _setup(tmp_path)
    db.update("manual:gh", report_json={"checked_only": True, "filled": [{"label": "Name", "value": "Sam", "source": "profile"}],
                                        "held": [], "unanswered": [], "errors": []}, screenshot=str(tmp_path / "blank.png"))
    (tmp_path / "blank.png").write_bytes(b"\x89PNG")
    html = c.get("/job/manual:gh").text
    assert ">Answered <b>1</b>" in html and ">Filled <b>" not in html
    assert 'id="shot"' not in html  # a picture of the empty form would look like the filled one
