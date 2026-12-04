"""What Harun's reaction means right now (2026-12-04). Pure: n8n hands in the facts, this answers one word.

wait | remind | close | void | ask_other_work | ship | missed_run"""
from __future__ import annotations

from datetime import datetime, timedelta

OK, NO = "✅", "❌"
REMIND_AFTER = timedelta(days=3)
MISSED_AFTER = timedelta(days=8)


def decide(pending: dict, reactions: dict, pr: dict | None, live: dict, now: datetime) -> str:
    last = pending.get("last_run")
    if last and now - datetime.fromisoformat(last) > MISSED_AFTER and pending.get("missed_alerted") != last:
        return "missed_run"
    if not pending.get("pr") or pending.get("shipping"):
        return "wait"         # nothing asked, or a ship is running (it moves the head and closes the PR itself)
    if pending.get("failed"):
        return "close" if reactions.get(NO) else "wait"   # a failed ship waits for a person
    if reactions.get(NO):
        return "close"
    if reactions.get(OK):
        if not pr or pr.get("state") != "open" or pr.get("head") != pending.get("head"):
            return "void"     # the PR changed (or closed) since the message Harun saw
        if pending.get("waiting_for") == "other_work":
            return "ship"     # Harun said yes to shipping it together
        if (live.get("jsp_main") != live.get("batch_base") or live.get("jsp_demo") != live.get("jsp_main")
                or live.get("site_main") != live.get("site_prod")):
            return "ask_other_work"
        return "ship"
    if not pending.get("reminded") and now - datetime.fromisoformat(pending["asked"]) >= REMIND_AFTER:
        return "remind"
    return "wait"
