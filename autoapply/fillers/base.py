"""Playwright form filler for Greenhouse, Lever and Ashby application pages.

Flow: scan() lists the questions, the caller (Claude or the LLM pipeline) writes a plan of
answers, fill() fills everything and stops before Submit, submit() refills and clicks
Submit only when the plan is marked approved by you.

Plan shape:
  {"url": "...", "ats": "greenhouse",
   "files": {"resume": "/path/resume.pdf", "cover_letter": "/path/cover.pdf"},
   "answers": {"<question label>": "<value>" | ["<checkbox option>", ...]},
   "approved": {"<held question label>": "<value>"},   # consents/demographics you decided
   "held_reviewed": false,     # true once you've saved the review page: then only "approved" counts
   "approved_by_user": false}

Held questions (consents, self-ID) are never answered by the agent. Before you've reviewed them, the
filler pre-fills them from your own standing answers (profile.yaml `standing_answers`, set on the Setup
page) and lists them on the review page for you to check.
"""
from __future__ import annotations

import contextlib
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from .pace import Pace
from .pace import current as current_pace

SCAN_JS = (Path(__file__).parent / "scan.js").read_text()


@dataclass
class ATS:
    name: str
    host: str
    submit: str
    success: str          # regex of text shown after a good submit

    def form_url(self, url: str) -> str:
        if self.name == "lever" and not url.rstrip("/").endswith("/apply"):
            return url.rstrip("/") + "/apply"
        if self.name == "ashby" and not url.rstrip("/").endswith("/application"):
            return url.rstrip("/") + "/application"
        return url


ATS_LIST = [
    ATS("greenhouse", "greenhouse.io", "button[type=submit], #submit_app, input[type=submit]",
        r"thank you for applying|application (has been )?(received|submitted)"),
    ATS("lever", "lever.co", "button#btn-submit, button[type=submit]",
        r"application submitted|thanks for applying|thank you for applying"),
    ATS("ashby", "ashbyhq.com", "button:has-text('Submit Application'), button[type=submit]",
        r"thank you for applying|application (was )?submitted|successfully submitted"),
]
GENERIC = ATS("generic", "", "button[type=submit], input[type=submit]", r"thank you|submitted|received")


def detect(url: str, ats: str | None = None) -> ATS:
    for a in ATS_LIST:
        if a.name == ats or (a.host and a.host in url):
            return a
    return GENERIC


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", (s or "").lower())).strip()


@dataclass
class Report:
    url: str
    filled: list = field(default_factory=list)       # [label, value, source]
    held: list = field(default_factory=list)         # consents/demographics waiting on you
    unanswered: list = field(default_factory=list)   # [label, kind, required, options]
    errors: list = field(default_factory=list)
    screenshot: str = ""
    submitted: bool = False
    submit_clicked: bool = False   # True once Submit was pressed, even if no confirmation was seen
    confirmation: str = ""
    closed: bool = False           # the company took the posting down: nothing was filled or sent
    verification: bool = False     # the site showed a bot check (captcha frame) after filling or at Submit (fillers/pace.py)
    checked_only: bool = False     # read and worked out, nothing typed: the real fill happens when the person opens it

    @property
    def blocking(self) -> list:
        return [u for u in self.unanswered if u["required"]] + [h for h in self.held if h["required"] and not h.get("value")]

    @property
    def closed_error(self) -> str | None:
        """What to store as the job's error after a fill: the closed-posting message, or None (all clear)."""
        return next((e["error"] for e in self.errors if e["label"] == "(posting)"), None) if self.closed else None

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__} | {"blocking": self.blocking}


# ---------- answer resolution ----------

FILE_SLOTS = [("cover_letter", r"cover"), ("resume", r"resume|cv\b|curriculum")]


def _lookup(answers: dict, label: str):
    if not answers:
        return None
    n = norm(label)
    table = {norm(k): v for k, v in answers.items()}
    if n in table:
        return table[n]
    # Labels on the page often carry extra helper text, so accept a key contained in the label,
    # but only a substantial one: a short key like "country" must not claim a long question
    # that merely mentions the word.
    for k, v in sorted(table.items(), key=lambda kv: -len(kv[0])):
        if not k:
            continue
        if n.startswith(k) or k.startswith(n):
            return v
        if k in n and (len(k.split()) >= 4 or len(k) >= 0.5 * len(n)):
            return v
    return None


CHOICE_KINDS = ("select", "radio", "checkbox")


def _option_texts(f: dict) -> list[str]:
    return [o if isinstance(o, str) else o["text"] for o in f.get("options") or []]


def _fits(f: dict, value) -> bool:
    """A choice question takes only a value one of its options matches. Ashby labels the text-message consent
    radio "Phone" too, so the profile's phone number must not land there as a failed answer."""
    texts = _option_texts(f)
    if f["kind"] not in CHOICE_KINDS or not texts:
        return True
    return all(_best_option(texts, str(w)) for w in (value if isinstance(value, list) else [value]))


def resolve(f: dict, plan: dict, profile: dict, siblings: set[str] | None = None) -> tuple[object, str]:
    """Returns (value, source). source: plan | profile | approved | file | held | ''.

    siblings: options of choice questions on the same page with this same label. A text field skips a saved
    answer that is one of them: that answer was meant for the choice question, not for this field."""
    label = f["label"]
    if f["kind"] == "file":
        for slot, pat in FILE_SLOTS:
            if re.search(pat, label, re.I) and plan.get("files", {}).get(slot):
                return plan["files"][slot], "file"
        return None, ""
    held = any(re.search(p, label, re.I) for p in profile.get("hold_for_review", []))
    if held:
        v = _lookup(plan.get("approved", {}), label)
        if v is not None:
            return v, "approved"
        if not plan.get("held_reviewed"):  # once you've reviewed, a blank stays blank
            for rule in profile.get("standing_answers") or []:
                if re.search(rule.get("match", "$^"), label, re.I) and rule.get("value") not in (None, ""):
                    if f["kind"] == "checkbox_single" and str(rule["value"]).lower() not in ("yes", "true", "1"):
                        continue
                    return rule["value"], "standing"
        return None, "held"
    v = _lookup(plan.get("answers", {}), label)
    meant_elsewhere = f["kind"] not in CHOICE_KINDS and v is not None and norm(str(v)) in (siblings or set())
    if v is not None and _fits(f, v) and not meant_elsewhere:
        return v, "plan"
    for rule in profile.get("rules", []):
        if "kinds" in rule and f["kind"] not in rule["kinds"]:
            continue
        if re.search(rule["match"], label, re.I):
            v = profile.get(rule["key"]) if "key" in rule else rule.get("value")
            if v not in (None, "") and not _fits(f, v):
                continue  # e.g. a phone number offered to a yes/no question that happens to be labelled "Phone"
            return v, "profile"
    return None, ""


# ---------- filling primitives ----------

def _best_option(options: list[str], want: str) -> str | None:
    w = norm(want)
    opts = [(o, norm(o)) for o in options]
    for test in (lambda o: o == w, lambda o: o.startswith(w), lambda o: w in o, lambda o: o and o in w):
        for raw, o in opts:
            if test(o):
                return raw
    return None


MENU_JS = """(el, tag) => {
  // Options of the menu this combobox opened: its aria-controls listbox, else a menu inside its
  // own select container. Never the page-wide list (a phone-country picker keeps one open).
  const vis = o => o.getClientRects().length > 0;
  const ids = (el.getAttribute("aria-controls") || el.getAttribute("aria-owns") || "").split(" ").filter(Boolean);
  let opts = ids.flatMap(id => [...(document.getElementById(id)?.querySelectorAll("[role=option], [class*=select__option]") || [])]);
  if (!opts.length) {
    const box = el.closest("[class*=select__container], [class*=select-shell], .select, [class*=combobox]");
    if (box) opts = [...box.querySelectorAll("[role=option], [class*=select__option]")];
  }
  opts = [...new Set(opts)].filter(vis);
  opts.forEach((o, i) => o.setAttribute("data-aa-opt", tag + "-" + i));
  return opts.map(o => o.innerText.trim());
}"""


def _menu_texts(page: Page, el, tag: str, wait_ms: int) -> list[str]:
    """Option texts of the dropdown el opened, waiting up to wait_ms for them to render."""
    deadline = time.time() + wait_ms / 1000
    while True:
        texts = el.evaluate(MENU_JS, tag)
        if texts or time.time() > deadline:
            return texts
        page.wait_for_timeout(200)


def _click_option(page: Page, tag: str, index: int):
    page.locator(f'[data-aa-opt="{tag}-{index}"]').first.click()


def _combobox_options(page: Page, f: dict) -> list[str]:
    """Opens a dropdown just long enough to read its choices (Greenhouse loads them on open)."""
    el = page.locator(f'[data-aa-id="{f["id"]}"]')
    try:
        el.click()
        texts = _menu_texts(page, el, f["id"], wait_ms=1500)
        page.keyboard.press("Escape")
        return texts
    except Exception:
        return []


def _check_one(f: dict, value) -> str | None:
    """What _set_one would say about this answer, without touching the page (the morning run's check): an answer the
    form has no option for is caught now, not when the person opens it. A type-to-search box with no options listed
    can't be checked ahead and passes."""
    kind = f["kind"]
    texts = [o if isinstance(o, str) else o["text"] for o in f.get("options") or []]
    if kind == "select" or (kind == "combobox" and texts):
        if not _best_option(texts, str(value)):
            return f"no option like {value!r}" if kind == "select" else f"no option like {value!r} in {texts[:8]}"
    if kind in ("radio", "checkbox"):
        for w in (value if isinstance(value, list) else [value]):
            if _best_option(texts, str(w)) is None:
                return f"no option like {w!r} in {texts}"
    return None


def _set_one(page: Page, f: dict, value, pace: Pace | None = None) -> str | None:
    """Fills a single field at the given pace (fillers/pace.py). Returns an error string, or None on success."""
    pace = pace or Pace.fast()
    el = page.locator(f'[data-aa-id="{f["id"]}"]')
    kind = f["kind"]
    if kind == "file":
        el.set_input_files(str(value))
        return None
    if kind in ("text", "textarea"):
        pace.type_into(page, el, str(value))
        return None
    if kind == "select":
        opt = _best_option(f["options"], str(value))
        if not opt:
            return f"no option like {value!r}"
        pace.move_to(page, el)
        el.select_option(label=opt)
        return None
    if kind == "combobox":
        # react-select style: type, wait for the menu (autocompletes load it async), click the best match.
        pace.move_to(page, el)
        el.click()
        if pace.human:
            pace.type_into(page, el, str(value))
        else:
            el.fill(str(value))
        texts = _menu_texts(page, el, f["id"], wait_ms=3000)
        if texts:  # Enter is never pressed here: on a plain input it would submit the form
            opt = _best_option(texts, str(value))
            if opt is None:
                page.keyboard.press("Escape")
                return f"no option like {value!r} in {texts[:8]}"
            _click_option(page, f["id"], texts.index(opt))
        else:
            page.keyboard.press("Tab")
        return None
    if kind in ("radio", "checkbox", "checkbox_single"):
        wants = value if isinstance(value, list) else [value]
        if kind == "checkbox_single":
            on = str(wants[0]).lower() in ("yes", "true", "1", "checked", "on") or norm(str(wants[0])) == norm(f["options"][0]["text"])
            box = page.locator(f'[data-aa-id="{f["options"][0]["id"]}"]')
            pace.move_to(page, box)
            box.set_checked(on, force=True)
            return None
        texts = [o["text"] for o in f["options"]]
        for w in wants:
            opt = _best_option(texts, str(w))
            if opt is None:
                return f"no option like {w!r} in {texts}"
            oid = f["options"][texts.index(opt)]["id"]
            pace.move_to(page, page.locator(f'[data-aa-id="{oid}"]'))
            page.locator(f'[data-aa-id="{oid}"]').check(force=True)
        return None
    return f"unsupported kind {kind}"


def _open(p, url: str, headless: bool):
    """-> (browser, page, HTTP status of the form page, 0 if unknown)."""
    # AUTOAPPLY_CHROMIUM points at a system Chromium when Playwright's own download isn't used.
    exe = os.environ.get("AUTOAPPLY_CHROMIUM") or None
    browser = p.chromium.launch(headless=headless, executable_path=exe)
    ctx = browser.new_context(viewport={"width": 1280, "height": 1600})
    page = ctx.new_page()
    page.set_default_timeout(8000)
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)  # let React forms mount
    return browser, page, (resp.status if resp else 0)


CLOSED_MSG = "This posting is closed. The company took it down; nothing was sent."
# What the boards themselves show for a removed role. Phrased about the page you asked for ("the job you're looking
# for ...", a sentence that starts "This job ..."), so ordinary ad text like "we are no longer accepting applications
# from agencies" never counts. Read only on the known boards, and only when no Submit button shows up.
CLOSED_TEXT = re.compile(
    r"\bjob not found\b|job you requested was not found"                                             # Ashby
    r"|(job|position|posting|page) you(?: are|'re) looking for (?:is no longer (?:open|available)"     # Greenhouse, Lever
    r"|might have closed|doesn'?t exist|does not exist|was not found|could not be found)"
    r"|(?:^|[.!?]\s+)this (?:job|posting|position) is no longer (?:open|available|accepting applications)\s*[.!]?\s*$"
    r"|(?:^|[.!?]\s+)this (?:job|posting|position) has (?:been )?(?:closed|expired|removed)\s*[.!]?\s*$",
    re.I | re.M)
BOARDS = {"greenhouse", "lever", "ashby"}


def closed_reason(page: Page, a: ATS, status: int, wait_ms: int = 5000) -> str:
    """CLOSED_MSG when the posting is gone (a 404/410, or a known board's own "not found" page), else "".
    Waits up to wait_ms for a Submit button first: React boards can mount it after the page loads."""
    if status in (404, 410):
        return CLOSED_MSG
    if a.name not in BOARDS:
        return ""  # a generic careers page's wording is anyone's
    try:
        try:
            page.locator(f"{a.submit} >> visible=true").first.wait_for(state="visible", timeout=max(wait_ms, 1))
            return ""
        except Exception:
            pass  # no button: read the page
        return CLOSED_MSG if CLOSED_TEXT.search(page.inner_text("body")) else ""
    except Exception:
        return ""


def _closed(page: Page, a: ATS, status: int, report: Report) -> bool:
    reason = closed_reason(page, a, status)
    if reason:
        report.closed = True
        report.errors.append({"label": "(posting)", "error": reason})
    return bool(reason)


def _fill_page(page: Page, plan: dict, profile: dict, report: Report, pace: Pace | None = None, dry: bool = False):
    """Fill every field it can answer. dry: work out every answer and report it the same way, but type nothing and
    don't wait between fields (the morning run's check, 2026-12-02)."""
    pace = None if dry else (pace or current_pace())
    if pace:
        pace.read()
    fields = page.evaluate(SCAN_JS)
    # Upload the resume first: Lever and Ashby parse it and prefill fields we'd overwrite anyway.
    fields.sort(key=lambda f: 0 if f["kind"] == "file" else 1)
    choice_opts: dict[str, set[str]] = {}
    for f in fields:
        if f["kind"] in CHOICE_KINDS:
            choice_opts.setdefault(norm(f["label"]), set()).update(norm(t) for t in _option_texts(f))
    for f in fields:
        value, source = resolve(f, plan, profile, choice_opts.get(norm(f["label"])))
        info = {"label": f["label"], "kind": f["kind"], "required": f.get("required", False),
                "options": [o if isinstance(o, str) else o["text"] for o in f.get("options", [])][:30]}
        if source == "held":
            if f["kind"] == "combobox" and not info["options"]:
                # Greenhouse loads a dropdown's choices only when it opens: read them, so the review page offers
                # "I agree" to pick instead of an empty text box.
                info["options"] = _combobox_options(page, f)[:30]
            report.held.append(info)
            continue
        if source in ("standing", "approved"):
            # Consents and self-ID: filled from your own answers, and always listed for you to check.
            err = None
            try:
                if dry:
                    err = _check_one(f, value)
                else:
                    pace.between()
                    err = _set_one(page, f, value, pace)
            except Exception as e:
                err = str(e).splitlines()[0]
            report.held.append({**info, "value": "" if err else str(value), "prefilled": source == "standing" and not err})
            if err:
                report.errors.append({"label": f["label"], "error": err})
            continue
        if value in (None, ""):
            if f["kind"] == "file" and not info["required"]:
                continue  # an optional extra upload (e.g. "autofill from resume"); the resume slot is filled separately
            report.unanswered.append(info)
            continue
        try:
            err = _check_one(f, value) if dry else None
            if not dry:
                pace.between()
                err = _set_one(page, f, value, pace)
        except Exception as e:
            err = str(e).splitlines()[0]
        if err:
            report.errors.append({"label": f["label"], "error": err})
            report.unanswered.append(info)
        else:
            report.filled.append({"label": f["label"], "value": str(value) if source != "file" else Path(str(value)).name, "source": source})


# ---------- public API ----------

def scan(url: str, ats: str | None = None, headless: bool = True) -> list[dict]:
    """Lists the questions on an application form, for whoever writes the plan."""
    a = detect(url, ats)
    with sync_playwright() as p:
        browser, page, _ = _open(p, a.form_url(url), headless)
        fields = page.evaluate(SCAN_JS)
        for f in fields:
            if f["kind"] == "combobox" and not f.get("options"):
                # Empty here means a type-to-search autocomplete (e.g. city): answer with free text.
                f["options"] = _combobox_options(page, f) or []
                f["autocomplete"] = not f["options"]
        browser.close()
    return [{"label": f["label"], "kind": f["kind"], "required": f.get("required", False),
             "options": [o if isinstance(o, str) else o["text"] for o in f.get("options", [])][:50],
             **({"autocomplete": True} if f.get("autocomplete") else {})}
            for f in fields]


def fill(plan: dict, profile: dict, shot_dir: Path, headless: bool = True, _submit: bool = False,
         check_only: bool = False) -> Report:
    """Fill the form (or, check_only, read it and work out every answer without typing) and report what happened."""
    a = detect(plan["url"], plan.get("ats"))
    url = a.form_url(plan["url"])
    report = Report(url=url, checked_only=check_only)
    shot_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    with sync_playwright() as p:
        browser, page, status = _open(p, url, headless)
        if _closed(page, a, status, report):
            report.screenshot = str(shot_dir / f"{a.name}-{stamp}-closed.png")
            page.screenshot(path=report.screenshot, full_page=True)
            browser.close()
            return report
        _fill_page(page, plan, profile, report, dry=check_only)
        report.verification = _verification(page)
        report.screenshot = str(shot_dir / f"{a.name}-{stamp}-{'checked' if check_only else 'filled'}.png")
        page.screenshot(path=report.screenshot, full_page=True)
        if _submit:
            _do_submit(page, a, report, shot_dir, stamp)
        browser.close()
    return report


CONFIRM_URL = r"confirm|thank|success|submitted"


def _sent_now(page: Page, a: ATS, start_url: str, text_before: bool) -> str:
    """The confirmation the site shows after you press Submit, or "" while the form is still there.
    A move to a /confirmation-style address counts; so does thank-you text, but only text that wasn't already on the
    form and only once the form's Submit button is gone, so a form that says "thank you for your interest" doesn't."""
    url = page.url
    if url != start_url and re.search(CONFIRM_URL, url, re.I):
        return url
    m = re.search(a.success, page.inner_text("body"), re.I)
    if m and not text_before and not page.locator(f"{a.submit} >> visible=true").count():
        return m.group(0)
    return ""


def confirmation_shot(page) -> bytes | None:
    """A full-page PNG of the site's confirmation page: the proof of sending in the DUA record, as the old headless
    Submit saved. None if it can't be taken; a failure here must never stop the job being marked sent."""
    if page is None:
        return None
    try:
        try:
            page.wait_for_load_state("load", timeout=5000)  # an address change can show before the thank-you is drawn
        except Exception:
            pass
        return page.screenshot(full_page=True)
    except Exception:
        return None


def watch_for_sent(page: Page, a: ATS, on_sent=None, poll_ms: int = 1000, max_s: float | None = None,
                   tick=None) -> str:
    """Watches the tab you're finishing in until you close it. Returns the confirmation it saw ("" if none).
    on_sent(confirmation) runs once, as soon as the confirmation shows. Never clicks anything."""
    start_url = page.url
    try:
        text_before = bool(re.search(a.success, page.inner_text("body"), re.I))
    except Exception:
        return ""
    sent, until = "", (time.monotonic() + max_s) if max_s else None
    while until is None or time.monotonic() < until:
        try:
            if page.is_closed():
                break
            if not sent:
                sent = _sent_now(page, a, start_url, text_before)
                if sent and on_sent:
                    on_sent(sent)
            if tick is not None and tick() is False:
                break  # Finish here: Done, idle or closed, decided by the session in this same thread
            page.wait_for_timeout(poll_ms)
        except Exception:  # the tab or the whole browser was closed
            break
    return sent


def handoff(plan: dict, profile: dict, wait: bool = True, on_sent=None, browser=None, on_page=None, tick=None) -> Report:
    """Fills the form in a visible browser and leaves it open for you to finish and submit.

    Never clicks Submit. Uses the installed Google Chrome when there is one. While you finish, it watches for the
    site's confirmation page: report.submitted and report.confirmation say whether it saw one, and on_sent is
    called the moment it does.

    Finish here passes `browser` (the server's browser box, already connected): then only this application's own
    context is opened and closed, never the browser. `on_page(page, report)` runs once the form is filled; `tick()` runs on
    every poll while watching and ends the watch by returning False.
    """
    a = detect(plan["url"], plan.get("ats"))
    url = a.form_url(plan["url"])
    report = Report(url=url)
    with (contextlib.nullcontext() if browser is not None else sync_playwright()) as p:
        own = browser is None
        if own:
            try:
                browser = p.chromium.launch(headless=False, channel="chrome")
            except Exception:
                browser = p.chromium.launch(headless=False, executable_path=os.environ.get("AUTOAPPLY_CHROMIUM") or None)
        ctx = browser.new_context(viewport=None)
        try:
            page = ctx.new_page()
            page.set_default_timeout(8000)
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            closed = _closed(page, a, resp.status if resp else 0, report)
            if not closed:
                _fill_page(page, plan, profile, report)
                report.verification = _verification(page)
            if on_page:
                on_page(page, report)
            if wait and not closed:
                report.confirmation = watch_for_sent(page, a, on_sent, tick=tick)  # you close the tab when done
                report.submitted = bool(report.confirmation)
        finally:
            try:
                (browser if own else ctx).close()
            except Exception:
                pass  # already closed by you
    return report


def submit(plan: dict, profile: dict, shot_dir: Path, headless: bool = True) -> Report:
    """Refills the form and clicks Submit. Refuses unless you approved this plan."""
    if plan.get("approved_by_user") is not True:
        raise PermissionError("plan is not approved_by_user; submit from the review page")
    return fill(plan, profile, shot_dir, headless, _submit=True)


DIAGNOSE_JS = """() => {
  const vis = e => e.getClientRects().length > 0;
  const errors = [...document.querySelectorAll('[aria-invalid="true"], .error, .field-error, [class*="error-message"], [role="alert"]')]
    .filter(vis).map(e => (e.innerText || e.getAttribute("aria-label") || e.name || "").trim()).filter(Boolean);
  const captcha = [...document.querySelectorAll('iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[title*="challenge" i]')]
    .some(f => { const r = f.getBoundingClientRect(); return r.width > 100 && r.height > 100; });
  return {errors: [...new Set(errors)].slice(0, 10), captcha, url: location.href};
}"""


def _verification(page: Page) -> bool:
    """Whether the site is showing a bot check right now (a visible captcha or challenge frame)."""
    try:
        return bool(page.evaluate(DIAGNOSE_JS)["captcha"])
    except Exception:
        return False


def _do_submit(page: Page, a: ATS, report: Report, shot_dir: Path, stamp: str):
    if report.blocking:
        report.errors.append({"label": "(submit)", "error": f"{len(report.blocking)} required question(s) still open"})
        return
    before = page.url
    # Only a button you could see: Lever puts a hidden hCaptcha submit button ahead of the real one.
    button = page.locator(f"{a.submit} >> visible=true").first
    try:
        pace = current_pace()
        pace.before_submit()
        pace.move_to(page, button)
        button.click()
    except Exception:
        report.errors.append({"label": "(submit)", "error": "couldn't find a Submit button to press; "
                              "finish this one from the posting link"})
        report.screenshot = str(shot_dir / f"{a.name}-{stamp}-no-submit.png")
        page.screenshot(path=report.screenshot, full_page=True)
        return
    report.submit_clicked = True
    try:
        # Success shows as thank-you text, or as a move to a /confirmation-style URL (newer Greenhouse boards).
        page.wait_for_function(
            "([re, before]) => new RegExp(re, 'i').test(document.body.innerText)"
            " || (location.href !== before && /confirm|thank|success|submitted/i.test(location.href))",
            arg=[a.success, before], timeout=30000,
        )
        report.submitted = True
        m = re.search(a.success, page.inner_text("body"), re.I)
        report.confirmation = m.group(0) if m else page.url
    except Exception:
        d = page.evaluate(DIAGNOSE_JS)
        if d["captcha"]:
            report.verification = True
            why = "a captcha challenge appeared; finish this one from the posting link"
        elif d["errors"]:
            why = "the form showed errors: " + "; ".join(d["errors"])
        else:
            why = "no confirmation seen; it may still have gone through, so check your email before retrying"
        report.errors.append({"label": "(submit)", "error": why})
    report.screenshot = str(shot_dir / f"{a.name}-{stamp}-after-submit.png")
    page.screenshot(path=report.screenshot, full_page=True)
