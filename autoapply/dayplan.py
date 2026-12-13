"""The day plan (Coach checks in, 2026-12-01): what the person said they'd do on a day, written the evening before (or
that morning), ticked by the app when it can see the thing done and by the person otherwise.

Why: planning small, concrete activities and noticing how they went helps mood and search alike (behavioural
activation, the DRIVEN trial), and being asked "how did it go?" about the steps raises follow-through where plain
reminders did not (research/job-search-mental-health-and-the-coach.md). Everything here is plain code: no model reads
or writes a plan. Mood is the person's own one-tap answer and never leaves this database.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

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
    pairs = [(c, "done" in (i or {})) for c, i in ((_clean(i), i) for i in items or []) if c][:MAX_ITEMS]
    clean = [c for c, _ in pairs]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    before = {(i["text"], i["kind"]): i for i in (get(db, day) or {}).get("items", []) if i.get("done")}
    for c, said in pairs:  # an unchanged item keeps its tick when the form saves the plan again (it sends no "done")
        old = before.get((c["text"], c["kind"]))
        if old and not said:
            c["done"], c["done_by"] = True, old.get("done_by")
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


# ---- mood over days --------------------------------------------------------------------------------

def was_rough(db, day: date) -> bool:
    p = get(db, day)
    return bool(p and p["mood"] == "rough")


def rough_recent(db, today: date, last: int = 5) -> int:
    """How many of the last `last` answered days (before today) were rough."""
    ensure(db)
    rows = db.conn.execute("select mood from day_plan where mood is not null and day < ? order by day desc limit ?",
                           (today.isoformat(), last)).fetchall()
    return sum(1 for r in rows if r["mood"] == "rough")


# ---- the Apply choices: roles that fit the resume, ranked by code ---------------------------------

READY = {"filled": "Ready to submit", "prepped": "Materials ready"}


def fit_line(job: dict, search: dict, terms: set[str]) -> str:
    """One plain line from rank.score_parts: what about this role matches the person (no model)."""
    from . import rank
    bits = []
    for label, pts in rank.score_parts(job, search, terms):
        if pts <= 0:
            continue
        if label.startswith("Title has"):
            if "Your title" not in bits:
                bits.append("Your title")
        elif "a level you picked" in label:
            bits.append("a level you picked")
        elif "in common with your resume" in label:
            n = label.split(" ", 1)[0]
            words = label.split(": ", 1)[1] if ": " in label else ""
            bits.append(f"{n} resume word{'' if n == '1' else 's'}" + (f": {words}" if words else ""))
        elif label == "New when scored":
            bits.append("found today")
    return " · ".join(bits)


def apply_choices(db, settings, n: int = 3) -> list[dict]:
    """Up to n roles to apply to tomorrow: ready ones first, then the morning's picks and the best-scored new roles
    (rank.shortlist). One per company; nothing closed, skipped or already sent."""
    from . import people, rank
    search = settings.raw.get("search") or {}
    terms = rank.profile_terms(settings.root)
    seen, out = set(), []

    def add(j: dict, state: str):
        c = rank._norm(j["company"])
        if not c or c in seen or len(out) >= n:
            return
        seen.add(c)
        out.append({"job_id": j["id"], "company": j["company"], "title": j["title"], "location": j.get("location") or "",
                    "state": state, "fit": fit_line(j, search, terms),
                    "know": next((p["name"] for p in people.known_at(db, j["company"], limit=1, known_only=True)), "")})

    for j in db.by_status("filled") + db.by_status("prepped"):
        add(j, READY[j["status"]])
    for j in rank.shortlist(db, settings, n=n + len(seen), skip_companies=()):
        add(j, "Prepared by morning")
    return out


def apply_goal(db, day: date, rough: bool) -> int:
    """How many roles to pick for a day: that day's share of the weekly applications goal (1 to 3), 1 after a rough day."""
    from . import coach, goals
    from .stats import week_start
    if rough:
        return 1
    p = coach.plan(db, week_start(day)) or {}
    n = int(((p.get("per_day") or {}).get(goals.day_name(day)) or {}).get("apps") or 0)
    return max(1, min(3, n))


# ---- tomorrow's suggestions ----------------------------------------------------------------------

def _item(text: str, kind: str, **kw) -> dict:
    return {"text": text, "kind": kind, "job_id": kw.get("job_id"), "person": kw.get("person"),
            "company": kw.get("company"), "task_id": kw.get("task_id"), "done": False, "done_by": None}


def suggest(db, settings, for_day: date, now: datetime) -> list[dict]:
    """The prefilled list for a day's plan (the Apply choices are shown separately): anything with a date first, then
    the weekly plan's share of reaching out, prep and learning, then outreach the coach suggested, then an empty line
    for something that isn't the search. After a rough day: only the dated items and that last line."""
    from . import benefits, coach, goals, stats
    from .web import work_search
    out: list[dict] = []
    for t in benefits.tasks(db):
        if t["due"] and t["due"] <= for_day.isoformat():
            when = "overdue" if t["due"] < for_day.isoformat() else "due " + _fmt(for_day)
            out.append(_item(f"{t['title']} ({when})", "dua" if t["kind"] == "resea" else "other", task_id=t["id"]))
    claim = benefits.claim(settings)
    if claim["certify_day"] and benefits.DAYS[for_day.weekday()] == claim["certify_day"]:
        out.append(_item("Request this week's benefit payment (your claim day)", "dua"))
    ws = settings.raw.get("work_search") or {}
    label, floor = work_search(settings)
    week = stats.week_start(for_day)
    if ws.get("claiming", bool(ws.get("state"))) and floor and for_day.weekday() in (2, 3, 4, 5):  # Wed to Sat
        done = next((w["count"] for w in stats.dua_weeks(db, for_day) if w["start"] == week), 0)
        if done < floor:
            left = floor - done
            name = label if label.isupper() else label.lower()  # "DUA" stays; "Work search" reads mid-sentence
            out.append(_item(f"Log {left} more {name} activit{'y' if left == 1 else 'ies'} to cover this week", "dua"))
    if not was_rough(db, for_day - timedelta(days=1)):
        share = ((coach.plan(db, week) or {}).get("per_day") or {}).get(goals.day_name(for_day)) or {}
        for kind, what in (("reach", "Reaching out"), ("prep", "Interview prep"), ("learn", "Learning")):
            m = int(share.get(kind) or 0)
            if m > 0:
                out.append(_item(f"{what}, {goals.fmt_minutes(m)}", kind))
        from . import coachday
        coachday.ensure(db)
        for r in db.conn.execute("select person, company from outreach where state = 'suggested' and day >= ? "
                                 "order by day desc limit 2", ((now.date() - timedelta(days=1)).isoformat(),)):
            who = r["person"] or ""
            out.append(_item(f"Message {who}" + (f" about {r['company']}" if r["company"] else ""), "reach",
                             person=who, company=r["company"]))
        from . import people as _people  # Coach contacts (2026-12-02): someone you know where you might apply
        named = {i.get("person") for i in out if i["kind"] == "reach"}
        asks = 0
        for c in apply_choices(db, settings):
            k = next((p for p in _people.known_at(db, c["company"], known_only=True) if p["name"] not in named), None)
            if k and asks < 2:
                out.append(_item(f"Ask {k['name']} about {c['company']}", "reach", person=k["name"], company=c["company"]))
                named.add(k["name"])
                asks += 1
    out.append(_item("", "you"))
    return out


def _fmt(d: date) -> str:
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def queued_jobs(db, day: date) -> list[str]:
    """Roles the person chose for a day that still need preparing: the morning run takes these first."""
    p = get(db, day)
    out = []
    for it in (p or {}).get("items") or []:
        if it["kind"] == "apply" and it.get("job_id"):
            j = db.get(it["job_id"])
            if j and j["status"] == "new":
                out.append(j["id"])
    return out


def target_day(now: datetime, evening_at: str = "20:00") -> date:
    """The day a plan made now is for: before 4 am it's today (a late night still plans the coming day), from the
    evening check-in time on it's tomorrow, otherwise today."""
    if now.hour < 4:
        return now.date()
    try:
        h, m = (int(x) for x in str(evening_at).split(":"))
    except ValueError:
        h, m = 20, 0
    return now.date() + timedelta(days=1) if (now.hour, now.minute) >= (h, m) else now.date()


# ---- the Today page: the DUA strip and the Talk to someone card -----------------------------------

TALK_KEY = "talk:last"
TALK_EVERY_DAYS = 14


def dua_strip(db, settings, today: date) -> dict | None:
    """This work-search week and the claim's next dates, for the Today page. None when not claiming."""
    from . import benefits, stats
    from .web import my_state, work_search
    ws = settings.raw.get("work_search") or {}
    if ws.get("claiming", True) is False:
        return None
    label, floor = work_search(settings)
    week = stats.week_start(today)
    done = next((w["count"] for w in stats.dua_weeks(db, today) if w["start"] == week), 0)
    left = max(0, floor - done)
    claim = benefits.claim(settings)
    nxt = next((t for t in benefits.tasks(db) if t["due"]), None)
    run = benefits.runway(settings, my_state(settings), today)
    return {"label": label, "done": done, "floor": floor,
            "left_line": (f"{left} more by Saturday covers this week" if left else "This week is covered"),
            "claim_day": claim["certify_day"] or "",
            "next_step": {"title": nxt["title"], "when": _fmt(date.fromisoformat(nxt["due"]))} if nxt else None,
            "weeks_left": run["left"] if run else None, "weeks_allowed": run["allowed"] if run else None}



def dua_week(db, settings, today: date) -> dict | None:
    """What this work-search week needs, for the sheet the Today tile opens (Harun 2026-12-13): how many more and by
    when, what was logged, what counts in the person's state, and on claim day the week being certified (the one that
    just ended, Sunday to Saturday), first. None when not claiming."""
    from . import benefits, stats
    from .web import my_state
    strip = dua_strip(db, settings, today)
    if not strip:
        return None

    def rows_of(w):
        return [{"date": r["date"], "type": r["type"], "company": r["company"], "position": r["position"],
                 "counts": bool(r["counts"])} for r in (w or {}).get("rows", [])]

    weeks = stats.dua_weeks(db, today)
    start = stats.week_start(today)
    cur = next((w for w in weeks if w["start"] == start), None)
    claim_today = bool(strip["claim_day"]) and benefits.DAYS[today.weekday()] == strip["claim_day"]
    last = None
    if claim_today:
        ls = start - timedelta(days=7)
        lw = next((w for w in weeks if w["start"] == ls), None)
        last = {"start": ls, "end": ls + timedelta(days=6), "count": lw["count"] if lw else 0, "rows": rows_of(lw),
                "zip": f"/dua/{ls.isoformat()}.zip" if lw else ""}
    rule = my_state(settings)
    return {**strip, "start": start, "end": start + timedelta(days=6), "rows": rows_of(cur),
            "left": max(0, strip["floor"] - strip["done"]), "days_left": (start + timedelta(days=6) - today).days,
            "zip": f"/dua/{start.isoformat()}.zip" if cur else "", "claim_today": claim_today, "last": last,
            "rule": {"name": rule["name"], "minimum": rule.get("weekly_minimum"), "varies": bool(rule.get("varies")),
                     "rule": (rule.get("rule") or "").rstrip(". "), "report": (rule.get("report") or "").rstrip(". ")}
            if rule else None,
            "ideas": list(rule.get("counts") or []) if rule and rule.get("counts") else list(benefits.SUGGESTIONS)}


def talk_due(db, today: date, prefs_data: dict) -> bool:
    """Show the Talk to someone card: 3 rough answers among the last 5, not shown in the last 14 days, the coach on.
    Calling it when due records it as shown (once per 14 days; "Not now" is the same)."""
    from . import coach, safety
    if not safety.active(prefs_data, today) or rough_recent(db, today) < 3:
        return False
    last = coach.note(db, TALK_KEY)
    try:
        if last and (today - date.fromisoformat(last)).days < TALK_EVERY_DAYS:
            return False
    except (TypeError, ValueError):
        pass
    coach.set_note(db, TALK_KEY, today.isoformat())
    return True
