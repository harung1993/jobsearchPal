"""Weekly facts check, part 1: every source link and the details (anchors) each line rests on (2026-12-04)."""
import shutil
from pathlib import Path

from tools.facts_weekly.anchors import anchors, missing
from tools.facts_weekly.sources import collect

ROOT = Path(__file__).resolve().parents[1]


def _copy(tmp_path):
    (tmp_path / "autoapply").mkdir()
    for name in ("next_steps.yaml", "work_search_states.yaml"):
        shutil.copy(ROOT / "autoapply" / name, tmp_path / "autoapply" / name)
    return tmp_path


def test_collect_finds_urls_in_every_field(tmp_path):
    refs = collect(_copy(tmp_path))
    assert "https://unemployment.dc.gov/page/work-search-requirements-0" in refs
    assert any(r.where == "states/NV/separation_notice" for v in refs.values() for r in v)
    assert all(not u.endswith((".", ",", ";")) for u in refs)
    assert len(refs) >= 250


def test_collect_keeps_the_line_people_see(tmp_path):
    refs = collect(_copy(tmp_path))
    nv = [r for v in refs.values() for r in v if r.where == "states/NV/separation_notice"][0]
    assert "NUCS-4139" in nv.text and nv.file == "work_search_states.yaml"


def test_anchors():
    a = anchors("Choose a plan by December 15, 2026 for cover from January 1; within 120 days; form NUCS-4139; "
                "$1,033 a week; § 50-1-2")
    assert {"december 15 2026", "january 1", "120 days", "nucs-4139", "$1033", "50-1-2"} <= a


def test_missing_normalizes_case_spacing_and_commas():
    assert missing({"120 days", "$1033"}, "You have 120 Days ... $1,033") == set()
    assert missing({"nucs-4139"}, "Form NUCS 4140") == {"nucs-4139"}
    assert missing({"nucs-4139"}, "Form NUCS 4139 (rev)") == set()
    assert missing({"december 15 2026"}, "by Dec. 15, 2026") == set()


def test_anchors_skip_ordinary_words_next_to_numbers():
    a = anchors("If you're at least 40, you have 21 days. Make at least two verifiable work search contacts each week; "
                "10% withheld; form UIB-1241A and DD 214")
    assert {"21 days", "two verifiable"} - a == {"two verifiable"}  # 'two verifiable' is not a count noun
    assert {"21 days", "10%", "uib-1241a", "dd-214"} <= a
    assert not {x for x in a if x.startswith(("least-", "at-", "have-"))}


def test_anchors_count_words():
    assert "two contacts" not in anchors("two verifiable contacts")
    assert "three job contacts" in anchors("Make three job contacts a week")


def test_a_state_agency_link_carries_its_work_search_rule(tmp_path):
    refs = collect(_copy(tmp_path))
    dc = [r for v in refs.values() for r in v if r.where == "states/DC/url"][0]
    assert "two" in dc.text.lower() and "contacts" in dc.text.lower()
