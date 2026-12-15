"""Find on LinkedIn (2026-12-15): people at a job's company, read from LinkedIn's people search in the jobsearchPal
browser window on the person's own computer (the desktop app; the same window and profile as Finish it here, so
LinkedIn's sign-in is kept between uses).

Pal opens LinkedIn's people search for the company. The person signs in there themselves if LinkedIn asks (Pal never
sees or types a password, and stops at any check or captcha), may narrow the search with LinkedIn's own filters, and
presses Read this page on the job page. Only then does Pal read the names, headlines and profile links on the page that
is showing. Nothing else: it doesn't scroll, turn pages, open profiles, or click, connect or message anyone. At most
PER_READ people a read and READS_PER_DAY reads a day, to keep it light; LinkedIn's terms don't allow automated reading
and can limit an account that does a lot of it, which the button's confirm says.

Each person read is saved to found_people (source "linkedin") with a role guessed from their headline and a short
connection note built here from a template (no AI credit), for the person to copy and send themselves.
"""
from __future__ import annotations

import queue
import re
import threading
import time
from datetime import date
from urllib.parse import quote_plus, urlsplit

from . import people
from .finish_here import NO_BROWSER, PROFILE_BUSY, ProfileBusy, launch_local

PER_READ = 10
READS_PER_DAY = 10
IDLE_S = 30 * 60          # a forgotten window is closed after this long without a read
READ_WAIT_S = 30          # how long the job page waits for a read
SEARCH = "https://www.linkedin.com/search/results/people/?keywords="
WHY = "on LinkedIn's people search"
LIVE = ("opening", "sign_in", "ready", "reading")

SIGN_IN_PATHS = ("/login", "/uas/", "/checkpoint/", "/authwall", "/signup")
NOT_A_NAME = {"linkedin member"}  # people outside the person's network: LinkedIn hides the name
JUNK = re.compile(r"^(•|·)?\s*(1st|2nd|3rd\+?|3rd|connect|message|follow|pending|view .*profile|status is \w+|"
                  r"\d+ mutual connections?|.* is a mutual connection|.* are mutual connections|current:|past:|"
                  r"summary:|skills:|provides services.*|premium|open to work|hiring)\s*$", re.I)
DEGREE = re.compile(r"\b(1st|2nd|3rd\+?)(?![a-z0-9])", re.I)

# Reads the result cards on the page that is showing: for each profile link inside the results, the link and the
# visible lines of its card. No clicks, no scrolling, no other pages. Sorting the lines out is done in Python (clean).
EXTRACT_JS = r"""() => {
  const root = document.querySelector('main') || document.body;
  const out = [], seen = new Set();
  for (const a of root.querySelectorAll('a[href*="/in/"]')) {
    const card = a.closest('li') || a.closest('[data-chameleon-result-urn]') || a.parentElement;
    if (!card || seen.has(card)) continue;
    seen.add(card);
    const lines = (card.innerText || '').split('\n').map(s => s.trim()).filter(Boolean);
    const named = a.querySelector('span[aria-hidden="true"]');
    out.push({link: a.href, name: named ? named.innerText.trim() : '', lines: lines.slice(0, 12)});
    if (out.length >= 40) break;
  }
  return out;
}"""


def search_url(company: str) -> str:
    """LinkedIn's people search for the company. The person can narrow it there (Current company, 2nd degree...)."""
    return SEARCH + quote_plus((company or "").strip())


def is_people_search(url: str) -> bool:
    u = urlsplit(url or "")
    return (u.scheme == "https" and (u.hostname or "").endswith("linkedin.com")
            and u.path.startswith("/search/results/people"))


def needs_sign_in(url: str) -> bool:
    u = urlsplit(url or "")
    if not (u.hostname or "").endswith("linkedin.com"):
        return False
    return u.path.startswith(SIGN_IN_PATHS) or u.path in ("", "/")


def profile_link(href: str) -> str:
    """https://www.linkedin.com/in/<slug>/ from a result link, dropping tracking bits; "" when it isn't one."""
    u = urlsplit(href or "")
    if u.scheme != "https" or not (u.hostname or "").endswith("linkedin.com"):
        return ""
    m = re.match(r"^/in/([A-Za-z0-9\-_%]+)/?", u.path)
    if not m or m.group(1).upper().startswith("ACo"):  # an opaque id for someone out of network, not a profile name
        return ""
    return f"https://www.linkedin.com/in/{m.group(1)}/"


def _name(raw: dict) -> str:
    name = (raw.get("name") or "").strip()
    if not name:
        lines = raw.get("lines") or []
        name = lines[0] if lines else ""
    name = re.split(r"\s+[•·]\s+|\n", name)[0]
    name = re.sub(r"^View\s+|['’]s\s+profile$", "", name, flags=re.I).strip()
    return " ".join(name.split())[:120]


def clean(rows: list[dict], limit: int = PER_READ) -> list[dict]:
    """[{name, title, location, link, degree}] from what EXTRACT_JS read: one per profile, hidden names skipped."""
    out, seen = [], set()
    for raw in rows or []:
        link = profile_link(raw.get("link") or "")
        name = _name(raw)
        if not link or link in seen or not name or name.lower() in NOT_A_NAME or len(name) < 2:
            continue
        seen.add(link)
        degree, rest = "", []
        for line in raw.get("lines") or []:
            line = " ".join(str(line).split())
            m = DEGREE.search(line)
            if m and not degree and len(line) < 40:
                degree = m.group(1)
            if not line or line == name or line.startswith(name) or JUNK.match(line):
                continue
            rest.append(line)
        out.append({"name": name, "title": rest[0][:160] if rest else "", "location": rest[1][:80] if len(rest) > 1 else "",
                    "link": link, "degree": degree})
        if len(out) >= limit:
            break
    return out


def role_for(title: str) -> str:
    t = (title or "").lower()
    if re.search(r"recruit|talent|sourc|people partner|hr business partner|human resources", t):
        return "recruiter"
    if re.search(r"\b(manager|director|head of|vp|vice president|chief|lead|principal|cto|cdo)\b", t):
        return "manager"
    return "peer"


def draft_note(person: dict, job: dict, me: str = "") -> str:
    """A short connection note, under LinkedIn's 300 characters, built here (no AI). The person edits it on the page."""
    first = (person.get("name") or "").split()[0] if person.get("name") else ""
    company, title = (job.get("company") or "").strip(), (job.get("title") or "").strip()
    role = person.get("role") or role_for(person.get("title") or "")
    hi = f"Hi {first}," if first else "Hi,"
    sign = f" Thanks, {me}" if me else " Thanks!"
    if role == "recruiter":
        body = f" I'm applying for the {title} role at {company} and would love to connect. Happy to share more about my background."
    elif role == "manager":
        body = f" I'm applying for the {title} role at {company}. I'd love to connect and hear what your team is working on."
    else:
        body = f" I'm applying for the {title} role at {company} and would love to hear what the work is like there."
    note = hi + body + sign
    if people.clean_note(note) is None:  # a very long title: drop it
        note = hi + f" I'm applying for a role at {company} and would love to connect." + sign
    return people.clean_note(note) or ""


def save(db, job: dict, found: list[dict], me: str = "") -> int:
    """Saves the people read to the job's company; returns how many are new there."""
    people.ensure(db)
    before = len(people.found_by_search(db, job.get("company") or ""))
    for p in found:
        role = role_for(p.get("title") or "")
        why = WHY + (", already a connection" if p.get("degree") == "1st" else f", {p['degree']}" if p.get("degree") else "")
        people.add_found(db, p["name"], job.get("company") or "", p.get("title") or "", p["link"], source="linkedin",
                         why=why, job_id=str(job.get("id") or ""), role=role,
                         note=draft_note({**p, "role": role}, job, me))
    return len(people.found_by_search(db, job.get("company") or "")) - before


# ---- how often: READS_PER_DAY ------------------------------------------------------------------------------------

def _ensure_reads(db) -> None:
    db.conn.execute("create table if not exists linkedin_reads (day text primary key, n integer)")


def reads_today(db, today: date | None = None) -> int:
    _ensure_reads(db)
    r = db.conn.execute("select n from linkedin_reads where day = ?", ((today or date.today()).isoformat(),)).fetchone()
    return int(r[0]) if r else 0


def count_read(db, today: date | None = None) -> None:
    _ensure_reads(db)
    with db.conn:
        db.conn.execute("insert into linkedin_reads (day, n) values (?, 1) on conflict(day) do update set n = n + 1",
                        ((today or date.today()).isoformat(),))


# ---- the window ----------------------------------------------------------------------------------------------------

class Look:
    """One LinkedIn window at a time, owned by a worker thread (Playwright's sync API is single-threaded). The job
    page asks it to read; the read runs on that thread and the answer comes back through a queue."""

    def __init__(self, local, launcher=None):
        self.local = local
        self._launch = launcher or launch_local
        self._lock = threading.Lock()
        self._cmds: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._st = {"job_id": "", "state": "closed", "error": "", "last": 0.0}

    def status(self) -> dict:
        with self._lock:
            return dict(self._st)

    def _set(self, **kw):
        with self._lock:
            self._st.update(kw)

    def open(self, job_id: str, company: str) -> dict:
        with self._lock:
            if self._thread is not None and self._thread.is_alive() and self._st["state"] in LIVE:
                if self._st["job_id"] != job_id:
                    self._cmds.put(("goto", (job_id, company)))
                    self._st.update(job_id=job_id, state="opening", error="", last=time.time())
                return {"started": True}
            self._cmds = queue.Queue()
            self._st = {"job_id": job_id, "state": "opening", "error": "", "last": time.time()}
            self._thread = threading.Thread(target=self._run, args=(company, self._cmds), daemon=True,
                                            name=f"linkedin-look {job_id}")
            self._thread.start()
        return {"started": True}

    def read(self, timeout: float = READ_WAIT_S) -> dict:
        """{"people": [...]} or {"error": "..."}: what the window's page shows now."""
        if self.status()["state"] not in ("ready", "sign_in"):
            return {"error": "The LinkedIn window isn't open. Press Find on LinkedIn again."}
        answer: queue.Queue = queue.Queue()
        self._cmds.put(("read", answer))
        try:
            return answer.get(timeout=timeout)
        except queue.Empty:
            return {"error": "LinkedIn took too long to answer. Try Read this page again."}

    def close(self) -> None:
        self._cmds.put(("close", None))
        self._set(state="closed")

    def _run(self, company: str, cmds: queue.Queue):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                try:
                    ctx, _name = self._launch(p, self.local)
                except ProfileBusy:
                    self._set(state="error", error=PROFILE_BUSY)
                    return
                except Exception:
                    self._set(state="error", error=NO_BROWSER)
                    return
                try:
                    self._loop(ctx, company, cmds)
                finally:
                    try:
                        ctx.close()  # the profile, and LinkedIn's sign-in, stay on disk
                    except Exception:
                        pass
        except Exception:  # the window was closed under us, or Playwright went away
            if self.status()["state"] in LIVE:
                self._set(state="error", error="We lost the LinkedIn window. Press Find on LinkedIn to open it again.")
        finally:
            if self.status()["state"] in LIVE:
                self._set(state="closed")

    def _loop(self, ctx, company: str, cmds: queue.Queue):
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(15000)
        page.goto(search_url(company), wait_until="domcontentloaded", timeout=45000)
        page.bring_to_front()
        self._set(state="sign_in" if needs_sign_in(page.url) else "ready", last=time.time())
        while True:
            try:
                kind, arg = cmds.get(timeout=1.0)
            except queue.Empty:
                if page.is_closed():
                    self._set(state="closed")
                    return
                if self.status()["state"] in ("sign_in", "ready"):
                    self._set(state="sign_in" if needs_sign_in(page.url) else "ready")
                if time.time() - self.status()["last"] > IDLE_S:
                    self._set(state="closed")
                    return
                continue
            if kind == "close":
                return
            if kind == "goto":
                job_id, company = arg
                page.goto(search_url(company), wait_until="domcontentloaded", timeout=45000)
                page.bring_to_front()
                self._set(state="sign_in" if needs_sign_in(page.url) else "ready", last=time.time())
            if kind == "read":
                arg.put(self._read(page))

    def _read(self, page) -> dict:
        self._set(last=time.time())
        if needs_sign_in(page.url):
            self._set(state="sign_in")
            return {"error": "LinkedIn wants you to sign in first. Sign in in the jobsearchPal window, then press "
                             "Read this page."}
        if not is_people_search(page.url):
            return {"error": "The window isn't showing a LinkedIn people search. Go back to the search results, "
                             "then press Read this page."}
        self._set(state="reading")
        try:
            rows = page.evaluate(EXTRACT_JS)
        except Exception:
            rows = []
        finally:
            self._set(state="ready")
        return {"people": clean(rows if isinstance(rows, list) else [])}
