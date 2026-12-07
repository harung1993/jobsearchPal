"""What your search is telling us: up to four plain cards for the Today page, from this install's own record.

Plain Python, no model. Counts before percentages, never a promise (VOICE.md rules 2 and 7). Each card names where
its numbers come from and links to the page with the detail. Nothing here is a market figure."""
from __future__ import annotations

from datetime import date

from . import stats

MAX_CARDS = 4


def _n(k: int, one: str, many: str) -> str:
    return f"{k} {one if k == 1 else many}"


def cards(db, today: date | None = None, floor: int = 3) -> list[dict]:
    """[{"k": eyebrow, "t": title, "m": one or two lines, "href": ..., "a": link text}], biggest signal first.
    Empty before the first application: the section then says what it will show."""
    d = stats.detail(db, today or date.today(), floor=floor)
    applied = d.get("applied", 0)
    if not applied:
        return []
    out: list[dict] = []
    head = stats.headline(d)
    out.append({"k": "Your record", "t": head["lead"], "m": head["more"], "href": "/stats", "a": "Open Stats"})

    platforms = [p for p in d.get("platforms") or [] if p["applied"] >= 3 and p["name"] != "Not recorded"]
    best = max(platforms, key=lambda p: (p["responded"] / p["applied"], p["responded"]), default=None)
    if best and best["responded"]:
        rest = [p for p in platforms if p is not best]
        quiet = min(rest, key=lambda p: p["responded"] / p["applied"], default=None)
        m = f"{best['responded']} of the {best['applied']} you sent there got an answer."
        if quiet and quiet["responded"] / quiet["applied"] < best["responded"] / best["applied"]:
            m += f" {quiet['name']}: {quiet['responded']} of {quiet['applied']}."
        out.append({"k": "Where replies come from", "t": f"{best['name']} answers you most", "m": m,
                    "href": "/stats?tab=sources", "a": "See by platform"})

    wait = d.get("median_wait")
    if wait is not None:
        t = "Replies come fast or not at all" if wait <= 7 else f"Replies take about {_n(wait, 'day', 'days')}"
        out.append({"k": "Timing", "t": t,
                    "m": f"Half the answers you've had came within {_n(wait, 'day', 'days')} of applying. "
                         "A quiet week after that is common, and it isn't about you.",
                    "href": "/stats?tab=pipeline", "a": "See reply times"})

    viac, ivs = d.get("contact_interviews") or 0, d.get("interviews") or 0
    if viac and ivs and not head["lead"].startswith("People you know"):
        out.append({"k": "People", "t": f"People you know were behind {viac} of your {_n(ivs, 'interview', 'interviews')}",
                    "m": "An hour reaching out tends to count more than an hour of applying.",
                    "href": "/dua?tab=people#people", "a": "Open People"})
    return out[:MAX_CARDS]
