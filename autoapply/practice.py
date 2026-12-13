"""Interview practice (2026-12-13): ten minutes, three questions, no AI.

One common question from a sourced bank (practice_questions.yaml) and up to two built from the skills in the postings the
person applied to (learn.found_in, plain patterns). Answers are said out loud with a timer (nothing recorded) or typed; the
self-check is never stored. Kept answers become My stories. Practice minutes count toward the week's "Interview prep" goal,
never toward the work-search log. Feedback from the person's own AI is a separate, opt-in step (feedback()).
Design: monorepo docs/superpowers/specs/2026-12-13-jobsearchpal-interview-practice-design.md."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

BANK = Path(__file__).with_name("practice_questions.yaml")


def bank() -> list[dict]:
    """The common questions, in file order, each with its source's checked date as a date."""
    out = yaml.safe_load(BANK.read_text()) or []
    for q in out:
        c = q["source"].get("checked")
        if isinstance(c, str):
            q["source"] = {**q["source"], "checked": date.fromisoformat(c)}
    return out
