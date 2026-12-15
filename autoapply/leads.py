"""Leads: every role that job-alert emails (LinkedIn, Indeed and others) mention, kept so you can sort and
prioritize them later. Only a couple a day get tailored; the rest wait here instead of being forgotten.

Parsing is plain Python on the alert's text part: LinkedIn and Indeed list each job as a few short lines
(title, company, location, sometimes salary) ending with "View job: <url>". No model is needed.
"""
from __future__ import annotations

import email
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import alerts

NOISE = re.compile(r"actively hiring|connection|alumni|apply with|easy apply|promoted|your job alert|^hi\b|^hello\b|"
                   r"work setting:|^new\b.*\bjobs?\b|matches your|be an early applicant|^view job|^apply now|^\W*$|"
                   r"easily apply|responsive employer|urgently hiring|^jobs are based on|^salaries estimated|"
                   r"\bago$|just posted|\bapplicants?\b", re.I)  # age and applicant lines (fresh.py reads them)
SEPARATOR = re.compile(r"^-{5,}$|^_{5,}$|^={5,}$")
VIEW = re.compile(r"^(?:view job|view this job|see job|apply now)\s*:?\s*(https?://\S+)", re.I)
# Indeed's multi-job digest: no label, just the job's tracking link on its own line under each block.
BARE = re.compile(r"^(https?://(?:www\.)?indeed\.com/(?:pagead/clk|rc/clk|viewjob|m/viewjob)\S*)$", re.I)
SCHEMA = """
create table if not exists leads (
  key text primary key,            -- company|title, normalised: the same role from LinkedIn and Indeed is one lead
  title text, company text, location text, salary text, url text, source text,
  first_seen text, last_seen text, seen integer default 1,
  score real default 0, status text default 'new', job_id text
);
"""


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def key(company: str, title: str) -> str:
    return f"{_norm(company)}|{_norm(title)}"


def plain_text(raw: bytes) -> str:
    msg = email.message_from_bytes(raw)
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() == "text/plain" and not part.get_filename():
            return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
    return ""


def source_of(addr: str) -> str:
    a = (addr or "").lower()
    for name in ("linkedin", "indeed", "glassdoor", "ziprecruiter", "builtin", "wellfound", "dice", "higheredjobs"):
        if name in a:
            return {"linkedin": "LinkedIn", "builtin": "Built In", "ziprecruiter": "ZipRecruiter", "higheredjobs": "HigherEdJobs"}.get(name, name.capitalize())
    return a.split("@")[-1] or "email"


def _is_linkedin(url: str) -> bool:
    """The link's host is linkedin.com or a subdomain (not just "linkedin.com" somewhere in the text)."""
    host = (urlsplit(url).hostname or "").lower()
    return host == "linkedin.com" or host.endswith(".linkedin.com")


HIRING = re.compile(r"(?i)^(.{2,80}?) is hiring\b")


def parse(text: str, now: datetime | None = None) -> list[dict]:
    """Jobs from an alert's plain text: the short lines just above each "View job: <url>". Each also gets posted_at
    ("2 days ago", "Just posted", counted back from `now`, the email's time) and applicants ("Be an early applicant",
    "37 applicants") when the alert shows them; None when it doesn't."""
    from .fresh import age_from_text, applicants_from_text, stamp
    lines = [l.strip() for l in (text or "").splitlines()]
    out = []
    for i, line in enumerate(lines):
        m = VIEW.match(line) or BARE.match(line)
        if not m:
            continue
        block = []
        for prev in reversed(lines[max(0, i - 12):i]):
            if SEPARATOR.match(prev) or VIEW.match(prev) or BARE.match(prev) or prev.startswith("http"):
                break
            block.insert(0, prev)
        salary = next((re.sub(r"(?i)^salary:\s*", "", b) for b in block if re.match(r"(?i)^salary:|^\$\d", b)), "")
        keep = [b for b in block if b and len(b) <= 110 and not NOISE.search(b) and not re.match(r"(?i)^salary:|^\$\d", b)]
        # "BioSpace is hiring for ..." above a role (2026-12-15) took the title's place and pushed the title into
        # company: a header line like that is dropped, and its company fills in when the block has no other.
        hiring = [HIRING.match(b) for b in keep]
        said = next((h.group(1).strip() for h in hiring if h), "")
        keep = [b for b, h in zip(keep, hiring) if not h]
        if len(keep) == 1 and said:
            keep.append(said)
        if len(keep) < 2:
            continue
        title, company = keep[0], keep[1]
        location = keep[2] if len(keep) > 2 else ""
        if " - " in company and (not location or BARE.match(line)):  # Indeed: "Company - Location"
            company, location = (x.strip() for x in company.split(" - ", 1))
        url = m.group(1).split("?")[0] if _is_linkedin(m.group(1)) else m.group(1)
        raw = "\n".join(block)
        when = age_from_text(raw, now)
        out.append({"title": title[:200], "company": company[:120], "location": location[:120],
                    "salary": salary[:80], "url": url[:1000], "posted_at": stamp(when) if when else "",
                    "applicants": applicants_from_text(raw)})
    return out


def ensure(db):
    db.conn.executescript(SCHEMA)
    have = {r[1] for r in db.conn.execute("pragma table_info(leads)")}
    # apply_url, ats_checked (11/4): the company's own posting, found without AI.
    # tried_at, note (11/10): when Auto apply last ran on this lead and what it found, shown on the Leads page.
    # description, work_setting (11/10): a pasted job post keeps its text, so Prep only can tailor against it.
    for col in ("apply_url", "ats_checked", "tried_at", "note", "description", "work_setting"):
        if col not in have:
            db.conn.execute(f"alter table leads add column {col} text")
    # want_lookup (11/18): "Find it on their site" on a board card. Only these go to the paid agent lookup; a star
    # alone no longer does (the free company-board lookup, resolve(), still tries starred leads first).
    if "want_lookup" not in have:
        db.conn.execute("alter table leads add column want_lookup integer default 0")
    # posted_at, applicants (11/30): when the alert or pasted post says it went up, and how many applied (fresh.py).
    if "posted_at" not in have:
        db.conn.execute("alter table leads add column posted_at text")
    if "applicants" not in have:
        db.conn.execute("alter table leads add column applicants integer")


def save(db, found: list[dict], source: str, when: datetime, search: dict, terms: set) -> int:
    """Adds new leads and bumps ones seen again. Returns how many were new."""
    from .rank import score
    ensure(db)
    new = 0
    at = when.strftime("%Y-%m-%d %H:%M")
    for j in found:
        k = key(j["company"], j["title"])
        if not k.strip("|") or "|" not in k or not k.split("|")[0] or not k.split("|")[1]:
            continue
        row = db.conn.execute("select seen, source from leads where key = ?", (k,)).fetchone()
        if row:
            srcs = sorted(set(filter(None, (row["source"] or "").split(", "))) | {source})
            # the newest alert's applicant count wins; the posting date is the earliest one seen
            db.conn.execute("update leads set seen = seen + 1, last_seen = max(last_seen, ?), source = ?, "
                            "salary = coalesce(nullif(salary, ''), ?), applicants = coalesce(?, applicants), "
                            "posted_at = coalesce(posted_at, nullif(?, '')) where key = ?",
                            (at, ", ".join(srcs), j["salary"], j.get("applicants"), j.get("posted_at") or "", k))
            continue
        s = score({"title": j["title"], "description": "", "found_at": at, "posted_at": j.get("posted_at"),
                   "applicants": j.get("applicants")}, search, terms, now=when)
        db.conn.execute("insert into leads (key, title, company, location, salary, url, source, first_seen, last_seen, score, "
                        "posted_at, applicants) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (k, j["title"], j["company"], j["location"], j["salary"], j["url"], source, at, at, round(s, 2),
                         j.get("posted_at") or None, j.get("applicants")))
        new += 1
    db.conn.commit()
    return new


TRACKED = {"submitted": "applied", "filled": "ready", "prepped": "prepped", "skipped": "dismissed"}  # job status -> lead status


def link_tracked(db):
    """A lead whose role is now tracked (added from the company's site) points at that job."""
    ensure(db)
    by_key = {key(j["company"], j["title"]): j for j in db.all() if j.get("company") and j.get("title")}
    for r in db.conn.execute("select key from leads where job_id is null").fetchall():
        j = by_key.get(r["key"])
        if j:
            st = TRACKED.get(j["status"], "tracked")
            db.conn.execute("update leads set job_id = ?, status = case when status = 'starred' and ? = 'tracked' "
                            "then 'starred' else ? end where key = ?", (j["id"], st, st, r["key"]))
    db.conn.commit()


def sync(db, settings, days: int = 3) -> dict:
    """Reads alert emails (All Mail, Spam, Trash; read-only) and files every role in them as a lead."""
    from .rank import profile_terms
    ensure(db)
    search, terms = settings.raw.get("search") or {}, profile_terms(settings.root)
    senders = settings.raw.get("alert_senders") or alerts.DEFAULT_SENDERS
    emails = jobs = new = 0
    for _, _, addr, _, when, text, raw in alerts.messages(days, senders):
        local = when.astimezone().replace(tzinfo=None) if when.tzinfo else when
        found = parse(plain_text(raw), local) or parse(text, local)
        emails += 1
        jobs += len(found)
        new += save(db, found, source_of(addr), when.replace(tzinfo=None) if when.tzinfo else when, search, terms)
    link_tracked(db)
    return {"emails": emails, "roles": jobs, "new": new}


def rows(db, status: str = "") -> list[dict]:
    ensure(db)
    q, args = "select * from leads", ()
    if status:
        q, args = q + " where status = ?", (status,)
    return [dict(r) for r in db.conn.execute(q + " order by (status = 'starred') desc, score desc, last_seen desc", args)]


def explain_scores(rows: list[dict], settings):
    """Adds r["score_why"] (label, points) and r["score_note"] to each lead. A lead's score was taken when it came in,
    so the parts are worked out as of first_seen; if your titles, levels or resume changed since, the parts add up to
    a different number and the note says so."""
    from .rank import profile_terms, score_parts
    search, terms = settings.raw.get("search") or {}, profile_terms(settings.root)
    for r in rows:
        try:
            when = datetime.fromisoformat(str(r.get("first_seen"))[:19])
        except ValueError:
            when = None
        parts = score_parts({"title": r.get("title"), "description": r.get("description") or "",
                             "found_at": r.get("first_seen"), "posted_at": r.get("posted_at"),
                             "applicants": r.get("applicants")}, search, terms, now=when)
        now_total = round(sum(p for _, p in parts), 1)
        r["score_why"] = parts
        r["score_note"] = "" if abs(now_total - round(r.get("score") or 0, 1)) < 0.05 else \
            f"With today's titles, levels and resume this would be {now_total:.1f}. The list keeps the score from when it came in."


def set_status(db, k: str, status: str):
    if status not in ("new", "starred", "dismissed"):
        raise ValueError(status)
    ensure(db)
    db.conn.execute("update leads set status = ? where key = ?", (status, k))
    db.conn.commit()


def set_note(db, k: str, text: str, when: datetime | None = None):
    """What the last Auto apply on this lead found (e.g. "the posting says it has been filled"), with the time."""
    ensure(db)
    when = (when or datetime.now()).strftime("%Y-%m-%d %H:%M")
    db.conn.execute("update leads set tried_at = ?, note = ? where key = ?", (when, (text or "").strip()[:400], k))
    db.conn.commit()


def add_pasted(db, settings, fields: dict, now: datetime | None = None, source: str = "pasted", meta: str = "") -> dict:
    """Saves a pasted job post as a lead. Returns {"key", "result", "why"}: result "applied" when this exact role was
    applied to (or filled) before, and then nothing is written; "updated" when the lead exists (blank fields filled
    in, "pasted" added to its sources); "added" otherwise."""
    from .history import _web
    from .prefs import Prefs
    from .rank import Applied, profile_terms, score
    ensure(db)
    f = {k: (fields.get(k) or "").strip() for k in ("company", "title", "location", "work_setting", "pay", "url", "description")}
    f["url"] = _web(f["url"])
    if not f["company"] or not f["title"]:
        raise ValueError("A company and a role title are needed.")
    k = key(f["company"], f["title"])
    at = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    from .fresh import age_from_text, applicants_from_text, stamp
    # a LinkedIn post starts "Boston, MA · Reposted 2 days ago · Over 100 applicants"; Send to Pal passes that line as meta
    head = ((meta or "") + "\n" + f["description"][:600]).strip()
    when = age_from_text(head, now or datetime.now())
    posted_at, n_applied = (stamp(when) if when else None), applicants_from_text(head)
    row = get(db, k)
    if not row:  # a lead you already have opens as it is, even once you prepped or applied to it
        days = int(Prefs(settings.data_dir, settings.raw).data.get("reapply_after_days", 90) or 0)
        why = Applied(db, days).same_role(f["company"], f["title"], f["url"])
        if why:
            return {"key": k, "result": "applied", "why": why}
    if row:
        srcs = sorted(set(filter(None, (row["source"] or "").split(", "))) | {source})
        db.conn.execute("update leads set source = ?, last_seen = max(coalesce(last_seen, ''), ?), "
                        "description = coalesce(nullif(description, ''), ?), work_setting = coalesce(nullif(work_setting, ''), ?), "
                        "salary = coalesce(nullif(salary, ''), ?), location = coalesce(nullif(location, ''), ?), "
                        "url = coalesce(nullif(url, ''), ?), posted_at = coalesce(posted_at, ?), "
                        "applicants = coalesce(?, applicants) where key = ?",
                        (", ".join(srcs), at, f["description"], f["work_setting"], f["pay"], f["location"], f["url"],
                         posted_at, n_applied, k))
        db.conn.commit()
        return {"key": k, "result": "updated", "why": ""}
    s = score({"title": f["title"], "description": f["description"], "found_at": at, "posted_at": posted_at,
               "applicants": n_applied}, settings.raw.get("search") or {}, profile_terms(settings.root), now=now or datetime.now())
    db.conn.execute("insert into leads (key, title, company, location, salary, url, source, first_seen, last_seen, score, "
                    "description, work_setting, posted_at, applicants) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (k, f["title"], f["company"], f["location"], f["pay"], f["url"], source, at, at, round(s, 2),
                     f["description"], f["work_setting"], posted_at, n_applied))
    db.conn.commit()
    return {"key": k, "result": "added", "why": ""}


def star_new(db, k: str):
    """A role you sent on purpose is starred, unless you already moved it along (tracked, applied, dismissed)."""
    ensure(db)
    db.conn.execute("update leads set status = 'starred' where key = ? and status = 'new'", (k,))
    db.conn.commit()


def set_description(db, k: str, text: str):
    """The post's text for a lead that came without one (an alert email), so Prep only can work from it."""
    ensure(db)
    db.conn.execute("update leads set description = ? where key = ?", ((text or "").strip()[:20000], k))
    db.conn.commit()


def from_paste(db, k: str) -> str | None:
    """The job for a lead built from its pasted post, when the company's own page wasn't found. Reuses the lead's job
    when it has one. None when there's no post text to work from (tailoring blind would mean guessing)."""
    import hashlib
    from .history import _web
    r = get(db, k)
    if not r:
        return None
    if r["job_id"] and db.get(r["job_id"]):
        return r["job_id"]
    if not (r.get("description") or "").strip():
        return None
    jid = "manual:" + hashlib.sha1(k.encode()).hexdigest()[:10]
    url = _web(r.get("apply_url") or r.get("url") or "")
    db.upsert_job({"id": jid, "ats": "manual", "company": r["company"], "title": r["title"], "location": r["location"] or "",
                   "url": url, "apply_url": url, "description": r["description"], "posted_at": r.get("posted_at"),
                   "applicants": r.get("applicants")})
    if r.get("salary") and not (db.get(jid) or {}).get("pay"):
        db.update(jid, pay=r["salary"])
    st = TRACKED.get(db.get(jid)["status"], "tracked")
    db.conn.execute("update leads set job_id = ?, status = case when status = 'starred' and ? = 'tracked' "
                    "then 'starred' else ? end where key = ?", (jid, st, st, k))
    db.conn.commit()
    return jid


def get(db, k: str) -> dict | None:
    ensure(db)
    r = db.conn.execute("select * from leads where key = ?", (k,)).fetchone()
    return dict(r) if r else None


def want_lookup(db, k: str, on: bool = True):
    ensure(db)
    db.conn.execute("update leads set want_lookup = ? where key = ?", (1 if on else 0, k))
    db.conn.commit()


def starred_for_lookup(db, limit: int = 8, only: str = "") -> list[dict]:
    """Leads you asked to find on the company's site ("Find it on their site"), not tracked yet, in the shape the alerts step reads (data/daily/alert-roles.json).
    only: one lead's key (Auto apply on the Leads page), starred or not."""
    link_tracked(db)
    if only:
        r = get(db, only)
        return [{"company": r["company"], "title": r["title"], "link": r["url"], "why": "you asked to apply"}] if r and not r["job_id"] else []
    return [{"company": r["company"], "title": r["title"], "link": r["url"], "why": "you asked to find it on their site"}
            for r in db.conn.execute("select * from leads where want_lookup = 1 and job_id is null and status != 'dismissed' "
                                     "order by score desc limit ?", (limit,))]


# ---------- finding a lead on the company's own job board, with no AI ----------

SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|corp|corporation|co|company|plc|gmbh|group|holdings|technologies|technology|labs|hq)\b")
RESOLVE_ATS = ("greenhouse", "lever", "ashby", "workable")


def slugs(company: str) -> list[str]:
    """Board slugs a company probably uses: "Coalition, Inc." -> coalition; "Rocket Money" -> rocketmoney, rocket-money."""
    full = _norm(company)
    short = re.sub(r"\s+", " ", SUFFIX.sub(" ", full)).strip() or full
    out = []
    for words in (short, full):
        for s in (words.replace(" ", ""), words.replace(" ", "-")):
            if s and s not in out:
                out.append(s)
    return out


def same_title(a: str, b: str) -> float:
    """How alike two job titles are, 0..1 (word overlap, so "Sr." vs "Senior" and word order matter little)."""
    syn = {"sr": "senior", "jr": "junior", "mgr": "manager", "eng": "engineer", "engineering": "engineer", "ii": "2", "iii": "3"}
    ta = {syn.get(w, w) for w in _norm(a).split()}
    tb = {syn.get(w, w) for w in _norm(b).split()}
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


ALERT_ID = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)", re.I)


def promote_fresh(db, settings, limit: int = 10, now: datetime | None = None) -> int:
    """Fresh alert leads that weren't found on a watched company board become candidate roles for the coach and the
    daily ranking (12/7). Before this, the 48-hour rule only saw company boards, which rarely post that often, so the
    coach had nothing while LinkedIn alerts brought in a dozen fresh roles a day.

    Each becomes a "feed" job (the apply step finds it on the company's own site first, as for any feed role, and
    stops when it's gone there), with an id from the alert ("linkedin:<id>") and found_at = when the alert came in.
    Inside Settings' posted-within window (48 hours when that's off), best score first, starred first; never a role
    already applied to. Returns how many were added."""
    import hashlib
    from datetime import timedelta
    from .fresh import settings_of
    from .prefs import Prefs
    from .rank import Applied
    ensure(db)
    now = now or datetime.now()
    pr = Prefs(settings.data_dir, settings.raw)
    hours = settings_of(pr.data)["hours"] or 48
    since = (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
    applied = Applied(db, int(pr.data.get("reapply_after_days", 90) or 0))
    rows = db.conn.execute("select * from leads where job_id is null and status in ('new', 'starred') "
                           "and coalesce(nullif(posted_at, ''), first_seen) >= ? "
                           "order by (status = 'starred') desc, score desc, first_seen desc", (since,)).fetchall()
    added = 0
    for r in rows:
        if added >= limit:
            break
        if applied.why(r["company"], r["title"], r["url"]):
            continue
        m = ALERT_ID.search(r["url"] or "")
        jid = f"linkedin:{m.group(1)}" if m else "lead:" + hashlib.sha1(r["key"].encode()).hexdigest()[:12]
        db.upsert_job({"id": jid, "ats": "feed", "company": r["company"], "title": r["title"],
                       "location": r["location"] or "", "url": r["url"] or "", "apply_url": r["apply_url"] or "",
                       "description": r["description"] or "", "posted_at": r["posted_at"] or None,
                       "applicants": r["applicants"]})
        try:  # found_at is kept in UTC (sqlite's current_timestamp); first_seen is local time
            seen = datetime.fromisoformat(str(r["first_seen"])[:19]).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            db.conn.execute("update jobs set found_at = ? where id = ? and status = 'new'", (seen, jid))
        except ValueError:
            pass
        db.conn.execute("update leads set job_id = ?, status = 'tracked' where key = ?", (jid, r["key"]))
        added += 1
    db.conn.commit()
    return added


def resolve(db, settings, limit: int = 30, fetchers: dict | None = None, now: datetime | None = None) -> dict:
    """Looks up the best untracked leads on the company's public Greenhouse, Lever, Ashby or Workable board (plain
    HTTP, no model). A match is added as a job, so it joins the normal pipeline, and the lead links to it.
    Each lead is tried once a week; starred leads first, then (with Strategy's "company sites first") the newest,
    then by score. Company sites first also looks up twice as many."""
    from datetime import timedelta
    from . import finder
    fetchers = fetchers or {a: finder.FETCHERS[a] for a in RESOLVE_ATS}
    ensure(db)
    now = now or datetime.now()
    week_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    from .fresh import settings_of
    from .prefs import Prefs
    first = settings_of(Prefs(settings.data_dir, settings.raw).data)["company_first"]
    newest = "coalesce(posted_at, first_seen) desc, " if first else ""
    todo = db.conn.execute("select * from leads where job_id is null and status in ('new', 'starred') "
                           "and (ats_checked is null or ats_checked < ?) "
                           f"order by (status = 'starred') desc, {newest}score desc, last_seen desc limit ?",
                           (week_ago, limit * 2 if first else limit)).fetchall()
    watched = {_norm(b["slug"]).replace(" ", ""): b for b in finder.boards(settings)}
    boards: dict[str, list] = {}
    found = 0
    for r in todo:
        co = _norm(r["company"])
        if co not in boards:
            tries = [(b["ats"], b["slug"]) for k, b in watched.items() if k in slugs(r["company"]) and b["ats"] in fetchers]
            tries += [(a, s) for s in slugs(r["company"]) for a in fetchers]
            boards[co] = []
            for ats, slug in tries:
                try:
                    jobs = fetchers[ats](slug)
                except Exception:  # no such board (404) or the site is down: try the next
                    continue
                if jobs:
                    boards[co] = jobs
                    break
        best = max(boards[co], key=lambda j: same_title(r["title"], j["title"]), default=None)
        if best and same_title(r["title"], best["title"]) >= 0.75:
            job = {k: ("" if v is None else v) for k, v in best.items()}
            job["company"] = r["company"]  # the board only knows its slug
            if r["applicants"] is not None:  # only the alert knew how many applied; the board doesn't say
                job["applicants"] = r["applicants"]
            db.upsert_job(job)  # already tracked from a watched board: keeps that job and its status
            st = TRACKED.get(db.get(job["id"])["status"], "tracked")
            db.conn.execute("update leads set job_id = ?, apply_url = ?, status = case when status = 'starred' and ? = 'tracked' "
                            "then 'starred' else ? end where key = ?", (job["id"], job["url"], st, st, r["key"]))
            found += 1
        db.conn.execute("update leads set ats_checked = ? where key = ?", (now.strftime("%Y-%m-%d %H:%M"), r["key"]))
    db.conn.commit()
    return {"checked": len(todo), "found": found, "companies": len(boards)}
