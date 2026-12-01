"""Runs scripts/daily.sh on a schedule inside Docker, where there's no crontab.

  DAILY_AT=06:30   local time (set TZ, e.g. America/New_York)
  DAILY_DAYS=1-5   ISO weekdays, Monday=1: "1-5", "1,3,5" or "1-7"

Each run's output goes to data/cron.log, like the crontab setup.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path


def parse_days(spec: str) -> set[int]:
    days: set[int] = set()
    for part in (spec or "1-5").split(","):
        a, _, b = part.strip().partition("-")
        days.update(range(int(a), int(b or a) + 1))
    return {d for d in days if 1 <= d <= 7}


def next_run(now: datetime, at: str, days: set[int]) -> datetime:
    h, m = (int(x) for x in at.split(":"))
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if t <= now:
        t += timedelta(days=1)
    while t.isoweekday() not in days:
        t += timedelta(days=1)
    return t


def evening_settings(root: Path) -> str | None:
    """The evening check-in time when the coach checks in (Settings > Daily run), else None. Read on every pass, so a
    new time applies without a restart."""
    import json
    import re
    try:
        d = json.loads((root / "data" / "settings.json").read_text())
    except (OSError, ValueError):
        return None
    if not d.get("coach_checks_in"):
        return None
    at = str(d.get("evening_at") or "")
    return at if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at) else "20:00"


def next_job(now: datetime, at: str, days: set[int], evening_at: str | None) -> tuple[datetime, str]:
    """The sooner of the next daily run and (when on) the next evening check-in. The evening command itself decides
    whether tomorrow is a search day."""
    t = (next_run(now, at, days), "daily")
    if evening_at:
        e = next_run(now, evening_at, set(range(1, 8)))
        if e < t[0]:
            t = (e, "evening")
    return t


def plan_changed(root: Path, now: datetime, at: str, days: set[int], t: datetime, kind: str) -> bool:
    """Whether the next job moved while waiting (the evening turned on or off, or its time changed)."""
    return next_job(now, at, days, evening_settings(root)) != (t, kind)


def main():
    root = Path(__file__).resolve().parent.parent
    at, days = os.environ.get("DAILY_AT", "06:30"), parse_days(os.environ.get("DAILY_DAYS", "1-5"))
    while True:
        t, kind = next_job(datetime.now(), at, days, evening_settings(root))
        print(f"next {kind} run {t:%a %b %-d %H:%M}", flush=True)
        while (left := (t - datetime.now()).total_seconds()) > 0:
            time.sleep(min(left, 300))  # wake up now and then so clock changes don't drift us
            if plan_changed(root, datetime.now(), at, days, t, kind):
                break  # the evening was turned on or off, or its time changed: work out the next job again
        else:
            cmd = ["bash", str(root / "scripts" / "daily.sh")] if kind == "daily" else ["autoapply", "evening", "--push"]
            with open(root / "data" / "cron.log", "a") as log:
                subprocess.run(cmd, cwd=root, stdout=log, stderr=subprocess.STDOUT)


if __name__ == "__main__":
    sys.exit(main())
