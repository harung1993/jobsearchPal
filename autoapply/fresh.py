"""Fresh roles with less competition: when a role was posted, and how many people have applied, where a source says.

With layoffs up, a posting can get hundreds of applications in its first days, so the newest roles and the ones
with few applicants are the best bets. Settings > Daily run sets a window ("posted in the last 48 hours") and an
applicant cap; the daily run's ranking and the Leads page's Fresh tab use both.

Posting dates come from every source that sends one (most do; see POSTED_FIELDS in the README). Applicant counts
only come from text that shows them: LinkedIn alert emails ("Be an early applicant") and pasted LinkedIn posts
("Over 100 applicants", "37 applicants"). No public job API gives a count, and we don't sign in to LinkedIn to read
it, so a role with no count is "unknown" and is never dropped for it.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

WINDOWS = [(0, "Any time"), (24, "Last 24 hours"), (48, "Last 48 hours"), (72, "Last 3 days"), (168, "Last week")]
APPLICANT_CAPS = [(0, "No cap"), (25, "25 or fewer"), (50, "50 or fewer"), (100, "100 or fewer")]
EARLY = -1  # "Be an early applicant": LinkedIn's own badge for a role that few people have applied to yet


def _local(dt: datetime) -> datetime:
    """Naive local time, the way found_at and first_seen are kept."""
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def parse_when(v) -> datetime | None:
    """A source's posting date as naive local time: epoch seconds or milliseconds, ISO 8601, or an RFC 2822 date
    (RSS). None when there's nothing usable."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit()):
            n = float(v)
            if n <= 0:
                return None
            return _local(datetime.fromtimestamp(n / 1000 if n > 1e11 else n, tz=timezone.utc))
        s = str(v).strip()
        if re.match(r"\d{4}-\d{2}-\d{2}", s):
            s = s.replace("Z", "+00:00")
            s = re.sub(r"(\.\d{6})\d+", r"\1", s)  # some APIs send nanoseconds
            return _local(datetime.fromisoformat(s))
        return _local(parsedate_to_datetime(s))
    except (ValueError, TypeError, OverflowError, OSError, IndexError):
        return None


def stamp(v) -> str:
    """parse_when as the 'YYYY-MM-DD HH:MM:SS' text the database keeps, or ''."""
    dt = parse_when(v)
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else ""


AGO = re.compile(r"\b(?:posted\s+|reposted\s+)?(\d+|an?|one)\+?\s*(minute|min|hour|hr|day|week|month)s?\s+ago\b", re.I)
JUST = re.compile(r"\b(just posted|posted today|new today|posted just now)\b", re.I)


def age_from_text(text: str, now: datetime | None = None) -> datetime | None:
    """When a role was posted, from words like "3 hours ago", "Reposted 2 days ago" or "Just posted"."""
    now = now or datetime.now()
    m = AGO.search(text or "")
    if m:
        n = 1 if m.group(1).lower() in ("a", "an", "one") else int(m.group(1))
        unit = m.group(2).lower()
        hours = {"minute": 1 / 60, "min": 1 / 60, "hour": 1, "hr": 1, "day": 24, "week": 168, "month": 720}[unit]
        return now - timedelta(hours=n * hours)
    if JUST.search(text or ""):
        return now
    return None


APPLICANTS = re.compile(r"\b(over|more than|among the first)?\s*([\d,]+)\+?\s+applicants?\b", re.I)
EARLY_RX = re.compile(r"\bbe an early applicant\b|\bearly applicant\b", re.I)


def applicants_from_text(text: str) -> int | None:
    """How many people applied, from posting or alert text. "Over 100 applicants" -> 101, "Among the first 25
    applicants" -> 25, "Be an early applicant" -> EARLY. None when the text doesn't say."""
    m = APPLICANTS.search(text or "")
    if m:
        n = int(m.group(2).replace(",", ""))
        return n + 1 if (m.group(1) or "").lower() in ("over", "more than") else n
    if EARLY_RX.search(text or ""):
        return EARLY
    return None


def applicants_label(n) -> str:
    if n is None or n == "":
        return ""
    n = int(n)
    if n == EARLY:
        return "early applicant"
    if n > 100:
        return "100+ applicants"
    return f"{n} applicant{'' if n == 1 else 's'}"


def competition(n) -> str:
    """'low', 'medium', 'high' or '' (unknown)."""
    if n is None or n == "":
        return ""
    n = int(n)
    if n == EARLY or n <= 25:
        return "low"
    return "medium" if n <= 100 else "high"


def posted(job: dict) -> datetime | None:
    """When the role was posted, or when we first saw it if the source didn't say. A daily search sees most roles
    within a day of posting, so first-seen is a fair stand-in (a board added today is the exception)."""
    for k in ("posted_at", "found_at", "first_seen"):
        try:
            v = str(job.get(k) or "")[:19]
            if v:
                return datetime.fromisoformat(v)
        except ValueError:
            continue
    return None


def age_hours(job: dict, now: datetime | None = None) -> float | None:
    p = posted(job)
    return None if p is None else max(0.0, ((now or datetime.now()) - p).total_seconds() / 3600)


def age_label(job: dict, now: datetime | None = None) -> str:
    h = age_hours(job, now)
    if h is None:
        return ""
    guess = "" if job.get("posted_at") else " (first seen)"
    if h < 1:
        return "under an hour ago" + guess
    if h < 48:
        return f"{int(h)}h ago" + guess
    return f"{int(h // 24)} days ago" + guess


def settings_of(prefs_data: dict) -> dict:
    """{'hours': window or 0, 'max_applicants': cap or 0, 'favor_few': bool} from Settings (data/settings.json)."""
    def num(k):
        try:
            return max(0, int(prefs_data.get(k) or 0))
        except (TypeError, ValueError):
            return 0
    return {"hours": num("fresh_hours"), "max_applicants": num("max_applicants"),
            "favor_few": bool(prefs_data.get("favor_few_applicants", True)),
            "company_first": bool(prefs_data.get("company_first", True))}


DIRECT = ("greenhouse", "lever", "ashby", "workable", "smartrecruiters", "workday", "manual")


def on_company_site(row: dict) -> bool:
    """A board job straight from the company's careers site, or a lead already found there (apply_url)."""
    if row.get("kind") == "lead":
        return bool(row.get("apply_url") or row.get("job_id"))
    return (row.get("ats") or "") not in ("feed", "")


def why_not(job: dict, opts: dict, now: datetime | None = None) -> str:
    """Why a role is outside the window or over the cap ("" = it's in). Unknown dates and counts always pass."""
    h = age_hours(job, now)
    if opts.get("hours") and h is not None and h > opts["hours"]:
        return f"posted {age_label(job, now)}, outside your {opts['hours']}-hour window"
    n = job.get("applicants")
    cap = opts.get("max_applicants")
    if cap and n not in (None, "") and int(n) != EARLY and int(n) > cap:
        return f"{applicants_label(n)}, over your cap of {cap}"
    return ""


def score_part(job: dict) -> tuple[str, float] | None:
    """The ranking lift or drop for how crowded a role is, when a source says."""
    n = job.get("applicants")
    if n in (None, ""):
        return None
    c, lbl = competition(n), applicants_label(n)
    return {"low": (f"Few applicants so far ({lbl})", 1.5), "medium": (f"Some competition ({lbl})", 0.0),
            "high": (f"Crowded: {lbl}", -1.5)}[c]


def listing(db, settings, hours: int = 48, max_applicants: int = 0, now: datetime | None = None,
            company_first: bool = True) -> list[dict]:
    """Every open role posted inside the window, from job boards and feeds (new jobs) and from alert emails and
    pastes (leads not tracked yet). With company_first, roles on the company's own careers site come first; then
    fewest applicants (known low counts, then unknown, then crowded), then newest. Read only."""
    from . import leads
    from .rank import Applied
    from .prefs import Prefs
    now = now or datetime.now()
    opts = {"hours": hours, "max_applicants": max_applicants}
    applied = Applied(db, int(Prefs(settings.data_dir, settings.raw).data.get("reapply_after_days", 90) or 0))
    out = []
    for j in db.by_status("new"):
        if why_not(j, opts, now) or applied.why(j["company"], j["title"], j.get("apply_url") or j.get("url")):
            continue
        out.append({"kind": "job", "id": j["id"], "ats": j["ats"], "company": j["company"], "title": j["title"], "location": j["location"],
                    "url": j.get("url") or j.get("apply_url"), "source": j["ats"] if j["ats"] != "feed" else j["id"].split(":")[0],
                    "posted_at": j.get("posted_at"), "found_at": j.get("found_at"), "applicants": j.get("applicants"),
                    "score": j.get("score")})
    for r in leads.rows(db):
        if r["job_id"] or r["status"] not in ("new", "starred"):
            continue
        if why_not(r, opts, now) or applied.why(r["company"], r["title"], r["url"]):
            continue
        out.append({"kind": "lead", "key": r["key"], "apply_url": r.get("apply_url"), "company": r["company"], "title": r["title"], "location": r["location"],
                    "url": r.get("apply_url") or r["url"], "source": r["source"], "posted_at": r.get("posted_at"),
                    "first_seen": r["first_seen"], "applicants": r.get("applicants"), "score": r.get("score")})
    rank = {"low": 0, "": 1, "medium": 2, "high": 3}
    for r in out:
        r["age"] = age_label(r, now)
        r["age_h"] = age_hours(r, now)
        r["crowd"] = competition(r.get("applicants"))
        r["applicants_label"] = applicants_label(r.get("applicants"))
        r["direct"] = on_company_site(r)
    out.sort(key=lambda r: (company_first and not r["direct"], rank[r["crowd"]], r["age_h"] if r["age_h"] is not None else 1e9, -(r.get("score") or 0)))
    return out
