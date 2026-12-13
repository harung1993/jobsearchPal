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


# ---- what the coach notices --------------------------------------------------------------------------------------

REPLY_KINDS = ("interview", "rejected", "offer", "recruiter", "confirmed")


def _day(v) -> date | None:
    try:
        return date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def signals(db, settings, today: date) -> dict:
    """Facts the triggers read, all from this install's own record. Read only."""
    from . import benefits, coach, dayplan, goals, prep
    from .stats import week_start
    jobs = db.by_status("submitted")
    sent_days = sorted(d for d in (_day(j["submitted_at"]) for j in jobs) if d and d <= today)
    events = [e for e in db.events() if _day(e["at"]) and _day(e["at"]) <= today]
    replies = [e for e in events if e["kind"] in REPLY_KINDS]
    people = coach.contacts(db)
    activity = sent_days + [_day(e["at"]) for e in replies] + [d for d in (_day(c["at"]) for c in people) if d and d <= today]
    last = max(activity) if activity else None

    def company(e: dict) -> str:
        j = db.get(e["job_id"]) if e.get("job_id") else None
        return (j or {}).get("company") or str(e.get("sender") or "").split(" <")[0]

    rej = next((e for e in replies if e["kind"] == "rejected" and (today - _day(e["at"])).days <= 1), None)
    first = replies[-1] if len(replies) == 1 and (today - _day(replies[-1]["at"])).days <= 1 else None
    ivs = prep.interviews(db, settings.data_dir)
    nxt = next((t for t in benefits.tasks(db) if _day(t["due"]) and 0 <= (_day(t["due"]) - today).days <= 3), None)
    week = week_start(today)
    return {
        "today": today, "weekday": today.weekday(),
        "ws": dayplan.dua_week(db, settings, today),
        "applied": len(sent_days),
        "quiet_days": (today - last).days if last else 0,
        "rejection": {"id": rej["id"], "company": company(rej)} if rej else None,
        "first_reply": {"id": first["id"], "company": company(first), "kind": first["kind"]} if first else None,
        "interview": {"job_id": ivs[0]["job"]["id"], "company": ivs[0]["job"]["company"]} if ivs else None,
        "search_week": ((today - sent_days[0]).days // 7 + 1) if sent_days else 0,
        "plan_met": bool(goals.week_view(db, week, today).get("met")),
        "resea": {"title": nxt["title"], "due": str(nxt["due"])[:10], "days": (_day(nxt["due"]) - today).days} if nxt else None,
        "rough": dayplan.rough_recent(db, today) >= 3,
        "contact": (people[0]["name"] or "").split()[0] if people and people[0]["name"] else "",
    }
