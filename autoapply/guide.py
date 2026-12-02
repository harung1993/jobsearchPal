"""First-run guidance (2026-12-02): what the person has already been shown, and the Getting started list.

The tours, tips and sheets come from palstack-guide-kit (vendored in `palstack_guide_kit/` and
`static/vendor/palstack-guide-kit/<version>/`; never edit those copies). This module keeps the kit's saved state in
`data/guide.json` (one account per install) and decides what the Getting started list shows.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date
from pathlib import Path

from .palstack_guide_kit import palstack_guide as kit

KIT_VERSION = kit.VERSION
#: Bump when a picture in static/guide-art changes: static files are cached for a year, so the link must change too.
ART_VERSION = "1"
FILE = "guide.json"

#: Every tour or card the app can mark as seen. A page tour's key is "tour:<page>".
KEYS = ("tour:today", "tour:job", "tour:worksearch", "tour:people", "tour:resume", "card:first-morning")


def load(data_dir: Path) -> dict:
    """The saved state, or the empty one (a missing or broken file never breaks a page)."""
    try:
        return kit.state(json.loads((Path(data_dir) / FILE).read_text()))
    except (OSError, ValueError):
        return kit.state(None)


def save(data_dir: Path, state: dict) -> None:
    """Write the state atomically, so a crash mid-write never leaves half a file."""
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".guide-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(kit.state(state), f)
        os.replace(tmp, d / FILE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def first_read(data_dir: Path, ready: bool, today: str | None = None, used: bool = False) -> dict:
    """The state, seeding it once for an install that was set up before the guide existed: every tour counts as
    seen and the Getting started list is hidden, so updating doesn't replay everything. The "?" still replays.
    `used`: the install has found jobs before. It counts as old even when setup reads as unfinished today (an AI login
    that expired, say); a new install has no jobs until its first run, by which time this file exists."""
    if (Path(data_dir) / FILE).exists():
        return load(data_dir)
    if not ready and not used:
        # A new install: write the empty state now, so finishing setup later doesn't look like an old install.
        state = kit.state(None)
        save(data_dir, state)
        return state
    state = kit.mark_all_seen(kit.state(None), KEYS, today or date.today().isoformat())
    state["checklist_hidden"] = True
    save(data_dir, state)
    return state


#: The Getting started list, in the order a new person does things. Titles are the person's words, not ours.
ITEMS = (
    ("resume", "Add your resume", "/welcome?step=1"),
    ("profile", "Add your name and email", "/welcome?step=2"),
    ("interests", "Choose the jobs to look for", "/welcome?step=3"),
    ("agent", "Connect your AI", "/welcome?step=4"),
    ("gmail", "Connect your email (optional)", "/welcome?step=5"),
    ("sent", "Send your first application", "/#ready-h"),
)
NEEDED = ("resume", "profile", "interests", "agent", "sent")


def checklist(status: dict, sent: bool) -> list[dict]:
    """Items for the kit's Getting started list, ticked from real records; empty once everything needed is done."""
    done = {k: bool((status.get("steps") or {}).get(k, {}).get("done")) for k, _, _ in ITEMS}
    done["sent"] = bool(sent)
    if all(done[k] for k in NEEDED):
        return []
    return [{"key": k, "title": t, "done": done[k], "href": href} for k, t, href in ITEMS]


def has_jobs(db) -> bool:
    """Has this install ever found a job (so it was in use before the guide arrived)?"""
    return db.conn.execute("select 1 from jobs limit 1").fetchone() is not None


def router(settings, db, read_only):
    """`GET/PUT /api/guide` (behind the app's sign-in, like every route)."""
    from . import setup

    def _status():
        return setup.status(settings, os.environ)

    def _load():
        # The public demo looks set up, but every visitor is new there: read it as fresh and never write.
        if read_only():
            return load(settings.data_dir)
        return first_read(settings.data_dir, ready=_status()["ready"], used=has_jobs(db))

    def _checklist():
        return checklist(_status(), sent=bool(db.by_status("submitted")))

    return kit.fastapi_router(_load, lambda st: save(settings.data_dir, st), KEYS, checklist=_checklist,
                              read_only=read_only)
