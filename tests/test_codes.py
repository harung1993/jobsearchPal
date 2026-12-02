"""The code a job site emails while you finish an application (2026-12-02): found, matched to the right company,
never an old one, never written anywhere."""
import email.message
from datetime import datetime, timedelta, timezone

import pytest

from autoapply import codes

JOB = {"company": "Harbor AI", "ats": "greenhouse", "apply_url": "https://boards.greenhouse.io/harborai/jobs/1"}


@pytest.mark.parametrize("subject, text, want", [
    ("Security code for your application to Harbor AI",
     "Copy and paste this code into the security code field on your application: Ab3dE9Fg\nThanks, Harbor AI", "Ab3dE9Fg"),
    ("Your verification code", "Your verification code is 482913. It expires in 10 minutes.", "482913"),
    ("Verify your email", "Enter this one-time passcode to continue: 739201", "739201"),
    ("Your code", "Use code 5T7Q2K to sign in to the candidate portal.", "5T7Q2K"),
    ("Confirm your account", "Your security code:\n\n  914 207\n", "914207"),
    ("Sign in", "<html><body><p>Your verification code is</p><p><b>660412</b></p></body></html>", "660412"),
])
def test_finds_the_code(subject, text, want):
    assert codes.find_code(subject, text) == want


@pytest.mark.parametrize("subject, text", [
    ("Thanks for applying", "Thanks for applying to Harbor AI. Questions? Call 617-555-0199. Req 2026-1043."),
    ("Your application", "We received your application on December 2, 2026 for job 1043288 in Boston, MA 02139."),
    ("Interview", "Can you meet at 10:30 on 12/04? Zoom ID 845 2210 3391."),
    ("Security tips", "We will never ask for your password or code by email."),
])
def test_nothing_that_is_not_a_code(subject, text):
    assert codes.find_code(subject, text) is None


@pytest.mark.parametrize("sender, subject, ok", [
    ("no-reply@us.greenhouse-mail.io", "Security code for your application to Harbor AI", True),
    ("Harbor AI <careers@harborai.com>", "Your verification code", True),
    ("notifications@myworkday.com", "Verify your email for Harbor AI", True),
    ("no-reply@lever.co", "Your code for Pinecrest", False),          # a job site, but another company
    ("alerts@bank.example", "Your verification code", False),
])
def test_only_this_company_or_its_job_site(sender, subject, ok):
    assert codes.matches(JOB, sender, subject) is ok


def _msg(sender, subject, body, when):
    m = email.message.EmailMessage()
    m["From"], m["Subject"] = sender, subject
    m["Date"] = when.strftime("%a, %d %b %Y %H:%M:%S %z")
    m.set_content(body)
    return m.as_bytes()


class FakeImap:
    def __init__(self, messages):
        self.messages = messages
        self.logged_out = False
        self.flags_changed = False

    def select(self, box, readonly=False):
        assert readonly, "the inbox is only read"
        return "OK", [b"1"]

    def search(self, charset, *criteria):
        return "OK", [" ".join(str(i + 1) for i in range(len(self.messages))).encode()]

    def fetch(self, num, what):
        assert "PEEK" in what, "reading must not mark mail as read"
        raw = self.messages[int(num) - 1]
        return "OK", [(b"1 (BODY[]", raw)]

    def logout(self):
        self.logged_out = True


def test_watcher_shows_only_a_new_code_for_this_job():
    start = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    imap = FakeImap([
        _msg("no-reply@us.greenhouse-mail.io", "Security code for your application to Harbor AI", "Your code: Zz9yX8wV", start - timedelta(minutes=5)),
        _msg("no-reply@lever.co", "Your code for Pinecrest", "Your verification code is 111222", start + timedelta(seconds=20)),
        _msg("no-reply@us.greenhouse-mail.io", "Security code for your application to Harbor AI", "Your security code: Ab3dE9Fg", start + timedelta(seconds=40)),
    ])
    w = codes.Watcher([{"provider": "gmail", "user": "me@example.org", "password": "x"}], JOB, since=start.timestamp(),
                      connect=lambda acct: imap)
    found = w.poll()
    assert found["code"] == "Ab3dE9Fg" and "greenhouse" in found["from"]
    w.stop()
    assert imap.logged_out


def test_watcher_survives_a_broken_inbox():
    def broken(acct):
        raise OSError("no network")
    w = codes.Watcher([{"provider": "gmail", "user": "me@example.org", "password": "x"}], JOB, since=0, connect=broken)
    assert w.poll() is None
    w.stop()
