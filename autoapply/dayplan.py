"""The day plan (Coach checks in, 2026-12-01): what the person said they'd do on a day, written the evening before (or
that morning), ticked by the app when it can see the thing done and by the person otherwise.

Why: planning small, concrete activities and noticing how they went helps mood and search alike (behavioural
activation, the DRIVEN trial), and being asked "how did it go?" about the steps raises follow-through where plain
reminders did not (research/job-search-mental-health-and-the-coach.md). Everything here is plain code: no model reads
or writes a plan. Mood is the person's own one-tap answer and never leaves this database.
"""
from __future__ import annotations

import json
from datetime import date, datetime

SCHEMA = """
create table if not exists day_plan (   -- one plan per day: items as JSON, the evening's mood answer about that day
  day text primary key, items text, mood text, made_at text, made_from text, checked_in_at text
);
"""

KINDS = ("apply", "reach", "prep", "learn", "dua", "you", "other")
MOODS = ("rough", "ok", "good")
MAX_ITEMS = 8
MAX_TEXT = 120
TIMED = {"reach": "reach", "prep": "prep", "learn": "learn"}  # plan kind -> weekly goal it credits when ticked


def ensure(db) -> None:
    db.conn.executescript(SCHEMA)


def _row(db, day: date):
    ensure(db)
    return db.conn.execute("select * from day_plan where day = ?", (day.isoformat(),)).fetchone()


def get(db, day: date) -> dict | None:
    r = _row(db, day)
    if not r:
        return None
    try:
        items = json.loads(r["items"] or "[]")
    except ValueError:
        items = []
    return {"day": r["day"], "items": items, "mood": r["mood"], "made_at": r["made_at"], "made_from": r["made_from"],
            "checked_in_at": r["checked_in_at"]}


def _clean(item: dict) -> dict | None:
    text = " ".join(str(item.get("text") or "").split())[:MAX_TEXT]
    if not text:
        return None
    kind = item.get("kind") if item.get("kind") in KINDS else "other"
    tid = item.get("task_id")
    return {"text": text, "kind": kind, "job_id": item.get("job_id") or None, "person": item.get("person") or None,
            "company": item.get("company") or None, "task_id": int(tid) if str(tid or "").isdigit() else None,
            "done": bool(item.get("done")), "done_by": item.get("done_by") if item.get("done") else None}


def _write(db, day: date, items: list[dict]) -> None:
    db.conn.execute("update day_plan set items = ? where day = ?", (json.dumps(items), day.isoformat()))
    db.conn.commit()


def save(db, day: date, items: list[dict], made_from: str) -> dict:
    """Replace the day's items; a plan saved again keeps its mood and when it was first made."""
    clean = [c for c in (_clean(i) for i in items or []) if c][:MAX_ITEMS]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if _row(db, day):
        db.conn.execute("update day_plan set items = ?, made_from = ? where day = ?",
                        (json.dumps(clean), made_from, day.isoformat()))
    else:
        db.conn.execute("insert into day_plan (day, items, made_at, made_from) values (?, ?, ?, ?)",
                        (day.isoformat(), json.dumps(clean), now, made_from))
    db.conn.commit()
    return get(db, day)


def set_mood(db, day: date, mood: str | None) -> None:
    if mood is not None and mood not in MOODS:
        raise ValueError(mood)
    if not _row(db, day):
        save(db, day, [], "evening")
    db.conn.execute("update day_plan set mood = ?, checked_in_at = ? where day = ?",
                    (mood, datetime.now().strftime("%Y-%m-%d %H:%M"), day.isoformat()))
    db.conn.commit()


def counts(plan: dict | None) -> tuple[int, int]:
    items = (plan or {}).get("items") or []
    return sum(1 for i in items if i.get("done")), len(items)


def _activities_on(db, day: date) -> int:
    from . import stats
    return sum(1 for w in stats.dua_weeks(db, day) for r in w["rows"] if r["date"] == day and r.get("counts"))


def _auto_done(db, item: dict, day: date) -> bool:
    from . import benefits, coach
    d = day.isoformat()
    if item["kind"] == "apply" and item.get("job_id"):
        j = db.get(item["job_id"])
        return bool(j and j["status"] == "submitted" and str(j.get("submitted_at") or "")[:10] == d)
    if item["kind"] == "reach":
        who, co = coach._norm(item.get("person") or ""), coach._norm(item.get("company") or "")
        if not (who or co):
            return False
        for c in coach.contacts(db):
            if str(c.get("at") or "")[:10] == d and ((who and coach._norm(c["name"]) == who) or
                                                      (co and coach._norm(c.get("company") or "") == co)):
                return True
        from . import coachday
        coachday.ensure(db)
        for r in db.conn.execute("select person, company, changed from outreach where state = 'sent'"):
            if str(r["changed"] or "")[:10] == d and ((who and coach._norm(r["person"] or "") == who) or
                                                       (co and coach._norm(r["company"] or "") == co)):
                return True
        return False
    if item["kind"] == "dua":
        return _activities_on(db, day) > 0
    if item.get("task_id"):
        return any(t["id"] == item["task_id"] and t["done"] for t in benefits.tasks(db, include_done=True))
    return False


def refresh_done(db, settings, day: date) -> dict | None:
    """Tick what the app can see was done on the day. A tap is never undone here."""
    p = get(db, day)
    if not p:
        return None
    changed = False
    for it in p["items"]:
        if it.get("done"):
            continue
        if _auto_done(db, it, day):
            it["done"], it["done_by"] = True, "auto"
            changed = True
    if changed:
        _write(db, day, p["items"])
    return p


def tick(db, day: date, index: int, done: bool) -> dict:
    """The person ticks or unticks an item. Reaching out, prep and learning credit that day's weekly-goal time."""
    from . import goals
    p = get(db, day)
    if not p or not 0 <= index < len(p["items"]):
        raise IndexError(index)
    it = p["items"][index]
    it["done"], it["done_by"] = bool(done), ("tap" if done else None)
    _write(db, day, p["items"])
    if done and it["kind"] in TIMED:
        goals.mark_done(db, day, TIMED[it["kind"]])
    return p
