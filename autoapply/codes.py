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
_TOKEN = re.compile(r"(?<![\w-])([A-Za-z0-9]{4,10}|\d{3}[ -]\d{3})(?![\w-])")
_WINDOW = 80  # characters after the keyword where the code sits


def _text(body: str) -> str:
    if "<" in body and ">" in body:
        body = re.sub(r"(?is)<(script|style).*?</\1>", " ", body)
        body = re.sub(r"(?s)<[^>]+>", " ", body)
        body = html.unescape(body)
    return re.sub(r"[ \t\r\f\v]+", " ", body)


def _looks_like_code(tok: str) -> bool:
    t = tok.replace(" ", "").replace("-", "")
    if t.isdigit():
        if not 4 <= len(t) <= 8:
            return False
        return not (len(t) == 4 and t.startswith(("19", "20")))  # a year
    if not t.isalnum() or not 6 <= len(t) <= 10:
        return False
    has_digit = any(c.isdigit() for c in t)
    mixed = any(c.islower() for c in t) and any(c.isupper() for c in t[1:])  # "Ab3dE9Fg", not "Copy"
    return has_digit and (mixed or t.isupper() or t.islower()) or (mixed and not has_digit and len(t) >= 8)


def find_code(subject: str, body: str) -> str | None:
    """The code in a job site's email, or None. Only a token right after words like "code" or "passcode" counts, so a
    phone number, a date, a zip or a job number in the same email never does."""
    text = _text(f"{subject}\n{body}")
    for m in _KEYWORD.finditer(text):
        after = text[m.end(): m.end() + _WINDOW]
        # Words between the keyword and the code ("code field on your application: X") are skipped: only a
        # code-like token counts.
        for t in _TOKEN.finditer(after):
            tok = t.group(1)
            if _looks_like_code(tok):
                return tok.replace(" ", "").replace("-", "")
    return None


def _domain(addr: str) -> str:
    return (email.utils.parseaddr(addr)[1].rsplit("@", 1)[-1] or "").lower()


def _company_words(company: str) -> list[str]:
    from .people import company_key
    return [w for w in company_key(company).split() if len(w) > 2]


def matches(job: dict, sender: str, subject: str) -> bool:
    """Whether an email is from this job's company or from its job site writing about this company."""
    words = _company_words(job.get("company") or "")
    if not words:
        return False
    dom = _domain(sender)
    name = (email.utils.parseaddr(sender)[0] or "").lower()
    squashed = "".join(words)
    if squashed and squashed in dom.replace("-", "").replace(".", ""):
        return True  # the company's own domain (harborai.com)
    about = f"{name} {subject}".lower()
    if all(w in about for w in words):
        return True  # "Harbor AI <careers@...>" or "...your application to Harbor AI"
    return False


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
    """Reads the connected inboxes for this job's code. poll() returns the newest {code, from, subject, at} or None."""

    SLACK_S = 30  # a code sent a moment before the session started (clock skew) still counts

    def __init__(self, accounts: list[dict], job: dict, since: float, connect=None):
        from . import mailboxes
        self.accounts = accounts
        self.job = job
        self.since = since
        self._connect = connect or mailboxes.imap
        self._conns: dict[str, object] = {}
        self.found: dict | None = None

    def _conn(self, acct):
        key = acct["user"]
        if key not in self._conns:
            self._conns[key] = self._connect(acct)
        return self._conns[key]

    def poll(self) -> dict | None:
        day = datetime.fromtimestamp(self.since, timezone.utc) - timedelta(days=1)
        for acct in self.accounts:
            try:
                m = self._conn(acct)
                m.select("INBOX", readonly=True)
                _, data = m.search(None, "SINCE", day.strftime("%d-%b-%Y"))
                nums = (data[0] or b"").split()[-30:]  # the newest few are enough
                for num in reversed(nums):
                    _, parts = m.fetch(num.decode() if isinstance(num, bytes) else num, "(BODY.PEEK[])")
                    raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
                    if not raw:
                        continue
                    msg = email.message_from_bytes(raw, policy=email.policy.default)
                    at = _when(msg)
                    if at < self.since - self.SLACK_S:
                        continue
                    sender, subject = str(msg["From"] or ""), str(msg["Subject"] or "")
                    if not matches(self.job, sender, subject):
                        continue
                    code = find_code(subject, _body(msg))
                    if code and (not self.found or at >= self.found["at"]):
                        self.found = {"code": code, "from": sender, "subject": subject[:120], "at": at}
            except Exception:
                self._drop(acct)  # a broken connection is tried again on the next poll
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
