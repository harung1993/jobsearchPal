"""Resume check (2026-12-01): the free part, written in code, no AI.

Reads the person's OWN resume (the file they uploaded, which is what they send by hand and what a recruiter sees), not the
tailoring base. Every check comes from research/resume-review-ats-and-recruiters.md (monorepo): the parse failures the ATS
vendors document (Greenhouse, Workday, Taleo) are "Fix first"; softer conventions are "Worth a look"; passing checks become
"Already right" rows. There is no score, on purpose: no source supports one.

Never flagged as a fault, whatever the resume says: gaps, short jobs, length, no degree, signs of age, bullets without
numbers. The advanced review (resumereview.py) handles judgment, as suggestions.
"""
from __future__ import annotations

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


def reviewed_file(settings) -> Path | None:
    """The person's own resume: the original upload when the app rebuilt it, else the base, else a resume PDF."""
    from . import resume_rebuild
    from .setup import materials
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
