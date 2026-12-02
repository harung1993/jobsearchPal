"""Resume check: "Use in tailoring" (2026-12-01, Harun: accepted suggestions feed tailoring; no file edits, no AI call).

The person accepts a suggested line on the Resume check page. Code keeps it in `resume_wording` and writes the newest 20
to materials/context/resume-wording.md, which both tailoring paths already read (the agent via AGENTS.md, the one-call
apply via oneshot.about_you, which puts this file first so its length cap never cuts it). Their resume file is never
touched. A new upload keeps the lines whose original is still in the new resume and drops the rest.
"""
from __future__ import annotations

import re
from pathlib import Path

MAX_LINES = 20
FILE = "resume-wording.md"
HEADER = ("Wording the person approved for their resume. When a tailored resume uses one of these lines, use the approved "
          "wording instead (and still never add a number that isn't in the base resume).\n")
SCHEMA = """
create table if not exists resume_wording (   -- suggested lines the person accepted for tailoring
  file_sha text, quote text, suggestion text, accepted_at text, primary key (file_sha, quote)
);
"""


def ensure(db) -> None:
    db.conn.executescript(SCHEMA)


def path(settings) -> Path:
    return Path(settings.root) / "materials" / "context" / FILE


def _plain(line: str) -> str:
    return re.sub(r"^\s*[-*•]\s*", "", line or "").strip()


def write(db, settings) -> None:
    ensure(db)
    rows = db.conn.execute("select quote, suggestion from resume_wording order by accepted_at desc, rowid desc limit ?",
                           (MAX_LINES,)).fetchall()
    p = path(settings)
    if not rows:
        p.unlink(missing_ok=True)
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"- was: {_plain(r['quote'])}\n  use: {_plain(r['suggestion'])}\n" for r in rows)
    p.write_text(HEADER + "\n" + body)


def accept(db, settings, file_sha: str, quote: str, suggestion: str, text: str, now) -> None:
    """Raises ValueError when the line isn't in the resume or the suggestion brings a number the resume doesn't have."""
    from .resume_rebuild import NUM
    from .resumereview import _norm
    if not quote.strip() or not suggestion.strip() or _norm(quote) not in _norm(text):
        raise ValueError("That line isn't in your resume.")
    if not set(NUM.findall(suggestion)) <= set(NUM.findall(text or "")):
        raise ValueError("That suggestion has a number your resume doesn't.")
    ensure(db)
    db.conn.execute("insert or replace into resume_wording (file_sha, quote, suggestion, accepted_at) values (?, ?, ?, ?)",
                    (file_sha, quote.strip(), suggestion.strip(), now.isoformat(timespec="seconds")))
    db.conn.execute("delete from resume_wording where rowid not in "
                    "(select rowid from resume_wording order by accepted_at desc, rowid desc limit ?)", (MAX_LINES,))
    db.conn.commit()
    write(db, settings)


def stop(db, settings, quote: str) -> None:
    ensure(db)
    db.conn.execute("delete from resume_wording where quote = ?", (quote.strip(),))
    db.conn.commit()
    write(db, settings)


def accepted(db, file_sha: str) -> set[str]:
    ensure(db)
    return {r[0] for r in db.conn.execute("select quote from resume_wording where file_sha = ?", (file_sha,))}


def prune(db, settings, text: str, new_sha: str) -> None:
    """A new resume: keep the lines still in it (now tied to the new file), drop the rest."""
    from .resumereview import _norm
    ensure(db)
    have = _norm(text)
    for r in db.conn.execute("select rowid, quote from resume_wording").fetchall():
        if _norm(r["quote"]) in have:
            db.conn.execute("update or replace resume_wording set file_sha = ? where rowid = ?", (new_sha, r["rowid"]))
        else:
            db.conn.execute("delete from resume_wording where rowid = ?", (r["rowid"],))
    db.conn.commit()
    write(db, settings)
