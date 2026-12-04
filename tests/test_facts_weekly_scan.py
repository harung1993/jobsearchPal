"""Weekly facts check, part 3: the scan that decides what, if anything, Claude needs to look at (2026-12-04)."""
from datetime import date
from pathlib import Path

from tools.facts_weekly.fetch import Page
from tools.facts_weekly.scan import needs_claude, scan
from tools.facts_weekly.sources import collect
from tools.facts_weekly.store import Store

ROOT = Path(__file__).resolve().parents[1]
MON = date(2026, 12, 7)           # ISO week 50: not a "list the unreadable pages" week
AR = next(u for u, refs in collect(ROOT).items() if any(r.where == "states/AR/mini_cobra" for r in refs))


def fetcher(overrides=None, text="Official page. You have 120 days to choose."):
    overrides = overrides or {}

    def get(url):
        kind, body = overrides.get(url, ("ok", text))
        return Page(url, 200 if kind == "ok" else 503, url, body if kind == "ok" else "", kind)
    return get


def kinds(items, kind):
    return [i for i in items if i["kind"] == kind]


def test_first_run_flags_nothing_changed(tmp_path):
    items = scan(ROOT, Store(tmp_path), MON, fetcher())
    assert not kinds(items, "changed_ok") and not kinds(items, "anchor_missing") and not kinds(items, "broken")
    assert not needs_claude(items)


def test_changed_page_keeping_anchors_is_info_only(tmp_path):
    scan(ROOT, Store(tmp_path), MON, fetcher())
    items = scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("ok", "New layout. You have 120 days to choose. More.")}))
    assert [i["url"] for i in kinds(items, "changed_ok")] == [AR]
    assert not needs_claude(items)


def test_changed_page_losing_an_anchor_goes_to_claude(tmp_path):
    scan(ROOT, Store(tmp_path), MON, fetcher())
    items = scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("ok", "Official page. You have 90 days to choose.")}))
    lost = kinds(items, "anchor_missing")
    assert len(lost) == 1 and lost[0]["url"] == AR and "states/AR/mini_cobra" in lost[0]["where"]
    assert "120 days" in lost[0]["detail"]
    assert lost[0]["urgent"] is True       # AR mini-COBRA is shown today
    assert needs_claude(items)


def test_an_anchor_the_page_never_had_is_not_lost(tmp_path):
    scan(ROOT, Store(tmp_path), MON, fetcher(text="Official page, no numbers."))
    items = scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("ok", "Official page, no numbers. Updated.")},
                                                    text="Official page, no numbers."))
    assert not kinds(items, "anchor_missing")


NEXT = date(2026, 12, 14)


def test_broken_needs_two_weeks(tmp_path):
    scan(ROOT, Store(tmp_path), MON, fetcher())
    assert not kinds(scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("gone", "")})), "broken")
    assert not kinds(scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("gone", "")})), "broken")   # same week again
    items = scan(ROOT, Store(tmp_path), NEXT, fetcher({AR: ("gone", "")}))
    assert [i["url"] for i in kinds(items, "broken")] == [AR] and needs_claude(items)
    assert not kinds(scan(ROOT, Store(tmp_path), NEXT, fetcher()), "broken")   # back: the count resets


def test_two_errors_in_a_row_are_broken_too(tmp_path):
    scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("error", "")}))
    assert [i["url"] for i in kinds(scan(ROOT, Store(tmp_path), NEXT, fetcher({AR: ("error", "")})), "broken")] == [AR]


def test_a_bot_wall_week_resets_the_count(tmp_path):
    scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("error", "")}))
    scan(ROOT, Store(tmp_path), NEXT, fetcher({AR: ("blocked", "")}))
    assert not kinds(scan(ROOT, Store(tmp_path), date(2026, 12, 21), fetcher({AR: ("error", "")})), "broken")


def test_a_bot_wall_is_never_broken(tmp_path):
    for _ in range(4):
        items = scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("blocked", "")}))
    assert not kinds(items, "broken") and not needs_claude(items)


def test_unreadable_listed_every_fourth_week(tmp_path):
    assert not kinds(scan(ROOT, Store(tmp_path), MON, fetcher({AR: ("blocked", "")})), "unreadable")
    week52 = date(2026, 12, 21)
    assert [i["url"] for i in kinds(scan(ROOT, Store(tmp_path), week52, fetcher({AR: ("blocked", "")})), "unreadable")] == [AR]


def test_until_passing(tmp_path):
    items = scan(ROOT, Store(tmp_path), date(2027, 1, 5), fetcher())
    passing = kinds(items, "date_passing")
    assert any("steps/open-enrollment-2027" in i["where"] for i in passing)
    assert any("states/VT/open_enrollment" in i["where"] for i in passing)
    assert needs_claude(items)
    assert not kinds(scan(ROOT, Store(tmp_path), MON, fetcher()), "date_passing")


def test_old_from_status(tmp_path):
    items = scan(ROOT, Store(tmp_path), date(2027, 11, 15), fetcher())
    assert kinds(items, "old") and needs_claude(items)


def test_a_fetch_that_raises_counts_as_an_error(tmp_path):
    def bad(url):
        if url == AR:
            raise RuntimeError("browser crashed")
        return fetcher()(url)
    scan(ROOT, Store(tmp_path), MON, bad)
    assert [i["url"] for i in kinds(scan(ROOT, Store(tmp_path), NEXT, bad), "broken")] == [AR]
