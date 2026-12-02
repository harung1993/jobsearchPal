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
from datetime import datetime

PER_COMPANY = 3
HEADER = ("First Name", "Last Name", "Company")
SUFFIXES = {"inc", "incorporated", "llc", "ltd", "limited", "corp", "corporation", "co", "company", "plc", "gmbh", "lp",
            "llp", "sa", "ag", "bv", "pbc"}

SCHEMA = """
create table if not exists connections (   -- LinkedIn connections from the person's export; not activity
  id integer primary key autoincrement, first text, last text, name text, url text, email text, company text,
  company_key text, position text, connected_on text, imported_at text
);
create index if not exists connections_company on connections(company_key);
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
    start = next((i for i, line in enumerate(lines) if all(h in line for h in HEADER)), None)
    if start is None:
        raise ValueError("That file isn't LinkedIn's Connections.csv: it has no First Name, Last Name and Company "
                         "columns. It comes in the export from LinkedIn's Settings, Data privacy, Get a copy of your data.")
    out = []
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
        first, last = (r.get("First Name") or "").strip(), (r.get("Last Name") or "").strip()
        name = " ".join(x for x in (first, last) if x)
        if not name:
            continue
        out.append({"first": first[:60], "last": last[:60], "name": name[:120], "url": _link(r.get("URL") or "")[:300],
                    "email": (r.get("Email Address") or "").strip()[:200], "company": (r.get("Company") or "").strip()[:160],
                    "position": (r.get("Position") or "").strip()[:200],
                    "connected_on": (r.get("Connected On") or "").strip()[:40]})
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


def known_at(db, company: str) -> list[dict]:
    """People the person knows at a company: connections first, then people found there; at most PER_COMPANY."""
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
    return out[:PER_COMPANY]
