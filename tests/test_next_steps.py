"""Your next step (2026-11-24): the planner's Python engine, held to the golden fixtures the JS engine also runs
(tests/fixtures/next_steps/*.json)."""
import copy
import json
from datetime import date
from pathlib import Path

import pytest

from autoapply import next_steps

FIX = Path(__file__).parent / "fixtures" / "next_steps"
CASES = sorted(FIX.glob("*.json"))


def _facts(patch=None):
    f = copy.deepcopy(next_steps.load_facts())
    for code, fields in ((patch or {}).get("states") or {}).items():
        f["states"][code].update(fields)
    f["steps"] = f["steps"] + list((patch or {}).get("steps") or [])  # extra steps a fixture brings (engine cases)
    return f


def _ids(steps):
    return [s["id"] for s in steps]


@pytest.mark.parametrize("case", CASES, ids=[c.stem for c in CASES])
def test_fixture(case):
    fx = json.loads(case.read_text())
    out = next_steps.plan(fx["answers"], _facts(fx.get("facts_patch")), date.fromisoformat(fx["today"]))
    every = out["today"] + out["find_out"] + [s for g in out["groups"] for s in g["steps"]]
    ex = fx["expect"]
    if "today_ids" in ex:
        assert _ids(out["today"]) == ex["today_ids"]
    if "next_id" in ex:
        assert (out["next"] or {}).get("id") == ex["next_id"]
    for sid, due in (ex.get("due") or {}).items():
        assert next(s for s in every if s["id"] == sid)["due"] == due, sid
    if "find_out_ids" in ex:
        assert _ids(out["find_out"]) == ex["find_out_ids"]
    if "past_ids" in ex:
        assert [s["id"] for s in every if s["past"]] == ex["past_ids"]
    if "state_note_ids" in ex:
        assert [s["id"] for s in every if s["state_note"]] == ex["state_note_ids"]
    for sid in ex.get("state_url_ids") or []:
        assert next(s for s in every if s["id"] == sid)["state_url"]
    for sid in ex.get("includes_ids") or []:
        assert sid in _ids(every), sid
    for sid in ex.get("excludes_ids") or []:
        assert sid not in _ids(every), sid
    assert len(_ids(every)) == len(set(_ids(every))), "a step shows twice"


def test_code_round_trip():
    a = json.loads((FIX / "laid_off_today_ma.json").read_text())["answers"]
    code = next_steps.encode_code(a)
    assert code.startswith("NS1.") and "=" not in code
    assert next_steps.decode_code(code)["state"] == "MA"


@pytest.mark.parametrize("bad", ["", "hello", "NS1.!!!", "NS1." + "e30", "NS2.eyJ2IjoyfQ"])
def test_decode_rejects_garbage(bad):
    with pytest.raises(ValueError):
        next_steps.decode_code(bad)


def test_validate_rejects_v2_unknown_state_and_bad_dates():
    good = json.loads((FIX / "laid_off_today_ma.json").read_text())["answers"]
    for patch in ({"v": 2}, {"state": "ZZ"}, {"last_day": "24/11/2026"}, {"path": "fired"}):
        with pytest.raises(ValueError):
            next_steps.validate_answers({**good, **patch}, next_steps.load_facts()["states"])


def test_every_step_has_source_checked_and_unique_id():
    steps = next_steps.load_facts()["steps"]
    assert len({s["id"] for s in steps}) == len(steps)
    for s in steps:
        if s.get("general"):
            assert "source" not in s, s["id"]  # a general reminder cites nothing rather than a page that doesn't cover it
        else:
            assert s["source"]["url"].startswith("https://") and s["source"]["name"], s["id"]
        assert date.fromisoformat(s["checked"]), s["id"]
        assert s["section"] in next_steps.SECTIONS, s["id"]


def test_gate_needs_official_high_and_fresh():
    f = next_steps.load_facts()
    today = date(2026, 11, 24)
    assert next_steps.state_line(f, "MA", "waiting_week", today)[0]
    for patch in ({"source": "secondary"}, {"confidence": "medium"}, {"checked": "2025-11-01"}):
        g = _facts({"states": {"MA": patch}})
        note, url = next_steps.state_line(g, "MA", "waiting_week", today)
        assert note is None and url


def test_when_values_are_known_words():
    """YAML reads an unquoted 40_54 as the number 4054 (2026-11-24): every age and size in a `when` must be a word the
    engine knows, or the step silently never shows."""
    for s in next_steps.load_facts()["steps"]:
        w = s.get("when") or {}
        assert set(w.get("age_in") or []) <= set(next_steps.AGES), s["id"]
        assert set(w.get("size_in") or []) <= set(next_steps.SIZES), s["id"]
        assert set(w.get("has_all") or []) <= set(next_steps.HAS), s["id"]
        assert set(w.get("has_none") or []) <= set(next_steps.HAS), s["id"]
        assert set(s["path"]) <= set(next_steps.PATHS), s["id"]
        # YAML reads an unquoted yes as True (2026-12-03): the "Yes" answer never matched the non-compete step
        assert set(w.get("noncompete_in") or []) <= {"yes", "no", "unknown"}, s["id"]
        assert w.get("coverage", "any_cover") in ("known", "unknown", "none", "any_cover"), s["id"]
        assert w.get("last_day", "known") in ("known", "unknown"), s["id"]
        d = s.get("due") or {}
        if d:
            assert d["from"] in ("L", "C", "today", "vest", "bonus", "tax_day", "jan31", "fixed"), s["id"]
            assert d["from"] != "fixed" or date.fromisoformat(str(d["date"])), s["id"]
        if s.get("until"):
            assert date.fromisoformat(str(s["until"])), s["id"]  # quoted, so YAML keeps it a string


def test_every_step_carries_its_checked_date_and_the_plan_its_compiled_date():
    """Laws change (Harun, 2026-11-24): the plan says when the rules were compiled, each step when it was checked, and
    a state line its own checked date."""
    a = json.loads((FIX / "state_ma_small_employer.json").read_text())["answers"]
    out = next_steps.plan(a, next_steps.load_facts(), date(2026, 11, 24))
    every = out["today"] + out["find_out"] + [s for g in out["groups"] for s in g["steps"]]
    assert out["facts_checked"] == "2026-12-04"
    assert all(s["checked"] for s in every)
    assert all(s["state_checked"] for s in every if s["state_note"])


def test_audit_2026_12_03_state_lines():
    """The claims audit (2026-12-03): CO's waiting week ended in 2025, VT's in 2017; OH and NE have their own WARN laws."""
    f = next_steps.load_facts()
    today = date(2026, 12, 3)
    assert next_steps.state_line(f, "CO", "waiting_week", today)[0] == "Colorado has no unpaid waiting week."
    assert next_steps.state_line(f, "VT", "waiting_week", today)[0] == "Vermont has no unpaid waiting week."
    assert "60 days" in next_steps.state_line(f, "OH", "state_warn", today)[0]
    assert "90 days" in next_steps.state_line(f, "NE", "state_warn", today)[0]


def test_state_lines_from_the_2026_12_04_research():
    """Harun's research, re-read on official sources (2026-12-04): new severance lines for AL, MS, NM, ND and PR; NV's
    separation leaflet; Tennessee's own WARN law stays hidden because tn.gov and the statute disagree."""
    f = next_steps.load_facts()
    today = date(2026, 12, 4)
    assert "usually doesn't reduce" in next_steps.state_line(f, "AL", "severance_effect", today)[0]
    assert "isn't counted as wages" in next_steps.state_line(f, "PR", "severance_effect", today)[0]
    for code in ("MS", "NM", "ND", "VI"):
        assert next_steps.state_line(f, code, "severance_effect", today)[0]
    assert "NUCS-4139" in next_steps.state_line(f, "NV", "separation_notice", today)[0]
    assert "120 days" in next_steps.state_line(f, "AR", "mini_cobra", today)[0]
    assert next_steps.state_line(f, "TN", "state_warn", today)[0] is None
    assert "rest of that month plus 3 more" in next_steps.state_line(f, "GA", "mini_cobra", today)[0]
    assert "doesn't reduce" in next_steps.state_line(f, "MO", "severance_effect", today)[0]
    for code in ("AL", "AK", "AR", "IA", "VT", "WV", "TX", "PR"):  # separation notices in a statute or rule
        assert next_steps.state_line(f, code, "separation_notice", today)[0]
    assert "since May 2026" in next_steps.state_line(f, "TN", "mini_cobra", today)[0]
    oe = next_steps.state_line(f, "VT", "open_enrollment", today)[0]  # state marketplaces set their own 2027 dates
    assert "December 28, 2026" in oe
    assert "January 31, 2027" in next_steps.state_line(f, "NJ", "open_enrollment", today)[0]
    assert next_steps.state_line(f, "TX", "open_enrollment", today)[0] is None  # HealthCare.gov state: the step's own text
    for code in ("RI", "MD", "ME", "SD"):  # agency guidance only, no statute or rule: stays hidden
        assert next_steps.state_line(f, code, "separation_notice", today)[0] is None


def test_every_has_answer_is_asked_in_the_app():
    """A `has` value the engine knows but the questions never offer is a step nobody can reach (2026-12-03)."""
    page = (Path(__file__).resolve().parents[1] / "autoapply/templates/situation_questions.html").read_text()
    for h in next_steps.HAS:
        assert f"('{h}'," in page, h
    a = next_steps.validate_answers({"v": 1, "path": "laid_off", "has": ["spouse_plan", "federal", "veteran", "dep_care_fsa", "nope"]})
    assert a["has"] == ["spouse_plan", "federal", "veteran", "dep_care_fsa"]
