"""People the person knows at a company (Coach contacts, phase 2, 2026-12-02).

Two sources, each in its own table, and neither is work-search activity (that's `contacts`, coach.py: a connection only
counts once the person reaches out and logs it):

- `connections`: the person's LinkedIn connections, from the `Connections.csv` in LinkedIn's data export. Uploaded by the
  person; a new upload replaces the set. Nothing logs in to or reads LinkedIn.
- `found_people`: people the person (or, only when they turn it on, the daily agent's people search) found at a company,
  each with the public link where they were found.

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
SEARCH_PER_DAY = 2      # the optional people search looks at most this many companies a run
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


def ensure(db) -> None:
    db.conn.executescript(SCHEMA)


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
             "company": r["company"], "kind": "found", "source": r["source"], "why": r["why"] or ""}
            for r in db.conn.execute("select * from found_people where company_key = ? order by id", (key,))]
    if known_only:  # people the person actually knows: connections and people they added, not the search's finds
        out = [p for p in out if p["kind"] == "connection" or p.get("source") == "you"]
    return out[:limit]


def found_by_search(db, company: str) -> list[dict]:
    """People the optional search found at a company: strangers, "found, not known yet"."""
    return [p for p in known_at(db, company, limit=50) if p["kind"] == "found" and p.get("source") == "agent"]


def add_found(db, name: str, company: str, title: str = "", link: str = "", email: str = "", source: str = "you",
              why: str = "") -> int | None:
    """Someone found at a company. The person may leave the link out; the agent's search must give one (where it saw
    them). An email is kept only as typed or printed on a public page; nothing here makes one up."""
    name = " ".join((name or "").split())[:120]
    link = _link(link)[:300]
    if not name or not company_key(company) or (source == "agent" and not link):
        return None
    email = (email or "").strip()[:200]
    if email and not _plain_email(email):
        email = ""
    ensure(db)
    with db.conn:
        cur = db.conn.execute(
            "insert into found_people (name, title, company, company_key, link, email, source, why, added_at) "
            "values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, " ".join((title or "").split())[:160], company.strip()[:160], company_key(company), link, email,
             "agent" if source == "agent" else "you", " ".join((why or "").split())[:300],
             datetime.now().isoformat(timespec="seconds")))
    return cur.lastrowid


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

def search_targets(db, today: date, n: int = SEARCH_PER_DAY) -> list[dict]:
    """Roles ready for the person at companies where they know no one and that weren't searched lately; at most n,
    one per company."""
    ensure(db)
    since = (today - timedelta(days=SEARCH_EVERY_DAYS)).isoformat()
    recent = {r[0] for r in db.conn.execute("select company_key from people_searched where at > ?", (since,))}
    out, seen = [], set()
    for j in db.by_status("filled", "prepped"):
        key = company_key(j.get("company"))
        if not key or key in seen or key in recent or known_at(db, j["company"], limit=1):
            continue
        seen.add(key)
        out.append({"job_id": j["id"], "company": j["company"], "title": j.get("title") or "", "url": j.get("url") or ""})
        if len(out) >= n:
            break
    return out


def mark_searched(db, companies: list[str], day: date) -> None:
    ensure(db)
    with db.conn:
        for c in companies:
            if company_key(c):
                db.conn.execute("insert or replace into people_searched (company_key, at) values (?, ?)",
                                (company_key(c), day.isoformat()))
