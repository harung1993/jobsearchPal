"""Check a form without filling it (2026-12-02): the morning run reads every field and works out each answer, types
nothing, and the person's Open it ready to send does the one real fill."""
import pytest

from autoapply.fillers import base, fill
from test_fillers import PROFILE, base_url, labels, pdfs  # noqa: F401  (fixtures)


@pytest.fixture
def no_typing(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a check must not type into the form")
    monkeypatch.setattr(base, "_set_one", boom)
    monkeypatch.setattr(base.Pace, "between", boom)
    monkeypatch.setattr(base.Pace, "read", boom)


@pytest.mark.parametrize("form, ats, answers", [
    ("gh/", "greenhouse", {"Why do you want to work here?": "Semantic layers."}),
    ("lever", "lever", {"Which of these tools have you used?": ["dbt", "Snowflake"]}),
])
def test_check_reports_what_a_fill_would(base_url, pdfs, tmp_path, form, ats, answers):  # noqa: F811
    plan = {"url": f"{base_url}/{form}", "ats": ats, "files": pdfs, "answers": answers}
    real = fill(plan, PROFILE, tmp_path / "real")
    import autoapply.fillers.base as b
    saved = b._set_one
    try:
        b._set_one = lambda *a, **k: (_ for _ in ()).throw(AssertionError("typed"))
        checked = fill(plan, PROFILE, tmp_path / "check", check_only=True)
    finally:
        b._set_one = saved
    assert checked.checked_only is True and real.checked_only is False
    assert labels(checked.filled) == labels(real.filled)
    assert labels(checked.held) == labels(real.held)
    assert labels(checked.unanswered) == labels(real.unanswered)
    assert checked.as_dict()["checked_only"] is True


def test_check_never_types_or_waits(base_url, pdfs, tmp_path, no_typing):  # noqa: F811
    plan = {"url": f"{base_url}/gh/", "ats": "greenhouse", "files": pdfs, "answers": {"Why do you want to work here?": "x"}}
    r = fill(plan, PROFILE, tmp_path, check_only=True)
    assert "Resume/CV" in labels(r.filled)


def test_check_still_sees_a_closed_posting(base_url, pdfs, tmp_path):  # noqa: F811
    r = fill({"url": f"{base_url}/gh-closed/", "ats": "greenhouse", "files": pdfs}, PROFILE, tmp_path, check_only=True)
    assert r.closed


def test_check_catches_an_answer_the_form_has_no_option_for():
    """A choice the form doesn't offer is an error in the check too, as _set_one would report it."""
    combo = {"kind": "combobox", "options": ["United States", "Canada"]}
    assert base._check_one(combo, "Mars") and base._check_one(combo, "United States") is None
    assert base._check_one({"kind": "combobox", "options": []}, "Boston, MA") is None  # type-to-search: can't check ahead
    sel = {"kind": "select", "options": ["Yes", "No"]}
    assert base._check_one(sel, "Maybe") and base._check_one(sel, "yes") is None
    boxes = {"kind": "checkbox", "options": [{"text": "dbt"}, {"text": "Snowflake"}]}
    assert base._check_one(boxes, ["dbt", "Excel"]) and base._check_one(boxes, ["dbt"]) is None
