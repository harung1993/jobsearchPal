"""Send to Pal (12/7): a browser button that sends the job you're looking at, or every job listed on a search page, to
your Leads. It works on any job site: LinkedIn, Indeed, Glassdoor, Wellfound, Dice, ZipRecruiter, Built In, company
careers pages (Greenhouse, Lever, Ashby, Workday...), anything with a job on it.

The extension (extension/ in the repo, downloaded from Leads > Send from your browser) reads only the page you
pressed it on, in your own signed-in browser, when you press it. Nothing here signs in to a job site or visits one.
It reaches this server with its own key (data/secrets.json, PAL_SEND_KEY), not your password; making a new key
locks out the old one. The key opens only POST /api/send, which can add or update leads and nothing else.

Each role lands as a starred lead with the posting date and applicant count when the page shows them ("Reposted
2 days ago · Over 100 applicants"), so the posted-within window and the few-applicants lift work on it, and the next
run looks for it on the company's own site and hands it to the coach.
"""
from __future__ import annotations

import base64
import hmac
import io
import json
import secrets
import zipfile
from pathlib import Path

KEY = "PAL_SEND_KEY"
PATH = "/api/send"
MAX_JOBS = 60  # one search page's worth
EXT_DIR = Path(__file__).resolve().parent.parent / "extension"


def key(prefs) -> str:
    return prefs.key(KEY) or ""


def new_key(prefs) -> str:
    k = secrets.token_urlsafe(24)
    prefs.set_key(KEY, k)
    return k


def key_ok(prefs, given: str | None) -> bool:
    k = key(prefs)
    return bool(k and given) and hmac.compare_digest(given.encode(), k.encode())


def code(base_url: str, k: str) -> str:
    """One line to paste into the extension: the server's address and the key."""
    return "pal1." + base64.urlsafe_b64encode(json.dumps({"url": base_url.rstrip("/"), "key": k}).encode()).decode().rstrip("=")


def bundle() -> bytes:
    """extension/ as a zip, for Load unpacked."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(EXT_DIR.rglob("*")):
            if p.is_file() and not p.name.startswith("."):
                z.write(p, "send-to-pal/" + p.relative_to(EXT_DIR).as_posix())
    return buf.getvalue()


def _clean(job: dict) -> dict:
    s = lambda k, n: " ".join(str(job.get(k) or "").split())[:n]  # noqa: E731
    return {"company": s("company", 120), "title": s("title", 200), "location": s("location", 120),
            "work_setting": s("work_setting", 20), "pay": s("pay", 80), "url": s("url", 1000),
            "description": str(job.get("description") or "").strip()[:20000], "meta": s("meta", 600)}


def save(db, settings, jobs: list, site: str = "", now=None) -> dict:
    """Saves each job as a starred lead. {"added", "updated", "applied", "skipped", "results": [...]}"""
    from . import leads, paste
    out = {"added": 0, "updated": 0, "applied": 0, "skipped": 0, "results": []}
    for raw in (jobs or [])[:MAX_JOBS]:
        if not isinstance(raw, dict):
            out["skipped"] += 1
            continue
        f = _clean(raw)
        if not (f["company"] and f["title"]) and f["description"]:  # the page didn't say plainly: read it like a paste
            got = paste.read(f["description"])
            f.update({k: f[k] or got.get(k, "") for k in ("company", "title", "location", "work_setting", "pay", "url")})
            f["description"] = got.get("description") or f["description"]
        if not (f["company"] and f["title"]):
            out["skipped"] += 1
            out["results"].append({"result": "skipped", "why": "couldn't tell the company or the title", "title": f["title"]})
            continue
        r = leads.add_pasted(db, settings, f, now=now, source="sent", meta=f["meta"])
        if r["result"] != "applied":
            leads.star_new(db, r["key"])
            from .fresh import stamp
            when = stamp(raw.get("posted_at")) if raw.get("posted_at") else ""  # the page's own data (JobPosting.datePosted)
            if when:
                db.conn.execute("update leads set posted_at = coalesce(nullif(posted_at, ''), ?) where key = ?", (when, r["key"]))
                db.conn.commit()
        out[r["result"]] += 1
        out["results"].append({"result": r["result"], "why": r["why"], "company": f["company"], "title": f["title"],
                               "lead": "/lead/" + r["key"]})
    return out
