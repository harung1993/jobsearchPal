"""People the person knows at a company (Coach contacts, phase 2, 2026-12-02).

Two sources, each in its own table, and neither is work-search activity (that's `contacts`, coach.py: a connection only
counts once the person reaches out and logs it):

- `connections`: the person's LinkedIn connections, from the `Connections.csv` in LinkedIn's data export. Uploaded by the
  person; a new upload replaces the set. Nothing logs in to or reads LinkedIn.
- `found_people`: people the person (or, only when they turn it on, the daily agent's people search) found at a company,
  each with the public link where they were found. Since 2026-12-14 the search also looks at the morning's picks, tags
  each person recruiter, manager or peer, and leaves a short LinkedIn connection note (under 300 characters) for the
  person to copy and send themselves. Nothing here sends it or opens LinkedIn.

The export holds other people's names and sometimes their emails. It stays in this install's database; only people at a
company the coach is looking at reach a model, at most PER_COMPANY of them.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote_plus

PER_COMPANY = 3
SEARCH_PER_DAY = 5      # the optional people search looks at most this many companies a run (Settings can lower it)
PEOPLE_PER_SEARCH = 3   # recruiter, hiring manager or team lead, a peer on the team
NOTE_MAX = 300          # LinkedIn's limit on a connection request note
NOTE_DAYS = 10          # notes not sent or skipped stay on Today this long
ROLES = ("recruiter", "manager", "peer")
SEARCH_EVERY_DAYS = 21  # and doesn't look at the same company again sooner
HEADER = ("First Name", "Last Name", "Company")
SUFFIXES = {"inc", "incorporated", "llc", "ltd", "limited", "corp", "corporation", "co", "company", "plc", "gmbh", "lp",
            "llp", "sa", "ag", "bv", "pbc"}

SCHEMA = """
create table if not exists connections (   -- LinkedIn connections from the person's export; not activity
  id integer primary key autoincrement, first text, last text, name text, url text, email text, company text,
  company_key text, position text, connected_on text, imported_at text
);
create index if not exists connections_company on connections(company_key);
create table if not exists people_searched (  -- companies handed to the optional people search, so each waits a while
  company_key text primary key, at text
);
create table if not exists found_people (  -- people found at a company, with where; not activity
  id integer primary key autoincrement, name text, title text, company text, company_key text, link text, email text,
  source text, why text, added_at text
);
"""
# Connection notes (2026-12-14): added to found_people on first use, so older databases keep working.
FOUND_COLUMNS = (("job_id", "text"), ("role", "text"), ("note", "text"), ("note_state", "text default ''"),
                 ("note_changed", "text"))
NOTE_STATES = ("", "sent", "skipped")
# Found by Pal, not known yet: the people search ("agent") or Find on LinkedIn ("linkedin", linkedin_look.py, 2026-12-15).
FOUND_SOURCES = ("agent", "linkedin")


def ensure(db) -> None:
    db.conn.executescript(SCHEMA)
    have = {r[1] for r in db.conn.execute("pragma table_info(found_people)")}
    for col, kind in FOUND_COLUMNS:
        if col not in have:
            db.conn.execute(f"alter table found_people add column {col} {kind}")
    db.conn.commit()


def company_key(name: str | None) -> str:
    """A company name to match on: lower case, punctuation gone, a trailing Inc/LLC/Ltd/Co and the like dropped."""
    words = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).split()
    while words and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words)


def _link(url: str) -> str:
    url = (url or "").strip()
    return url if re.match(r"https?://", url, re.I) else ""


def parse_csv(data: bytes) -> list[dict]:
    """Rows from LinkedIn's Connections.csv. LinkedIn puts a few note lines above the header; they're skipped. Raises
    ValueError with a plain message when the file isn't that export."""
    try:
        text = (data or b"").decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("That file isn't LinkedIn's Connections.csv. It comes in the export from LinkedIn's "
                         "Settings, Data privacy, Get a copy of your data.") from None
    lines = text.splitlines()
    start = delim = None
    for i, line in enumerate(lines):  # the header is the first line whose cells are the export's columns
        for d in (",", ";"):
            cells = {c.strip() for c in next(csv.reader([line], delimiter=d), [])}
            if all(h in cells for h in HEADER):
                start, delim = i, d
                break
        if start is not None:
            break
    if start is None:
        raise ValueError("That file isn't LinkedIn's Connections.csv: it has no First Name, Last Name and Company "
                         "columns. It comes in the export from LinkedIn's Settings, Data privacy, Get a copy of your data.")
    out = []
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:])), delimiter=delim):
        first, last = (r.get("First Name") or "").strip(), (r.get("Last Name") or "").strip()
        name = " ".join(x for x in (first, last) if x)
        if not name:
            continue
        out.append({"first": first[:60], "last": last[:60], "name": name[:120], "url": _link(r.get("URL") or "")[:300],
                    "email": (r.get("Email Address") or "").strip()[:200], "company": (r.get("Company") or "").strip()[:160],
                    "position": (r.get("Position") or "").strip()[:200],
                    "connected_on": (r.get("Connected On") or "").strip()[:40]})
    if not out:
        raise ValueError("That Connections.csv has no connections in it, so nothing was changed.")
    return out


def replace_connections(db, rows: list[dict]) -> int:
    ensure(db)
    now = datetime.now().isoformat(timespec="seconds")
    with db.conn:
        db.conn.execute("delete from connections")
        db.conn.executemany(
            "insert into connections (first, last, name, url, email, company, company_key, position, connected_on, "
            "imported_at) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(r["first"], r["last"], r["name"], r["url"], r["email"], r["company"], company_key(r["company"]),
              r["position"], r["connected_on"], now) for r in rows])
    return len(rows)


def clear_connections(db) -> None:
    ensure(db)
    with db.conn:
        db.conn.execute("delete from connections")


def connections(db) -> list[dict]:
    ensure(db)
    return [dict(r) for r in db.conn.execute("select * from connections order by name")]


def connection_count(db) -> int:
    ensure(db)
    return db.conn.execute("select count(*) from connections").fetchone()[0]


def imported_at(db) -> str:
    ensure(db)
    r = db.conn.execute("select max(imported_at) from connections").fetchone()
    return (r[0] or "") if r else ""


def known_at(db, company: str, limit: int = PER_COMPANY, known_only: bool = False) -> list[dict]:
    """People the person knows at a company: connections first, then people found there. At most PER_COMPANY unless a
    page asks for more (only the capped list ever goes to a model)."""
    key = company_key(company)
    if not key:
        return []
    ensure(db)
    out = [{"name": r["name"], "title": r["position"] or "", "link": r["url"] or "", "email": r["email"] or "",
            "company": r["company"], "kind": "connection"}
           for r in db.conn.execute("select * from connections where company_key = ? order by id", (key,))]
    out += [{"name": r["name"], "title": r["title"] or "", "link": r["link"] or "", "email": r["email"] or "",
             "company": r["company"], "kind": "found", "source": r["source"], "why": r["why"] or "", "id": r["id"],
             "role": r["role"] or "", "note": r["note"] or "", "note_state": r["note_state"] or "",
             "open": open_link(r["link"] or "", r["name"], r["company"])}
            for r in db.conn.execute("select * from found_people where company_key = ? order by id", (key,))]
    if known_only:  # people the person actually knows: connections and people they added, not the search's finds
        out = [p for p in out if p["kind"] == "connection" or p.get("source") == "you"]
    return out[:limit]


def found_by_search(db, company: str) -> list[dict]:
    """People the optional search or Find on LinkedIn found at a company: strangers, "found, not known yet"."""
    return [p for p in known_at(db, company, limit=50) if p["kind"] == "found" and p.get("source") in FOUND_SOURCES]


def add_found(db, name: str, company: str, title: str = "", link: str = "", email: str = "", source: str = "you",
              why: str = "", job_id: str = "", role: str = "", note: str = "") -> int | None:
    """Someone found at a company. The person may leave the link out; the agent's search must give one (where it saw
    them). An email is kept only as typed or printed on a public page; nothing here makes one up. A connection note is
    kept only when clean_note passes it; the same person at the same company is saved once (a later note fills a gap)."""
    name = " ".join((name or "").split())[:120]
    link = _link(link)[:300]
    if not name or not company_key(company) or (source in FOUND_SOURCES and not link):
        return None
    email = (email or "").strip()[:200]
    if email and not _plain_email(email):
        email = ""
    role = role if role in ROLES else ""
    note = clean_note(note) or ""
    ensure(db)
    now = datetime.now().isoformat(timespec="seconds")
    same = db.conn.execute("select id, note from found_people where company_key = ? and lower(name) = lower(?)",
                           (company_key(company), name)).fetchone()
    with db.conn:
        if same:
            db.conn.execute("update found_people set job_id = coalesce(nullif(job_id, ''), ?), role = coalesce(nullif(role, ''), ?), "
                            "note = coalesce(nullif(note, ''), ?) where id = ?", (job_id or "", role, note, same["id"]))
            return same["id"]
        cur = db.conn.execute(
            "insert into found_people (name, title, company, company_key, link, email, source, why, added_at, job_id, "
            "role, note, note_state) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')",
            (name, " ".join((title or "").split())[:160], company.strip()[:160], company_key(company), link, email,
             source if source in FOUND_SOURCES else "you", " ".join((why or "").split())[:300], now, (job_id or "")[:200],
             role, note))
    return cur.lastrowid


def clean_note(note: str | None) -> str | None:
    """A LinkedIn connection note as LinkedIn takes it: one short paragraph, at most NOTE_MAX characters, no links or
    email addresses (LinkedIn strips or flags them), no markup. None when it doesn't fit; the caller says why."""
    text = " ".join((note or "").split())
    if not text or len(text) > NOTE_MAX:
        return None
    low = text.lower()
    if any(bit in low for bit in ("http://", "https://", "www.", "<", ">", "{{")):
        return None
    if any("." in word.partition("@")[2].strip(".") for word in text.split() if "@" in word):
        return None  # an email address (checked word by word, no backtracking pattern)
    return text


def note_problem(note: str | None) -> str:
    """Why clean_note refused a note, in a line the agent can act on."""
    text = " ".join((note or "").split())
    if not text:
        return "the note is empty"
    if len(text) > NOTE_MAX:
        return f"the note is {len(text)} characters; LinkedIn allows {NOTE_MAX}"
    return "the note may not hold links, email addresses or markup"


def open_link(link: str, name: str, company: str) -> str:
    """Where Open on LinkedIn goes: their LinkedIn profile when that's the link we have, otherwise LinkedIn's own people
    search for their name and company, opened in the person's browser (nothing here reads it)."""
    if re.match(r"https://([a-z]{2,3}\.)?(www\.)?linkedin\.com/in/", link or "", re.I):
        return link
    return "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(f"{name} {company}".strip())


def notes_to_send(db, today: date, limit: int = 15) -> list[dict]:
    """Connection notes waiting for the person: found lately, not marked sent or skipped. For Today, one group a
    company in the order they were found, each person with the role they were found for."""
    ensure(db)
    since = (today - timedelta(days=NOTE_DAYS)).isoformat()
    rows = [dict(r) for r in db.conn.execute(
        "select * from found_people where coalesce(note, '') != '' and coalesce(note_state, '') = '' and added_at >= ? "
        "order by id limit ?", (since, limit))]
    groups: dict[str, dict] = {}
    order = {"recruiter": 0, "manager": 1, "peer": 2}
    for r in rows:
        job = db.get(r["job_id"]) if r.get("job_id") else None
        g = groups.setdefault(r["company_key"], {"company": r["company"], "job_id": (job or {}).get("id", ""),
                                                  "title": (job or {}).get("title", ""), "people": []})
        if job and not g["job_id"]:
            g.update(job_id=job["id"], title=job.get("title", ""))
        g["people"].append(r | {"open": open_link(r["link"] or "", r["name"], r["company"])})
    for g in groups.values():
        g["people"].sort(key=lambda p: order.get(p.get("role") or "", 3))
    return list(groups.values())


def set_note(db, pid: int, state: str | None = None, note: str | None = None) -> bool:
    """The person marks a note sent or skipped (or back to waiting), or edits it. False when nothing changed."""
    ensure(db)
    if not db.conn.execute("select 1 from found_people where id = ?", (pid,)).fetchone():
        return False
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db.conn:
        if state is not None:
            if state not in NOTE_STATES:
                return False
            db.conn.execute("update found_people set note_state = ?, note_changed = ? where id = ?", (state, now, pid))
        if note is not None:
            ok = clean_note(note)
            if not ok:
                return False
            db.conn.execute("update found_people set note = ? where id = ?", (ok, pid))
    return True


def _plain_email(s: str) -> bool:
    """name@domain.tld, checked piece by piece (no backtracking pattern)."""
    local, at, domain = s.partition("@")
    labels = domain.split(".")
    return (bool(at) and bool(local) and not any(c.isspace() or c == "@" for c in local) and len(labels) >= 2
            and all(re.fullmatch(r"[A-Za-z0-9-]+", x) for x in labels))


def search_links(job: dict) -> list[tuple[str, str]]:
    """Ways to find someone at the company, built by code: web searches and LinkedIn's people search, opened by the
    person in their own browser (nothing here reads those pages)."""
    company = (job.get("company") or "").strip()
    if not company_key(company):
        return []
    title = (job.get("title") or "").strip()
    g = "https://www.google.com/search?q="
    return [("The hiring manager", g + quote_plus(f'"{company}" hiring manager {title}'.strip())),
            ("A recruiter there", g + quote_plus(f'"{company}" recruiter')),
            ("People there on LinkedIn", "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(company)),
            ("Their team page", g + quote_plus(f'"{company}" team OR about OR leadership'))]



# ---- the optional people search (off by default; Settings > Daily run) ---------------------------------------------

def per_day(prefs_data: dict) -> int:
    """How many companies a run looks at: Settings > Daily run, 1 to SEARCH_PER_DAY."""
    try:
        n = int(prefs_data.get("people_per_day") or SEARCH_PER_DAY)
    except (TypeError, ValueError):
        n = SEARCH_PER_DAY
    return max(1, min(SEARCH_PER_DAY, n))


def todays_picks(data_dir) -> list[str]:
    """The job ids the morning's coach or quick pick chose (data/daily/picks.json), for the people search."""
    import json
    from pathlib import Path
    try:
        picks = json.loads((Path(data_dir) / "daily" / "picks.json").read_text())
    except (OSError, ValueError):
        return []
    return [str(p["id"]) for p in picks if isinstance(p, dict) and p.get("id")]


def search_targets(db, today: date, n: int = SEARCH_PER_DAY, picks: list[str] | None = None) -> list[dict]:
    """This morning's picks first, then roles ready for the person, at companies where they know no one and that
    weren't searched lately; at most n, one per company."""
    ensure(db)
    since = (today - timedelta(days=SEARCH_EVERY_DAYS)).isoformat()
    recent = {r[0] for r in db.conn.execute("select company_key from people_searched where at > ?", (since,))}
    out, seen = [], set()
    first = [j for j in (db.get(x) for x in (picks or [])) if j and j.get("status") not in ("submitted", "skipped")]
    for j in [*first, *db.by_status("filled", "prepped")]:
        key = company_key(j.get("company"))
        if not key or key in seen or key in recent or known_at(db, j["company"], limit=1):
            continue
        seen.add(key)
        out.append({"job_id": j["id"], "company": j["company"], "title": j.get("title") or "", "url": j.get("url") or ""})
        if len(out) >= n:
            break
    return out


def one_target(db, job_id: str) -> list[dict]:
    """Find people for me on one job page: that job's company, whether or not it was searched lately."""
    j = db.get(job_id)
    if not j or not company_key(j.get("company")):
        return []
    return [{"job_id": j["id"], "company": j["company"], "title": j.get("title") or "", "url": j.get("url") or ""}]


def searched_on(db, company: str) -> str:
    """The day the people search last looked at this company ("" when never)."""
    key = company_key(company)
    if not key:
        return ""
    ensure(db)
    r = db.conn.execute("select at from people_searched where company_key = ?", (key,)).fetchone()
    return (r[0] or "") if r else ""


def mark_searched(db, companies: list[str], day: date) -> None:
    ensure(db)
    with db.conn:
        for c in companies:
            if company_key(c):
                db.conn.execute("insert or replace into people_searched (company_key, at) values (?, ?)",
                                (company_key(c), day.isoformat()))
