"""Resume check (2026-12-01): the free part, written in code, no AI.

Reads the person's OWN resume (the file they uploaded, which is what they send by hand and what a recruiter sees), not the
tailoring base. Every check comes from research/resume-review-ats-and-recruiters.md (monorepo): the parse failures the ATS
vendors document (Greenhouse, Workday, Taleo) are "Fix first"; softer conventions are "Worth a look"; passing checks become
"Already right" rows. There is no score, on purpose: no source supports one.

Never flagged as a fault, whatever the resume says: gaps, short jobs, length, no degree, signs of age, bullets without
numbers. The advanced review (resumereview.py) handles judgment, as suggestions.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

GROUPS = ("fix_first", "worth_a_look", "right")
MAX_BYTES = 2_500_000                     # Greenhouse's documented limit; the smallest any vendor states
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")
SPACED = re.compile(r"\b(?:[A-Za-z] ){3,}[A-Za-z]\b")
KNOWN_HEADINGS = {
    "experience", "work experience", "professional experience", "employment", "employment history", "work history",
    "relevant experience", "career history", "education", "skills", "technical skills", "core skills", "key skills",
    "summary", "professional summary", "profile", "about", "certifications", "certificates", "licenses",
    "certifications and licenses", "projects", "volunteer", "volunteering", "volunteer experience", "publications",
    "awards", "honors", "languages", "training", "interests", "references", "contact", "leadership", "activities",
    "education and training", "skills and tools", "tools", "qualifications",
}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def finding(id: str, group: str, title: str, body: str = "", where: str = "") -> dict:
    return {"id": id, "group": group, "title": title, "body": body, "where": where}


OWN = "resume-own.json"   # data_dir: which file in materials/ holds the bytes the person last uploaded


def remember_own(settings, data: bytes | None) -> None:
    """Note the file the person just uploaded, found by its bytes (a rebuild renames it to "... - Original")."""
    import hashlib
    from .setup import materials
    if not data:
        return
    digest = hashlib.sha256(data).hexdigest()
    hit = next((p for p in sorted(materials(settings.root).glob("*")) if p.is_file() and p.suffix.lower() in (".docx", ".pdf")
                and p.stat().st_size == len(data) and sha(p) == digest), None)
    (Path(settings.data_dir) / OWN).write_text(json.dumps({"sha": digest, "name": hit.name if hit else ""}))


def _own(settings) -> Path | None:
    from .setup import materials
    try:
        got = json.loads((Path(settings.data_dir) / OWN).read_text())
    except (OSError, ValueError):
        return None
    folder = materials(settings.root)
    p = folder / (got.get("name") or "")
    if got.get("name") and p.is_file() and sha(p) == got.get("sha"):
        return p
    return next((q for q in sorted(folder.glob("*")) if q.is_file() and q.suffix.lower() in (".docx", ".pdf")
                 and sha(q) == got.get("sha")), None)   # renamed since (a later rebuild kept it as the original)


def reviewed_file(settings) -> Path | None:
    """The person's own resume: the file they last uploaded; else the original upload when the app rebuilt it, else
    the base, else a resume PDF."""
    from . import resume_rebuild
    from .setup import materials
    if (own := _own(settings)):
        return own
    got = resume_rebuild.files(settings)
    if got.get("original"):
        return got["original"]
    if got.get("base"):
        return got["base"]
    folder = materials(settings.root)
    if folder.is_dir():
        return next((p for p in sorted(folder.glob("*.pdf")) if "resume" in p.stem.lower()), None)
    return None


def read_text(path: Path) -> str:
    """The resume's text as an ATS would get it from the page body (raises RebuildError for an image-only PDF)."""
    from .resume_rebuild import _text
    return _text(path)


def _is_pdf(path: Path) -> bool:
    return path.suffix.lower() == ".pdf"


# ---- file ----------------------------------------------------------------------------------------------------------

def file_checks(path: Path) -> list[dict]:
    out = []
    head = path.read_bytes()[:8]
    ok_type = (_is_pdf(path) and head.startswith(b"%PDF")) or (path.suffix.lower() == ".docx" and head.startswith(b"PK\x03\x04"))
    out.append(finding("file_type", "right", "A Word file or a PDF, which every system accepts") if ok_type else
               finding("file_type", "fix_first", "This file isn't really a Word file or a PDF",
                       "Its name says one thing and its contents another. Save it again from Word or Google Docs as .docx or .pdf."))
    size = path.stat().st_size
    out.append(finding("too_big", "right", "Small enough to upload anywhere") if size <= MAX_BYTES else
               finding("too_big", "fix_first", f"The file is {size / 1_000_000:.1f} MB",
                       "Some systems refuse files over 2.5 MB. Large pictures are the usual cause; save it without them."))
    return out


# ---- layout (.docx; a PDF has no parts to look in) -----------------------------------------------------------------

def _texts(el) -> str:
    return " ".join(t.text or "" for t in el.iter(f"{W}t"))


def _body_text_outside_boxes(body) -> str:
    parts = []
    for t in body.iter(f"{W}t"):
        p, inside = t.getparent(), False
        while p is not None:
            if p.tag == f"{W}txbxContent":
                inside = True
                break
            p = p.getparent()
        if not inside:
            parts.append(t.text or "")
    return " ".join(parts)


def _has_contact(text: str) -> bool:
    return bool(EMAIL.search(text) or PHONE.search(text))


def _docx_structure(path: Path) -> list[dict]:
    import docx
    d = docx.Document(str(path))
    body = d.element.body
    out = []

    side = " ".join(_texts(part._element) for s in d.sections for part in (s.header, s.footer))
    boxes = " ".join(_texts(b) for b in body.iter(f"{W}txbxContent"))
    if _has_contact(side + " " + boxes) and not _has_contact(_body_text_outside_boxes(body)):
        out.append(finding("contact_in_header", "fix_first", "Your email and phone are only in the page header or a text box",
                           "Some systems skip headers, footers and text boxes, so your application can arrive with no way "
                           "to reach you. Put the contact line in the page itself."))
    else:
        out.append(finding("contact_in_header", "right", "Contact details are in the page itself"))

    tables = [t for t in body.iter(f"{W}tbl")]
    out.append(finding("tables", "fix_first", "Part of your resume sits in a table",
                       "Some systems read tables cell by cell or row by row, so a skills grid can come out as one jumbled "
                       "line. A plain list reads the same everywhere.") if tables else
               finding("tables", "right", "No tables"))

    cols = [c for c in body.iter(f"{W}cols") if int(c.get(f"{W}num") or 1) > 1]
    out.append(finding("columns", "fix_first", "The page is set in two columns",
                       "Systems often read straight across both columns, mixing your sidebar into your job history. One "
                       "column is safest.") if cols else
               finding("columns", "right", "One column"))

    paras = list(body.iter(f"{W}p"))
    pics = [i for i, p in enumerate(paras)
            if any(True for _ in p.iter(f"{W}drawing"))
            or any("imagedata" in (e.tag or "") for e in p.iter() if isinstance(e.tag, str))]
    if pics and min(pics) < 3:
        out.append(finding("images", "fix_first", "There's a picture at the top of page 1",
                           "In the US a photo is usually left off, and systems can't read pictures or text inside them."))
    elif pics:
        out.append(finding("images", "worth_a_look", "Your resume has pictures or graphics",
                           "Systems skip them, so anything they say (a logo, a skills chart) is lost. Say it in words."))
    else:
        out.append(finding("images", "right", "No pictures or graphics"))
    return out


def _pdf_structure(path: Path) -> list[dict]:
    try:
        from pypdf import PdfReader
        has = any(len(p.images) for p in PdfReader(str(path)).pages)
    except Exception:  # noqa: BLE001  an unreadable image table is not the person's problem
        has = False
    return [finding("images", "worth_a_look", "Your resume has pictures or graphics",
                    "Systems skip them, so anything they say (a logo, a skills chart) is lost. Say it in words.") if has else
            finding("images", "right", "No pictures or graphics")]


def structure(path: Path) -> list[dict]:
    return _pdf_structure(path) if _is_pdf(path) else _docx_structure(path)


# ---- text ----------------------------------------------------------------------------------------------------------

def _headings(lines: list[str]) -> list[str]:
    odd = []
    for i, ln in enumerate(lines):
        s = ln.strip().rstrip(":").strip()
        if i == 0 or not s or len(s.split()) > 4 or any(c.isdigit() for c in s) or "|" in s or _has_contact(s):
            continue
        if SPACED.search(s):
            continue
        letters = [c for c in s if c.isalpha()]
        if letters and all(c.isupper() for c in letters) and s.lower() not in KNOWN_HEADINGS:
            odd.append(s)
    return odd


def text_checks(text: str) -> list[dict]:
    from .preflight import DATE_RANGE
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    out = []

    spaced = [ln.strip() for ln in lines if SPACED.search(ln)]
    out.append(finding("spaced_letters", "fix_first", "A heading is spaced out letter by letter",
                       "Systems read \"S K I L L S\" as six one-letter words and can miss the section. Type it as one word.",
                       spaced[0]) if spaced else
               finding("spaced_letters", "right", "Headings are typed as whole words"))

    odd = _headings(lines)
    out.append(finding("headings", "worth_a_look", "Some section names aren't ones most systems know",
                       "Systems sort your resume by its headings. " + ", ".join(f'"{h}"' for h in odd[:4]) +
                       " may not be recognised; \"Experience\", \"Education\" and \"Skills\" always are.") if odd else
               finding("headings", "right", "Section names systems know"))

    out.append(finding("dates", "right", "Your roles have dates") if DATE_RANGE.search(text or "") else
               finding("dates", "worth_a_look", "No dates found for your roles",
                       "Systems and recruiters look for a start and end date (month and year, or year) on each role."))

    has_email, has_phone = bool(EMAIL.search(text or "")), bool(PHONE.search(text or ""))
    if has_email and has_phone:
        out.append(finding("contact_missing", "right", "Email and phone are there"))
    else:
        missing = " and ".join(x for x, ok in (("an email address", has_email), ("a phone number", has_phone)) if not ok)
        short = " or ".join(x for x, ok in (("email", has_email), ("phone number", has_phone)) if not ok)
        out.append(finding("contact_missing", "fix_first", f"No {short} found",
                           f"Add {missing} to the top of the page so a recruiter can reach you."))
    return out


# ---- words: possible typos and words from saved roles -------------------------------------------------------------

WORD = re.compile(r"[A-Za-z][A-Za-z'-]*[A-Za-z]")
GENERIC = set("""experience team work years year skills ability strong including role across help support business new
also within using use well able must high level based help partner build building ensure working preferred required
requirements responsibilities qualifications opportunity company benefits job position candidate apply salary range
time full us you your our we who what will more other any all one two three plus etc may can such related relevant
knowledge understanding excellent good great communication written verbal environment fast paced paced day days week
equal employer status applicants without regard national origin race color religion sex gender disability veteran
""".split())


def _known_words(text: str) -> set[str]:
    return {w.lower() for w in WORD.findall(text or "")}


def allowlist(root: Path, roles: list[dict], dismissed: set[str]) -> set[str]:
    """Words never called typos: the person's own notes, the saved postings, and words they said were fine."""
    allow = {w.lower() for w in dismissed}
    ctx = Path(root) / "materials" / "context"
    if ctx.is_dir():
        for p in ctx.glob("*.md"):
            try:
                allow |= _known_words(p.read_text())
            except OSError:
                pass
    for r in roles:
        allow |= _known_words(" ".join(str(r.get(k) or "") for k in ("title", "company", "description")))
    return allow


def spelling(text: str, allow: set[str]) -> list[dict]:
    """Possible typos, at most 10. Only lower-case words of 5+ letters that the dictionary doesn't know AND that are one
    letter away from a word it does know, so tools, names and jargon ("dbt", "Kubernetes", "onboarding") stay quiet."""
    try:
        from spellchecker import SpellChecker
    except ImportError:  # updated with git pull but not reinstalled: no typo check rather than a broken page
        return []
    sc = SpellChecker(distance=1)
    out, seen = [], set()
    for w in WORD.findall(text or ""):
        lw = w.lower()
        if lw in seen or w != lw or len(lw) < 5 or "-" in lw or "'" in lw or lw in allow:
            continue
        seen.add(lw)
        if lw in sc:
            continue
        fix = sc.correction(lw)
        if not fix or fix == lw or lw.startswith(fix) or fix.startswith(lw):
            continue
        out.append(finding(f"typo:{lw}", "worth_a_look", f'Possible typo: "{lw}"',
                           f'Did you mean "{fix}"? If the word is right, mark it fine and it won\'t come up again.', w))
        if len(out) == 10:
            break
    return out


def keywords(text: str, roles: list[dict]) -> dict | None:
    """Words that show up in many of the person's saved roles and nowhere in their resume. A list, never a percentage."""
    from .rank import _words
    if len(roles) < 3:
        return None
    have = set(_words(text))
    have |= {w.rstrip("s") for w in have}
    counts: dict[str, int] = {}
    for r in roles:
        for w in set(_words(r.get("description") or "")):
            counts[w] = counts.get(w, 0) + 1
    n = len(roles)
    miss = [(c, w) for w, c in counts.items()
            if c >= 3 and c * 3 >= n and w not in GENERIC and w not in have and w.rstrip("s") not in have
            and w.isalpha() and len(w) > 2]
    if not miss:
        return None
    miss.sort(key=lambda x: (-x[0], x[1]))
    listed = ", ".join(f"{w} (in {c} of your {n} saved roles)" for c, w in miss[:8])
    return finding("keywords", "worth_a_look", "Words your saved roles use that your resume doesn't",
                   f"{listed}. Only add a word if it describes work you've really done.")


def saved_roles(db, today, limit: int = 30) -> list[dict]:
    """Roles the person cared about: prepared, filled or submitted in the last 60 days, plus starred leads."""
    from datetime import timedelta
    from . import leads
    since = (today - timedelta(days=60)).isoformat()
    rows = [dict(r) for r in db.conn.execute(
        "select id, title, company, description, coalesce(submitted_at, found_at) as at from jobs"
        " where status in ('prepped', 'filled', 'submitted') and substr(coalesce(submitted_at, found_at), 1, 10) >= ?",
        (since,))]
    seen = {r["id"] for r in rows}
    leads.ensure(db)
    for r in db.conn.execute(
            "select l.title, l.company, coalesce(j.description, l.description, '') as description, l.last_seen as at, l.job_id"
            " from leads l left join jobs j on j.id = l.job_id where l.status = 'starred'"):
        if r["job_id"] and r["job_id"] in seen:
            continue
        rows.append(dict(r))
    rows.sort(key=lambda r: str(r.get("at") or ""), reverse=True)
    return [{"title": r.get("title") or "", "company": r.get("company") or "", "description": r.get("description") or ""}
            for r in rows[:limit]]


def all_text(path: Path) -> str:
    """Body text plus headers, footers and text boxes (for "is the contact anywhere at all")."""
    text = read_text(path)
    if _is_pdf(path):
        return text
    import docx
    d = docx.Document(str(path))
    side = " ".join(_texts(part._element) for s in d.sections for part in (s.header, s.footer))
    boxes = " ".join(_texts(b) for b in d.element.body.iter(f"{W}txbxContent"))
    return "\n".join(x for x in (text, side, boxes) if x.strip())


# ---- storage --------------------------------------------------------------------------------------------------------

SCHEMA = """
create table if not exists resume_check (   -- one free check per resume file, and the advanced reviews of it
  id integer primary key, file_sha text, kind text, made_at text, findings text, status text,
  started_at text, tokens_est integer, note text
);
create table if not exists resume_dismissed ( -- findings the person said were fine ("It's fine", "Not for me")
  file_sha text, finding_id text, primary key (file_sha, finding_id)
);
"""


def ensure(db) -> None:
    db.conn.executescript(SCHEMA)


def sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(row) -> dict:
    d = dict(row)
    try:
        d["findings"] = json.loads(d.get("findings") or "null")
    except ValueError:
        d["findings"] = None
    return d


def dismissed(db, file_sha: str) -> set[str]:
    ensure(db)
    return {r[0] for r in db.conn.execute("select finding_id from resume_dismissed where file_sha = ?", (file_sha,))}


def dismiss(db, file_sha: str, finding_id: str) -> None:
    ensure(db)
    db.conn.execute("insert or ignore into resume_dismissed (file_sha, finding_id) values (?, ?)", (file_sha, finding_id))
    db.conn.commit()


def _fine_words(db) -> set[str]:
    return {r[0][5:] for r in db.conn.execute("select finding_id from resume_dismissed where finding_id like 'typo:%'")}


def run_free(db, settings, now) -> dict | None:
    """The free check of the current resume, stored once per file. None when there's no resume yet."""
    ensure(db)
    path = reviewed_file(settings)
    if not path or not path.exists():
        return None
    digest = sha(path)
    row = db.conn.execute("select * from resume_check where kind = 'free' and file_sha = ? order by id desc limit 1",
                          (digest,)).fetchone()
    if row:
        return _load(row)
    findings = check_file(path)
    if not any(f["id"] in ("no_text", "file_type") and f["group"] != "right" for f in findings):
        from .resume_rebuild import RebuildError
        try:
            text = read_text(path)
        except (RebuildError, Exception):  # noqa: BLE001
            text = ""
        roles = saved_roles(db, now.date())
        findings += spelling(text, allowlist(settings.root, roles, _fine_words(db)))
        if (k := keywords(text, roles)):
            findings.append(k)
        from . import resumewording
        resumewording.prune(db, settings, text, digest)  # accepted lines still in the new resume carry over
    cur = db.conn.execute("insert into resume_check (file_sha, kind, made_at, findings, status) values (?, 'free', ?, ?, 'done')",
                          (digest, now.isoformat(timespec="seconds"), json.dumps(findings)))
    db.conn.commit()
    return _load(db.conn.execute("select * from resume_check where id = ?", (cur.lastrowid,)).fetchone())


def latest(db, settings, kind: str) -> dict | None:
    """The newest row of this kind, with stale=True when the resume file has changed since."""
    ensure(db)
    row = db.conn.execute("select * from resume_check where kind = ? order by id desc limit 1", (kind,)).fetchone()
    if not row:
        return None
    d = _load(row)
    path = reviewed_file(settings)
    d["stale"] = not (path and path.exists() and sha(path) == d["file_sha"])
    return d


def visible(findings, gone: set[str]) -> dict[str, list[dict]]:
    out = {g: [] for g in GROUPS}
    for f in findings or []:
        if f.get("id") not in gone and f.get("group") in out:
            out[f["group"]].append(f)
    return out


def check_file(path: Path) -> list[dict]:
    """Everything the free check can say about one file, without the word checks (spelling and keywords)."""
    from .resume_rebuild import RebuildError
    out = file_checks(path)
    if any(x["id"] == "file_type" and x["group"] != "right" for x in out):
        return out
    try:
        text = all_text(path)
    except RebuildError:
        return out + [finding("no_text", "fix_first", "We can't read any text in this file",
                              "It looks like a scan or a picture of a resume. Systems can't read it either. Upload the "
                              "Word file, or a PDF saved from Word or Google Docs.")]
    except Exception:  # noqa: BLE001  a .docx python-docx can't open
        return out + [finding("no_text", "fix_first", "We couldn't open this file",
                              "Save it again from Word or Google Docs and upload it once more.")]
    return out + structure(path) + text_checks(text)
