"""Coach moments (2026-12-13): the library of what the coach says first, and the engine that picks one a day."""
import re
import string
from datetime import date, timedelta

from autoapply import moments

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def _slots(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text or "") if f}


def _copy(e: dict) -> list[str]:
    a = e.get("action") or {}
    fb = a.get("fallback") or {}
    return [e.get("title", ""), e.get("body", ""), e.get("why", ""), a.get("label", ""), fb.get("label", "")]


def test_library_entries_are_well_formed():
    entries = moments.load()
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))
    for e in entries:
        assert e["kind"] in ("moment", "tip"), e["id"]
        assert e["trigger"] in (moments.TRIGGERS if e["kind"] == "moment" else moments.STAGES), e["id"]
        assert isinstance(e["priority"], int) and e["title"] and e["body"] and e["why"], e["id"]
        assert e["once"] in ("event", "day", "week"), e["id"]
        assert isinstance(e["approved"], bool), e["id"]
        for t in _copy(e):
            assert _slots(t) <= moments.SLOTS, (e["id"], _slots(t) - moments.SLOTS)


def test_approved_entries_have_a_fresh_source():
    for e in moments.load():
        if not e["approved"]:
            continue
        src = e["source"]
        assert src["name"] and str(src["url"]).startswith("https://"), e["id"]
        assert date.today() - src["checked"] <= timedelta(days=365), e["id"]


def test_no_emoji_and_one_exclamation_at_most():
    for e in moments.load():
        text = " ".join(_copy(e))
        assert not EMOJI.search(text), e["id"]
        assert text.count("!") <= 1, e["id"]
