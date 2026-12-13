"""Coach moments (2026-12-13): what the coach says first, once a day at most, from the person's own record.

Plain Python, no model. Each moment is an entry in coach_moments.yaml: copy written and checked by a person, the source
it rests on, and approved: false until Harun approves it. A trigger here reads the record and says whether the moment
applies today. The design is in the monorepo's docs/superpowers/specs/2026-12-13-jobsearchpal-coach-mentor-design.md.
Mood answers, day notes and Think-it-through notes may only gate a moment; they are never shown or quoted."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import yaml

LIBRARY = Path(__file__).with_name("coach_moments.yaml")

#: A tip's trigger is one of these stages, most specific first (moments.stage orders them for a person).
STAGES = ("interview_soon", "claim_day", "quiet_week", "long_search", "no_interviews_yet", "early", "any")

#: The only names copy may use in braces; each is filled from the record (fill()).
SLOTS = {"floor", "done", "left", "state", "contact", "company", "n", "day", "task", "when", "label", "sent", "job"}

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
        e.setdefault("once", "day" if e["kind"] == "tip" else "event")
        e.setdefault("priority", 0)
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
    answers = [e for e in replies if e["kind"] in ("interview", "offer", "recruiter")]  # not a receipt, not a no
    first = answers[-1] if len(answers) == 1 and (today - _day(answers[-1]["at"])).days <= 1 else None
    ivs = [r for r in prep.interviews(db, settings.data_dir)
           if _day(r["latest"]) and 0 <= (today - _day(r["latest"])).days <= 7]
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
        "sent_this_week": sum(1 for d in sent_days if d >= week),
        "last_practice": _last_practice(db),
    }


def _last_practice(db) -> date | None:
    from . import practice
    practice.ensure(db)
    row = db.conn.execute("select max(day) from practice_log").fetchone()
    return _day(row[0]) if row and row[0] else None


# ---- one moment a day --------------------------------------------------------------------------------------------

class _Missing(KeyError):
    pass


class _Slots(dict):
    def __missing__(self, k):
        raise _Missing(k)


def _fill(text: str, slots: dict) -> str:
    return str(text or "").format_map(_Slots(slots))


def _when(v) -> str | None:
    d = _day(v)
    return f"{d:%a %b} {d.day}" if d else None


COMPANY_FROM = {"rejection": "rejection", "first_reply": "first_reply", "interview_invite": "interview"}


def _slots(sig: dict, trig: str = "") -> dict:
    """The values copy may use. A slot with no value is left out, so copy that needs it falls back or is skipped.
    {company} comes from the event the moment is about, so a rejection's company never lands in an interview's line."""
    ws = sig.get("ws") or {}
    out = {"floor": ws.get("floor"), "done": ws.get("done"), "left": ws.get("left"),
           "state": (ws.get("rule") or {}).get("name"), "label": ws.get("label"), "contact": sig.get("contact"),
           "company": (sig.get(COMPANY_FROM[trig]) or {}).get("company") if trig in COMPANY_FROM else None,
           "n": sig.get("search_week") or None, "day": ws.get("claim_day"),
           "task": (sig.get("resea") or {}).get("title"), "when": _when((sig.get("resea") or {}).get("due")),
           "sent": sig.get("sent_this_week") or None,
           "job": quote((sig.get("interview") or {}).get("job_id") or "", safe="") if trig == "interview_invite" else None}
    return {k: v for k, v in out.items() if v not in (None, "")}


def render(e: dict, sig: dict, suffix: str) -> dict | None:
    """The entry with its slots filled, or None when its words need something the record doesn't have."""
    slots = _slots(sig, e.get("trigger", ""))
    try:
        title, body, why = _fill(e["title"], slots), _fill(e["body"], slots), _fill(e["why"], slots)
    except _Missing:
        return None
    action = None
    for a in (e.get("action"), (e.get("action") or {}).get("fallback")):
        if not a:
            continue
        try:
            action = {"label": _fill(a["label"], slots), "href": _fill(a["href"], slots)}
            break
        except _Missing:
            continue
    if e.get("action") and action is None:
        return None
    return {"key": f"moment:{e['id']}:{suffix}", "id": e["id"], "title": title, "body": body, "action": action,
            "why": why, "source": e.get("source") or {}}


def _paused(settings, today: date) -> bool:
    from . import safety
    from .prefs import Prefs
    return safety.paused(Prefs(settings.data_dir, settings.raw).data, today)


def today(db, settings, today: date, *, approved_only: bool = True, entries: list | None = None,
          sig: dict | None = None) -> dict | None:
    """Today's moment. Once one is seen on a day, it stays the day's moment (fresh: False); a different one waits for
    tomorrow, so the coach says at most one new thing a day. None when paused or nothing applies."""
    if _paused(settings, today):
        return None
    entries = [e for e in (load() if entries is None else entries)
               if e.get("kind", "moment") == "moment" and (e.get("approved") or not approved_only)]
    if not entries:
        return None
    sig = sig or signals(db, settings, today)
    states = db.nudge_states()
    shown = (states.get(f"moment:day:{today.isoformat()}") or {}).get("state")
    best = None
    for e in sorted(entries, key=lambda e: -int(e.get("priority") or 0)):  # stable: ties keep library order
        fn = TRIGGERS.get(e["trigger"])
        suffix = fn(sig) if fn else None
        if suffix is None:
            continue
        m = render(e, sig, suffix)
        if not m:
            continue
        if shown and m["key"] == shown:
            return {**m, "fresh": False}
        if not shown and m["key"] not in states and best is None:
            best = m
    return {**best, "fresh": True} if best else None


def unseen(db, settings, today_: date, **kw) -> dict | None:
    """Today's moment when the person hasn't seen it yet: what lights the dot on the Coach button."""
    m = today(db, settings, today_, **kw)
    return m if m and m["fresh"] else None


def seen(db, key: str, day: date) -> None:
    """The person opened Coach on this moment: it never comes back as new, and it is the day's moment."""
    db.set_nudge(key, "done")
    db.set_nudge(f"moment:day:{day.isoformat()}", key)


# ---- the work-search week (only while claiming with a weekly number) ---------------------------------------------

def _ws(sig: dict) -> dict | None:
    ws = sig.get("ws")
    return ws if ws and ws.get("floor") else None


def _wk(sig: dict) -> str:
    return sig["ws"]["start"].isoformat()


@trigger
def ws_week_start(sig: dict) -> str | None:
    """Sunday to Tuesday, while the week still needs something: what the week asks for."""
    ws = _ws(sig)
    return _wk(sig) if ws and ws["left"] and sig["weekday"] in (6, 0, 1) else None


@trigger
def ws_claim_day(sig: dict) -> str | None:
    """Claim day: the week being claimed is the one that just ended."""
    ws = _ws(sig)
    return sig["today"].isoformat() if ws and ws.get("claim_today") else None


@trigger
def ws_midweek(sig: dict) -> str | None:
    """Wednesday or Thursday, behind: ask how it's going (process, not outcome)."""
    ws = _ws(sig)
    return _wk(sig) if ws and ws["left"] and sig["weekday"] in (2, 3) else None


@trigger
def ws_friday(sig: dict) -> str | None:
    """Friday or Saturday, behind: did you do one we missed?"""
    ws = _ws(sig)
    return _wk(sig) + ":end" if ws and ws["left"] and sig["weekday"] in (4, 5) else None


@trigger
def ws_covered(sig: dict) -> str | None:
    """The week's number is met: once a week, credit."""
    ws = _ws(sig)
    return _wk(sig) if ws and not ws["left"] else None


@trigger
def resea_soon(sig: dict) -> str | None:
    """A dated step for the claim (RESEA, a seminar, a document) in the next three days: once ahead, once close."""
    r = sig.get("resea")
    if not r or not 0 <= r["days"] <= 3:
        return None
    return f"{r['due']}:{'close' if r['days'] <= 1 else 'ahead'}"


# ---- the mentor: what happened in the search ----------------------------------------------------------------------

@trigger
def rejection(sig: dict) -> str | None:
    """A no from today or yesterday: in the drawer only, never pushed (the research doc: batch no's, never push one)."""
    return sig["rejection"]["id"] if sig.get("rejection") else None


@trigger
def hard_days(sig: dict) -> str | None:
    """Several rough check-in answers lately (only a gate: the answers are never shown). Once a week at most."""
    from .stats import week_start
    return week_start(sig["today"]).isoformat() if sig.get("rough") else None


@trigger
def interview_invite(sig: dict) -> str | None:
    """An interview email came in for an application: once per application."""
    return sig["interview"]["job_id"] if sig.get("interview") else None


@trigger
def quiet_days(sig: dict) -> str | None:
    """Four or more days with nothing logged, after the search has started: once per quiet stretch."""
    n = sig.get("quiet_days") or 0
    return (sig["today"] - timedelta(days=n)).isoformat() if n >= 4 and sig.get("applied") else None


@trigger
def first_reply(sig: dict) -> str | None:
    """The very first reply of the search, from today or yesterday."""
    return sig["first_reply"]["id"] if sig.get("first_reply") else None


@trigger
def long_search(sig: dict) -> str | None:
    """Week 8, 12 and 16 of the search: once each."""
    n = sig.get("search_week") or 0
    return str(n) if n in (8, 12, 16) else None


@trigger
def plan_met(sig: dict) -> str | None:
    """The week's plan is met: once a week."""
    from .stats import week_start
    return week_start(sig["today"]).isoformat() if sig.get("plan_met") else None


def push_line(db, settings, today_: date) -> str:
    """For the morning phone push, only for people with Coach checks in on: the work-search count when the day's moment
    is the midweek or Friday ask. Counts only, never names or plan text (the 12-01 rule for ntfy)."""
    from . import safety
    from .prefs import Prefs
    if not safety.active(Prefs(settings.data_dir, settings.raw).data, today_):
        return ""
    m = today(db, settings, today_)
    if not m or m["id"] not in ("ws-midweek", "ws-friday"):
        return ""
    ws = (signals(db, settings, today_) or {}).get("ws") or {}
    return f"Work search: {ws.get('done', 0)} of {ws.get('floor', 0)} this week."


# ---- tip for today -----------------------------------------------------------------------------------------------

def stage(sig: dict) -> list[str]:
    """Where the person is in the search, most specific first (the order of STAGES); always ends with 'any'."""
    ws = sig.get("ws") or {}
    applied = sig.get("applied") or 0
    on = {"interview_soon": bool(sig.get("interview")), "claim_day": bool(ws.get("claim_today")),
          "quiet_week": (sig.get("quiet_days") or 0) >= 4 and applied > 0,
          "long_search": (sig.get("search_week") or 0) >= 8,
          "no_interviews_yet": applied >= 20 and not sig.get("interview"),
          "early": applied < 10, "any": True}
    return [s for s in STAGES if on[s]]


def tip_for_today(db, settings, today_: date, *, approved_only: bool = True, entries: list | None = None,
                  sig: dict | None = None) -> dict | None:
    """One sourced tip, the same all day: from the most specific stage that has tips, rotating by date. None when paused
    or when no tip is approved."""
    if _paused(settings, today_):
        return None
    tips = [e for e in (load() if entries is None else entries)
            if e.get("kind") == "tip" and (e.get("approved") or not approved_only)]
    if not tips:
        return None
    sig = sig or signals(db, settings, today_)
    for st in stage(sig):
        pool = [t for t in tips if t["trigger"] == st]
        if pool:
            t = pool[today_.toordinal() % len(pool)]
            m = render(t, sig, today_.isoformat())
            if m:
                return m
    return None



@trigger
def practice_weekly(sig: dict) -> str | None:
    """Three or more applications this week and no practice in the last 7 days: once a week (interview practice)."""
    from .stats import week_start
    last = sig.get("last_practice")
    if (sig.get("sent_this_week") or 0) < 3 or (last and (sig["today"] - last).days < 7):
        return None
    return week_start(sig["today"]).isoformat()
