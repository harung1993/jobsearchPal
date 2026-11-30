"""Your strategy: a few lines, in your own words, on where you're aiming and how you'll get in. It sits at the top of the
Your coach page, and the morning coach reads it: its picks, outreach and note serve it, and each day it says in one
line how your record lines up with it and, at most, one change to try. Until you write one, the coach suggests one
from your record and notes; nothing is saved until you press Use this.

Kept in data/strategy.json. Only the person writes it; the coach never changes it.
"""
from __future__ import annotations

import json
from datetime import date

# (key, label, hint shown in the empty field)
FIELDS = [
    ("aim", "Where I'm aiming", "Roles, level, kinds of companies, places. E.g. senior analytics engineer at healthcare or fintech, Boston or remote"),
    ("edge", "What I lead with", "What sets you apart. E.g. 6 years running the data platform for a whole university"),
    ("channels", "How I'll get in", "E.g. referrals first, roles posted in the last 48 hours, 2 notes to hiring managers a week"),
    ("not_now", "Not now", "What to stop or skip. E.g. no contract roles, no 300-applicant postings"),
]
KEYS = [k for k, _, _ in FIELDS]
MAX_CHARS = 400


def _path(settings):
    return settings.data_dir / "strategy.json"


def load(settings) -> dict:
    """{'aim': ..., 'edge': ..., 'channels': ..., 'not_now': ..., 'updated': 'YYYY-MM-DD'}, or {} when none is written."""
    try:
        d = json.loads(_path(settings).read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict):
        return {}
    out = {k: str(d.get(k) or "").strip()[:MAX_CHARS] for k in KEYS}
    if not any(out.values()):
        return {}
    out["updated"] = str(d.get("updated") or "")[:10]
    return out


def save(settings, fields: dict, today: date | None = None) -> dict:
    """Saves the person's strategy. All fields blank clears it (the coach goes back to suggesting one)."""
    out = {k: " ".join(str(fields.get(k) or "").split())[:MAX_CHARS] for k in KEYS}
    p = _path(settings)
    if not any(out.values()):
        p.unlink(missing_ok=True)
        return {}
    out["updated"] = (today or date.today()).isoformat()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1))
    return out


def text(s: dict) -> str:
    """The strategy as the lines the coach reads, or ''."""
    return "\n".join(f"- {label}: {s[k]}" for k, label, _ in FIELDS if s.get(k))


# The search rules shown with the strategy. They are Settings (data/settings.json), shared with Settings > Daily run,
# so the daily run's ranking, the Fresh tab and the company-site lookup all follow them.
RULE_WINDOWS = [(24, "Last 24 hours"), (48, "Last 48 hours"), (0, "Any time")]


def rules(settings) -> dict:
    from .fresh import settings_of
    from .prefs import Prefs
    o = settings_of(Prefs(settings.data_dir, settings.raw).data)
    return {"hours": o["hours"], "company_first": o["company_first"]}


def rules_text(r: dict) -> str:
    when = f"only roles posted in the last {r['hours']} hours" if r.get("hours") else "roles posted any time"
    return f"- Search rules: {when}" + ("; the company's own careers site first" if r.get("company_first") else "")
