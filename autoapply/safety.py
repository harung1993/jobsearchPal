"""The crisis screen and the coach's pause (Coach checks in, 2026-12-01).

Once the coach asks how a day went, someone will sometimes write something serious. Every free-text field the
person fills (the day plan, the weekly plan, the look-back, Think it through) goes through screen() before it is
saved. A match shows a fixed card written by a person (templates/_crisis.html): it says this is an app, names 988 and
911, and offers to pause the coach. No model ever writes that reply, and matched text never goes into a model's digest.

A word list misses things and catches a few false positives. That trade is accepted and stated in docs/faq.md; the
list follows the 988 Lifeline's and clinician chatbot-guardrail sources (research/job-search-mental-health-and-the-coach.md).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

PATTERNS = [
    r"\bsuicid\w*",
    r"\bkill(?:ing)?\s+my\s*self\b",
    r"\b(?:want|wanting|wanna|going|gonna|ready|rather|should|deserve|wish)\s+(?:to\s+)?die\b",
    r"\b(?:want|wanting|wanna)\s+(?:to\s+)?be\s+dead\b",
    r"\b(?:want|wanting|wanna|going|gonna|ready)\s+(?:to\s+)?end\s+it\b(?!\s+(?:with|by|on|at|for|early|there|here))",
    r"\bcan'?t\s+(?:go\s+on|keep\s+going|do\s+this\s+anymore)(?=\s*(?:$|[.!,;?]|anymore|like\s+this))",
    r"\bhang(?:ing)?\s+my\s*self\b",
    r"\bjump(?:ing)?\s+off\s+(?:a|the)\s+(?:bridge|building|roof|cliff)\b",
    r"\bunalive\w*",
    r"(?:^|\s)kms(?=$|[\s.!,?])",
    r"\bwish\s+i\s+(?:was|were)\s+dead\b",
    r"\bif\s+i\s+(?:was|were)\s+dead\b",
    r"\b(?:don'?t|do\s+not)\s+(?:want\s+to|wanna)\s+(?:be\s+alive|live|exist|wake\s+up)\b",
    r"\bbetter\s+off\s+(?:dead|without\s+me)\b",
    r"\bend\s+(?:my\s+life|it\s+all)\b",
    r"\b(?:take|taking)\s+my\s+(?:own\s+)?life\b",
    r"\b(?:hurt|harm|cut|burn)(?:ing)?\s+my\s*self\b",
    r"\bself[\s-]?harm\w*",
    r"\boverdos\w*",
    r"\bno\s+(?:reason|point)\s+(?:to|in)\s+(?:keep\s+)?(?:live|living|go\s+on|going\s+on)\b",
    r"\bnot\s+worth\s+living\b",
]
_RE = re.compile("|".join(PATTERNS))
SHOWN_KEY = "crisis:last"


def screen(text: str | None) -> bool:
    """True when the text reads like thoughts of suicide or self-harm."""
    if not text:
        return False
    t = " ".join(str(text).lower().replace("’", "'").split())
    return bool(_RE.search(t))


def record_shown(db, now: datetime) -> bool:
    """Note that the crisis card was shown. False when it was shown less than an hour ago (show it once, not on
    every save)."""
    from . import coach
    last = coach.note(db, SHOWN_KEY)
    try:
        if last and now - datetime.fromisoformat(last) < timedelta(minutes=60):
            return False
    except (TypeError, ValueError):
        pass
    coach.set_note(db, SHOWN_KEY, now.isoformat(timespec="minutes"))
    return True


def paused(prefs_data: dict, today: date) -> bool:
    until = str(prefs_data.get("coach_paused_until") or "")
    try:
        return date.fromisoformat(until) >= today
    except ValueError:
        return False


def active(prefs_data: dict, today: date) -> bool:
    """The coach checks in: the person turned it on and hasn't paused it."""
    return bool(prefs_data.get("coach_checks_in")) and not paused(prefs_data, today)


def pause(prefs, days: int = 7, today: date | None = None) -> str:
    """Pause every push and ask until a date (inclusive); the daily run keeps going."""
    until = ((today or date.today()) + timedelta(days=max(1, min(int(days), 60)))).isoformat()
    prefs.data["coach_paused_until"] = until
    prefs.save()
    return until


def resume(prefs) -> None:
    prefs.data["coach_paused_until"] = ""
    prefs.save()
