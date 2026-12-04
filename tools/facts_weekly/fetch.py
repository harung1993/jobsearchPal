"""Read one source page as plain text, past the bot walls many state sites put up (2026-12-04).

kind: ok | blocked (a bot wall on both tries: unreadable by machine, never "broken") | gone (404/410, no such host, or
a deep link sent to the home page) | error (5xx, timeout: one bad week is a blip)."""
from __future__ import annotations

import io
import re
from html.parser import HTMLParser
from typing import Callable, NamedTuple
from urllib.parse import urlsplit

import httpx

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
CHALLENGE = re.compile(r"cf-chl|just a moment\.\.\.|captcha|are you a robot|request unsuccessful\. incapsula", re.I)
SKIP = {"script", "style", "nav", "header", "footer", "noscript", "svg", "template"}

Browser = Callable[[str], tuple[int, str, str]]   # url -> (status, final_url, html)


class Page(NamedTuple):
    url: str
    status: int | None
    final_url: str
    text: str
    kind: str


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip, self.parts = 0, []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def readable_text(body: bytes, content_type: str) -> str:
    if "pdf" in content_type.lower() or body[:5] == b"%PDF-":
        from pypdf import PdfReader
        return re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(body)).pages)).strip()
    p = _Text()
    p.feed(body.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", " ".join(p.parts)).strip()


def _sent_home(url: str, final: str) -> bool:
    a, b = urlsplit(url), urlsplit(final)
    return a.path.strip("/") != "" and b.path.strip("/") == ""


BLOCK_STATUS = {401, 403, 406, 429}


def _judge(url: str, status: int, final: str, text: str, raw: str) -> Page:
    if status in BLOCK_STATUS or CHALLENGE.search(raw[:5000]):   # a wall answers in many ways, even 503
        return Page(url, status, final, "", "blocked")
    if not status:   # the browser got no response at all
        return Page(url, status, final, "", "error")
    if status in (404, 410) or (status < 400 and _sent_home(url, final)):
        return Page(url, status, final, "", "gone")
    if status >= 400:
        return Page(url, status, final, "", "error")
    return Page(url, status, final, text, "ok")


def fetch(url: str, client: httpx.Client, browser: Browser | None = None) -> Page:
    try:
        r = client.get(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}, timeout=30)
    except (httpx.ConnectError, httpx.UnsupportedProtocol) as e:
        return Page(url, None, url, "", "gone" if "host" in str(e).lower() or "name" in str(e).lower() else "error")
    except httpx.HTTPError:
        return Page(url, None, url, "", "error")
    ctype = r.headers.get("content-type", "")
    raw = r.text if "pdf" not in ctype.lower() else ""
    try:
        text = readable_text(r.content, ctype) if r.status_code < 400 else ""
    except Exception:   # an encrypted or broken PDF: a person has to read it
        return Page(url, r.status_code, str(r.url), "", "blocked")
    page = _judge(url, r.status_code, str(r.url), text, raw)
    if page.kind == "blocked" and browser:
        try:
            status, final, html = browser(url)
        except Exception:
            return page
        if not status:   # the browser got nothing back: still a wall, not an outage
            return page
        return _judge(url, status, final, readable_text(html.encode(), "text/html"), html)
    return page


def playwright_browser():
    """A Browser backed by headless Chromium (Playwright). Returns (browser_fn, close_fn)."""
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    b = pw.chromium.launch(headless=True)
    ctx = b.new_context(user_agent=UA, locale="en-US")

    def get(url: str) -> tuple[int, str, str]:
        page = ctx.new_page()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)   # let a JS challenge finish
            return (resp.status if resp else 0), page.url, page.content()
        finally:
            page.close()

    def close():
        b.close()
        pw.stop()
    return get, close
