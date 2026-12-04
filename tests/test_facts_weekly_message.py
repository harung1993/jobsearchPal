"""Weekly facts check, part 4a: the one Discord message Harun reads (2026-12-04)."""
from datetime import date

from tools.facts_weekly.message import failure, quiet, render

ROWS = [
    {"where": "states/NJ/open_enrollment", "outcome": "no_change", "what": "NJ open enrollment: date confirmed, checked date moved", "urgent": False},
    {"where": "states/DC/url", "outcome": "fix", "what": "DC work search: link moved (new official page found)", "urgent": True},
    {"where": "states/TN/state_warn", "outcome": "needs_harun", "what": "TN WARN", "why": "statute and tn.gov disagree"},
]
ITEMS = [{"kind": "changed_ok"}] * 4 + [{"kind": "broken"}]


def test_render_exact_shape():
    text = render(ITEMS, ROWS, "https://github.com/palStack-io/jobsearchPal/pull/120", date(2026, 12, 7))
    assert text.splitlines() == [
        "Planner facts, week of Dec 7: 2 changes, 1 urgent",
        "  Urgent  DC work search: link moved (new official page found)",
        "          NJ open enrollment: date confirmed, checked date moved",
        "  For info: 4 pages changed, every detail still on them",
        "  Needs you: TN WARN (statute and tn.gov disagree)",
        "  PR: https://github.com/palStack-io/jobsearchPal/pull/120",
        "React ✅ to publish everywhere, ❌ to close it.",
    ]


def test_render_keeps_lines_short():
    rows = [{"where": "x", "outcome": "fix", "what": "A" * 300, "urgent": False}]
    assert all(len(line) <= 120 for line in render([], rows, "https://x/pull/1", date(2026, 12, 7)).splitlines())


def test_quiet_and_failure_lines():
    assert quiet(316, 0) == "Planner check: 316 sources, nothing changed"
    assert quiet(316, 3) == "Planner check: 316 sources, nothing changed, 3 changed pages still say the same"
    assert failure("Claude login expired") == "Planner check did not run: Claude login expired"


def test_render_fits_one_discord_message():
    rows = [{"where": f"x{i}", "outcome": "fix", "what": f"Line {i} " + "a" * 100, "urgent": False} for i in range(60)]
    text = render([], rows, "https://github.com/palStack-io/jobsearchPal/pull/1", date(2026, 12, 7))
    assert len(text) <= 1900
    assert "more in the PR" in text and text.splitlines()[-1].startswith("React ✅")
    assert "PR: https://github.com/palStack-io/jobsearchPal/pull/1" in text
