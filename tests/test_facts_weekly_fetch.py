"""Weekly facts check, part 2: reading a page (past bot walls) and keeping its text between runs (2026-12-04)."""
from pathlib import Path

import httpx

from tools.facts_weekly.fetch import Page, fetch, readable_text
from tools.facts_weekly.store import Store

FIX = Path(__file__).parent / "fixtures" / "facts_weekly"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_readable_text_drops_page_chrome():
    t = readable_text((FIX / "agency.html").read_bytes(), "text/html; charset=utf-8")
    assert "two verifiable work search contacts" in t and "2 years" in t
    for junk in ("Agency banner", "Claims", "Copyright", "tracking", "color:red", "Turn on scripts"):
        assert junk not in t


def test_readable_text_reads_a_pdf():
    assert "within 7 days" in readable_text((FIX / "sample.pdf").read_bytes(), "application/pdf")


def test_a_bot_wall_is_blocked_not_gone():
    c = _client(lambda r: httpx.Response(403, text="Access denied"))
    assert fetch("https://agency.example.gov/page", c).kind == "blocked"
    c = _client(lambda r: httpx.Response(200, text="<title>Just a moment...</title> cf-chl"))
    assert fetch("https://agency.example.gov/page", c).kind == "blocked"


def test_a_bot_wall_is_retried_in_the_browser():
    c = _client(lambda r: httpx.Response(429))
    page = fetch("https://agency.example.gov/page", c, browser=lambda url: (200, url, "<p>Real text, 7 days</p>"))
    assert page.kind == "ok" and "7 days" in page.text


def test_gone_and_error():
    assert fetch("https://a.example.gov/x", _client(lambda r: httpx.Response(404))).kind == "gone"
    assert fetch("https://a.example.gov/x", _client(lambda r: httpx.Response(410))).kind == "gone"
    assert fetch("https://a.example.gov/x", _client(lambda r: httpx.Response(503))).kind == "error"

    def home(r):
        if r.url.path == "/deep/page":
            return httpx.Response(301, headers={"location": "https://a.example.gov/"})
        return httpx.Response(200, text="<p>Welcome</p>")
    p = fetch("https://a.example.gov/deep/page", _client(home))
    assert p.kind == "gone" and p.final_url == "https://a.example.gov/"

    def boom(r):
        raise httpx.ConnectError("no such host")
    assert fetch("https://nope.example.gov/x", _client(boom)).kind == "gone"

    def slow(r):
        raise httpx.ReadTimeout("slow")
    assert fetch("https://slow.example.gov/x", _client(slow)).kind == "error"


def test_store_round_trip(tmp_path):
    s = Store(tmp_path)
    s.put("https://a.example.gov/x", Page("https://a.example.gov/x", 200, "https://a.example.gov/x", "hello 7 days", "ok"))
    s.mark_bad("https://b.example.gov/y", "2026-W50")
    s.mark_bad("https://b.example.gov/y", "2026-W51")
    s.save()
    s2 = Store(tmp_path)
    assert s2.text("https://a.example.gov/x") == "hello 7 days"
    assert s2.get("https://a.example.gov/x")["bad_runs"] == 0
    assert s2.get("https://b.example.gov/y")["bad_runs"] == 2
    assert s2.get("https://c.example.gov/z") is None


def test_a_pdf_that_cannot_be_read_is_unreadable_not_a_crash():
    c = _client(lambda r: httpx.Response(200, content=b"%PDF-1.7 garbage that is not a pdf",
                                         headers={"content-type": "application/pdf"}))
    assert fetch("https://a.example.gov/form.pdf", c).kind == "blocked"


def test_a_challenge_page_is_blocked_at_any_status():
    for status in (503, 401, 406, 400):
        c = _client(lambda r, s=status: httpx.Response(s, text="<title>Just a moment...</title> cf-chl"))
        assert fetch("https://agency.example.gov/page", c).kind == "blocked", status
    for status in (401, 406):
        assert fetch("https://agency.example.gov/page", _client(lambda r, s=status: httpx.Response(s))).kind == "blocked"


def test_a_browser_with_no_response_is_not_ok():
    c = _client(lambda r: httpx.Response(403))
    assert fetch("https://agency.example.gov/page", c, browser=lambda url: (0, url, "")).kind == "blocked"


def test_bad_weeks_not_bad_runs(tmp_path):
    s = Store(tmp_path)
    assert s.mark_bad("https://a.example.gov/x", "2026-W50") == 1
    assert s.mark_bad("https://a.example.gov/x", "2026-W50") == 1     # a second run the same week counts once
    assert s.mark_bad("https://a.example.gov/x", "2026-W51") == 2
    s.mark_answered("https://a.example.gov/x")                         # a bot wall means the site is up
    assert s.mark_bad("https://a.example.gov/x", "2026-W52") == 1
