"""The evening's words (Coach checks in, 2026-12-01): how today went, the push lines and the thanks after saving.

Plain code: no model writes any of this. Counts go up, nothing is ever "missed", and a quiet day is allowed
(VOICE.md rules 2, 6, 7 and 13; the phrase bank there has every line below). Push text goes through ntfy.sh, a third
party, so it carries counts only: never plan text, names, companies or mood.
"""
from __future__ import annotations

from datetime import date, datetime

from . import dayplan

QUIET = ["A quiet day. That's allowed.", "Nothing logged today, and that's fine. Rest counts too."]
THANKS = ["Saved. Tomorrow has a shape now.", "Saved. That's tomorrow sorted; the rest of tonight is yours.",
          "Saved. One step at a time is how searches move."]
THANKS_ROUGH = ["Saved. A bad day is a bad day. Tomorrow can be small.",
                "Saved. Today was hard; tomorrow only needs one thing."]


def _rotate(lines: list[str], day: date) -> str:
    return lines[day.toordinal() % len(lines)]


def how_today(db, settings, day: date) -> str:
    """One counting-up line about the day. Undone items are never listed; they come back as suggestions."""
    p = dayplan.refresh_done(db, settings, day)
    done, total = dayplan.counts(p)
    if total:
        names = [i["text"] for i in p["items"] if i.get("done")]
        lead = (" and ".join(names) + ": done. ") if 0 < len(names) <= 2 else ""
        if done == total:
            return f"{lead}You did all {total} you planned."
        if done:
            return f"{lead}You did {done} of the {total} you planned, and {'it counts' if done == 1 else 'they count'}."
    k = dayplan._activities_on(db, day)
    if k:
        return f"You logged {k} work-search activit{'y' if k == 1 else 'ies'} today."
    return _rotate(QUIET, day)


def push_evening(db, day: date) -> str:
    """The evening push: counts only."""
    done, _ = dayplan.counts(dayplan.get(db, day))
    if done:
        return f"You did {done} thing{'' if done == 1 else 's'} today. What's tomorrow?"
    return "A quiet day. That's allowed. What's one thing for tomorrow?"


def push_morning_ask() -> str:
    return "What's today's plan? It takes a minute."


def thanks(day: date, rough: bool) -> str:
    return _rotate(THANKS_ROUGH if rough else THANKS, day)


def should_ask(db, prefs_data: dict, now: datetime) -> bool:
    """Ask for a plan: the coach checks in, isn't paused, and the day being planned has no items yet."""
    from . import safety
    if not safety.active(prefs_data, now.date()):
        return False
    p = dayplan.get(db, dayplan.target_day(now, prefs_data.get("evening_at") or "20:00"))
    return not (p and p["items"])


def asks_tonight(db, now: datetime, daily_days: set[int]) -> bool:
    """Whether tomorrow is a search day: one of this week's plan days when the person set them, else a daily-run day
    (ISO weekdays, Monday=1)."""
    from datetime import timedelta

    from . import coach, goals
    from .stats import week_start
    tomorrow = now.date() + timedelta(days=1)
    days = (coach.plan(db, week_start(tomorrow)) or {}).get("days") or []
    if days:
        return goals.day_name(tomorrow) in days
    return tomorrow.isoweekday() in daily_days


def paused_now(settings, today: date | None = None) -> bool:
    from . import safety
    from .prefs import Prefs
    return safety.paused(Prefs(settings.data_dir, settings.raw).data, today or date.today())


def run(db, settings, push: bool, now: datetime, send=None, sync=None, topic: str = "",
        daily_days: set[int] | None = None) -> str:
    """The evening pass, plain code: read the mail first so today's count is current, tick what was done, then (when
    the coach checks in, isn't paused, tomorrow is a search day and has no plan yet) send the counts-only push.
    Returns what happened: "off", "paused", "rest day", "planned", "no topic" or "sent"."""
    from . import safety
    from .prefs import Prefs
    data = Prefs(settings.data_dir, settings.raw).data
    if not data.get("coach_checks_in"):
        return "off"
    if safety.paused(data, now.date()):
        return "paused"
    if sync:
        try:
            sync()
        except Exception as e:  # noqa: BLE001  a mail hiccup must not stop the evening ask
            db.log_run("evening", False, f"mail sync: {e}"[:300])
    dayplan.refresh_done(db, settings, now.date())
    if daily_days is not None and not asks_tonight(db, now, daily_days):
        return "rest day"
    if not should_ask(db, data, now):
        return "planned"
    if not push:
        return "ready"
    if not topic or not send:
        return "no topic"
    send(push_evening(db, now.date()))
    return "sent"
