"""The code a job site emails while you finish an application (Open it ready to send, 2026-12-02).

While the form is open in the server's browser, a Watcher reads the connected inboxes (read-only, never marking mail
as read) for a new email from that company or its job site, and pulls out the code, so the job page can show it beside
the form. The person puts it in and presses Submit; nothing here types it or sends anything.
Codes are kept in memory only, for the open session: never written to disk or a log.
"""
from __future__ import annotations

import email
import email.policy
import email.utils
import html
import re
from datetime import datetime, timedelta, timezone

#: Job sites that send codes in the company's name (sender domains).
JOB_SITES = ("greenhouse.io", "greenhouse-mail.io", "lever.co", "ashbyhq.com", "myworkday.com", "workday.com",
             "icims.com", "smartrecruiters.com", "workable.com", "jobvite.com", "bamboohr.com", "successfactors.com",
             "taleo.net", "oraclecloud.com", "rippling.com", "teamtailor.com", "recruitee.com", "breezy.hr")

_KEYWORD = re.compile(r"\b(?:verification|security|one[- ]time|confirmation|access|sign[- ]?in|login)?\s*"
                      r"(?:code|passcode|pass code|otp|pin)\b", re.I)
_NOT_THIS_CODE = re.compile(r"(?i)\b(?:zip|postal|post|promo|promotion|discount|coupon|area|country|dress|source|qr|"
                            r"tracking|reference|ref|job|req|requisition)\s*$")
_TOKEN = re.compile(r"(?<![\w-])([A-Za-z0-9]{4,10}|\d{3}[ -]\d{3})(?![\w-])")
_REQ_ID = re.compile(r"^[A-Za-z]{1,3}\d{5,}$")  # a requisition number (JR0012345, R123456), not a code
_WINDOW = 80  # characters after the keyword where the code sits


def _text(body: str) -> str:
    if "<" in body and ">" in body:
        body = re.sub(r"(?is)<(script|style).*?</\1>", " ", body)
        body = re.sub(r"(?s)<[^>]+>", " ", body)
        body = html.unescape(body)
    return re.sub(r"[ \t\r\f\v\u00a0]+", " ", body)


def _looks_like_code(tok: str, right_after: bool) -> bool:
    t = tok.replace(" ", "").replace("-", "")
    if t.isdigit():
        if not 4 <= len(t) <= 8:
            return False
        return not (len(t) == 4 and t.startswith(("19", "20")))  # a year
    if not t.isalnum() or not 6 <= len(t) <= 10 or _REQ_ID.match(t):
        return False
    if any(c.isdigit() for c in t):
        return True
    # Letters only: a code just after "code:" or "code is", in mixed case ("XyZaBcDe"), never a name or a word.
    return right_after and len(t) >= 8 and any(c.islower() for c in t) and sum(c.isupper() for c in t) >= 2


def _find(text: str, exclude: set[str]) -> str | None:
    for m in _KEYWORD.finditer(text):
        if _NOT_THIS_CODE.search(text[max(0, m.start() - 20): m.start()]):
            continue  # "zip code 02139", "promo code SAVE10", "job code ..."
        after = text[m.end(): m.end() + _WINDOW]
        lead = re.match(r"[\s:]*(?:is\b)?[\s:]*", after).end()
        for t in _TOKEN.finditer(after):
            tok = t.group(1)
            if tok.lower() in exclude:
                continue
            if _looks_like_code(tok, right_after=t.start() <= lead):
                return tok.replace(" ", "").replace("-", "")
    return None


def find_code(subject: str, body: str, exclude: tuple[str, ...] = ()) -> str | None:
    """The code in a job site's email, or None. Only a token near words like "code" or "passcode" counts, so a phone
    number, a date, a zip or a job number never does; a letters-only token counts only right after "code:" (names like
    "DoorDash" or "McKenzie" never do). The body is read first, the subject last. exclude: words that are never the
    code (the company's and sender's names)."""
    ex = {w.lower() for w in exclude}
    return _find(_text(body), ex) or _find(_text(subject), ex)


def _domain(addr: str) -> str:
    return (email.utils.parseaddr(addr)[1].rsplit("@", 1)[-1] or "").lower()


def _company_words(company: str) -> list[str]:
    from .people import company_key
    return [w for w in company_key(company).split() if w]


def _has_words(text: str, words: list[str]) -> bool:
    """All the company's words as whole words, or its distinctive first word (4+ letters) on its own."""
    low = text.lower()
    whole = lambda w: re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low) is not None  # noqa: E731
    return all(whole(w) for w in words) or (len(words[0]) >= 4 and whole(words[0]))


def matches(job: dict, sender: str, subject: str, body: str = "") -> bool:
    """Whether an email is from this job's company, or from a job site writing about this company.
    Whole words and whole domain labels only: "Box" is not Dropbox, "Ford" is not Stanford."""
    words = _company_words(job.get("company") or "")
    if not words:
        return False
    dom = _domain(sender)
    labels = re.split(r"[.-]", dom)
    if "".join(words) in labels or (len(words[0]) >= 4 and words[0] in labels):
        return True  # the company's own domain (harborai.com, box.com)
    name = email.utils.parseaddr(sender)[0] or ""
    if _has_words(f"{name} {subject}", words):
        return True  # "Box Recruiting <...>", "...your application to Harbor AI"
    on_job_site = any(dom == d or dom.endswith("." + d) for d in JOB_SITES)
    return bool(on_job_site and body and _has_words(_text(body), words))


def _when(msg) -> float:
    try:
        return email.utils.parsedate_to_datetime(msg["Date"]).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _body(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html")) if hasattr(msg, "get_body") else None
    try:
        return (part or msg).get_content()
    except Exception:
        payload = (part or msg).get_payload(decode=True) or b""
        return payload.decode("utf-8", "replace") if isinstance(payload, bytes) else str(payload)


class Watcher:
    """Reads the connected inboxes for this job's code. poll() returns the newest {code, from, subject, at} or None.

    Headers and the arrival time (INTERNALDATE, set by the mail server, not the sender) come first; a body is fetched
    only for a message that could be this job's code, and each message is looked at once."""

    SLACK_S = 30       # a code sent a moment before the session started (clock skew) still counts
    TIMEOUT_S = 15     # any one network step
    RETRY_S = 60       # after a failed connection or login: providers lock an account that keeps failing
    HEADERS = "(INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"

    def __init__(self, accounts: list[dict], job: dict, since: float, connect=None):
        from . import mailboxes
        self.accounts = accounts
        self.job = job
        self.since = since
        self._connect = connect or (lambda acct: mailboxes.imap(acct, timeout=self.TIMEOUT_S))
        self._conns: dict[str, object] = {}
        self._seen: dict[str, set] = {}
        self._wait_until: dict[str, float] = {}
        self.found: dict | None = None

    def _conn(self, acct):
        key = acct["user"]
        if key not in self._conns:
            self._conns[key] = self._connect(acct)
        return self._conns[key]

    def _could_be(self, sender: str, subject: str) -> bool:
        dom = _domain(sender)
        return matches(self.job, sender, subject) or any(dom == d or dom.endswith("." + d) for d in JOB_SITES)

    def poll(self) -> dict | None:
        import imaplib
        import time as _time
        day = datetime.fromtimestamp(self.since, timezone.utc) - timedelta(days=1)
        for acct in self.accounts:
            key = acct["user"]
            if _time.time() < self._wait_until.get(key, 0):
                continue
            seen = self._seen.setdefault(key, set())
            try:
                m = self._conn(acct)
                m.select("INBOX", readonly=True)
                _, data = m.search(None, "SINCE", day.strftime("%d-%b-%Y"))
                nums = (data[0] or b"").split()[-30:]  # the newest few are enough
                for num in reversed(nums):
                    n = num.decode() if isinstance(num, bytes) else str(num)
                    if n in seen:
                        continue
                    seen.add(n)
                    _, parts = m.fetch(n, self.HEADERS)
                    head = next((p for p in parts if isinstance(p, tuple)), None)
                    if not head:
                        continue
                    when = imaplib.Internaldate2tuple(head[0])
                    at = _time.mktime(when) if when else 0.0
                    if at < self.since - self.SLACK_S:
                        continue
                    msg = email.message_from_bytes(head[1], policy=email.policy.default)
                    sender, subject = str(msg["From"] or ""), str(msg["Subject"] or "")
                    if not self._could_be(sender, subject):
                        continue
                    _, parts = m.fetch(n, "(BODY.PEEK[])")
                    raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
                    if not raw:
                        continue
                    body = _body(email.message_from_bytes(raw, policy=email.policy.default))
                    if not matches(self.job, sender, subject, body):
                        continue
                    names = tuple(_company_words(self.job.get("company") or "")) + tuple(
                        re.findall(r"[A-Za-z0-9]+", email.utils.parseaddr(sender)[0] or ""))
                    code = find_code(subject, body, exclude=names)
                    if code and (not self.found or at >= self.found["at"]):
                        self.found = {"code": code, "from": sender, "subject": subject[:120], "at": at}
            except Exception:
                self._drop(acct)
                self._wait_until[key] = _time.time() + self.RETRY_S
        return self.found

    def _drop(self, acct):
        m = self._conns.pop(acct["user"], None)
        if m is not None:
            try:
                m.logout()
            except Exception:
                pass

    def stop(self):
        for acct in list(self.accounts):
            self._drop(acct)
