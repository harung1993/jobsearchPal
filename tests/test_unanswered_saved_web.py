"""Still unanswered (2026-12-15): an answer you give there shows again after Save, counts as answered, and an "If yes..."
follow-up doesn't hold up sending when the answer above it was No."""
import json

from test_finish_here_web import ON, _health, _setup
from autoapply import preflight

NONCOMPETE = "Are you currently bound by a noncompete agreement?"
WHEN = "If yes or unsure, when does each restriction end?"


def _report(db):
    db.update("manual:gh", report_json={"filled": [], "held": [], "errors": [], "unanswered": [
        {"label": NONCOMPETE, "required": False, "options": ["Yes", "No", "Unsure"]},
        {"label": WHEN, "required": True}]})


def test_saved_answer_shows_and_follow_up_does_not_block(tmp_path, monkeypatch):
    _health(monkeypatch)
    db, c, _ = _setup(tmp_path, ON)
    _report(db)
    r = c.post("/job/manual:gh", data={"action": "save", "ans::" + NONCOMPETE: "No"}, follow_redirects=False)
    assert r.status_code == 303
    html = c.get("/job/manual:gh").text
    assert "<option selected>No</option>" in html and "saved" in html
    assert "only if it applies" in html
    assert "required question unanswered" not in html


def test_preflight_counts_saved_answers_and_skips_follow_ups():
    report = {"unanswered": [{"label": "Start date?", "required": True}, {"label": WHEN, "required": True}]}
    assert [u["label"] for u in preflight.still_open(report, {})] == ["Start date?"]
    assert preflight.still_open(report, {"answers": {"Start date?": "January"}}) == []
    assert preflight.follow_up("If so, please explain") and not preflight.follow_up("Iffy question")
