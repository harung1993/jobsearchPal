"""Coach moments (2026-12-13): what the coach says first, once a day at most, from the person's own record.

Plain Python, no model. Each moment is an entry in coach_moments.yaml: copy written and checked by a person, the source
it rests on, and approved: false until Harun approves it. A trigger here reads the record and says whether the moment
applies today. The design is in the monorepo's docs/superpowers/specs/2026-12-13-jobsearchpal-coach-mentor-design.md.
Mood answers, day notes and Think-it-through notes may only gate a moment; they are never shown or quoted."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Callable

import yaml

LIBRARY = Path(__file__).with_name("coach_moments.yaml")

#: A tip's trigger is one of these stages, most specific first (moments.stage orders them for a person).
STAGES = ("interview_soon", "claim_day", "quiet_week", "long_search", "no_interviews_yet", "early", "any")

#: The only names copy may use in braces; each is filled from the record (fill()).
SLOTS = {"floor", "done", "left", "state", "contact", "company", "n", "day", "task", "when", "label"}

#: name -> function(signals) returning the event's key suffix when the moment applies today, else None.
TRIGGERS: dict[str, Callable[[dict], str | None]] = {}


def trigger(fn: Callable[[dict], str | None]) -> Callable[[dict], str | None]:
    TRIGGERS[fn.__name__] = fn
    return fn


def load(path: Path | None = None) -> list[dict]:
    """Every entry in the library, in file order, with its source's checked date as a date."""
    entries = yaml.safe_load((path or LIBRARY).read_text()) or []
    for e in entries:
        src = e.setdefault("source", {})
        if isinstance(src.get("checked"), str):
            src["checked"] = date.fromisoformat(src["checked"])
        e.setdefault("kind", "moment")
        e.setdefault("once", "event")
        e.setdefault("approved", False)
    return entries
