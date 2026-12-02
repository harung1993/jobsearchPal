"""The guide in a real browser (2026-12-02): first-visit tours, the "?" that replays them, phone and reduced motion."""
import json
import socket
import threading
import time

import pytest

from autoapply import auth, guide
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.web import make_app

pw = pytest.importorskip("playwright.sync_api")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live(tmp_path):
    import uvicorn
    (tmp_path / "data").mkdir()
    db = DB(tmp_path / "data" / "autoapply.db")
    s = Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})
    auth.save(s.data_dir, "me@example.org", "correct horse battery")
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(make_app(s, db), host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield {"url": f"http://127.0.0.1:{port}", "s": s, "db": db}
    server.should_exit = True
    t.join(5)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _page(live, browser, width=1280, height=900, reduced=False):
    ctx = browser.new_context(viewport={"width": width, "height": height},
                              reduced_motion="reduce" if reduced else "no-preference")
    ctx.add_cookies([{"name": auth.COOKIE, "value": auth.make_cookie(auth.load(live["s"].data_dir)),
                      "url": live["url"]}])
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    return page


def _saved(live):
    p = live["s"].data_dir / guide.FILE
    return json.loads(p.read_text()) if p.exists() else {}


def test_today_tour_plays_once_and_help_replays_it(live, browser):
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    card = page.wait_for_selector(".pg-card[role=dialog]", timeout=5000)
    assert "Step 1 of" in card.inner_text()
    assert "Your list to get started" in card.inner_text()  # a new install: the list first
    page.click(".pg-skip")
    page.wait_for_function("!document.querySelector('.pg-card')")
    for _ in range(40):
        if "tour:today" in _saved(live).get("seen", {}):
            break
        time.sleep(0.05)
    assert "tour:today" in _saved(live)["seen"]
    page.reload()
    page.wait_for_timeout(1500)
    assert page.locator(".pg-card").count() == 0
    if page.locator("#plan-pop[open]").count():  # the planning question comes on the visit after the tour
        page.click("#plan-pop button:has-text('Not now')")
    help_btn = page.locator(".guide-help")
    assert help_btn.get_attribute("aria-label") == "Help for this page"
    help_btn.click()
    assert "Step 1 of" in page.wait_for_selector(".pg-card").inner_text()
    assert not page.errors


def test_last_stop_points_at_the_help_button(live, browser):
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    page.wait_for_selector(".pg-card")
    for _ in range(6):
        if page.locator(".pg-next").inner_text() == "Done":
            break
        page.click(".pg-next")
    assert "Help is always here" in page.locator(".pg-card").inner_text()
    page.click(".pg-next")
    page.wait_for_function("!document.querySelector('.pg-card')")


def test_seen_tour_does_not_play(live, browser):
    guide.save(live["s"].data_dir, {"seen": {"tour:today": "2026-12-01"}})
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    page.wait_for_timeout(1500)
    assert page.locator(".pg-card").count() == 0


def test_phone_shows_the_card_at_the_bottom(live, browser):
    page = _page(live, browser, width=390, height=844, reduced=True)
    page.goto(live["url"] + "/")
    page.wait_for_selector(".pg-card")
    assert page.locator(".pg-card").get_attribute("data-place") == "sheet"
    assert page.locator(".pg-card").get_attribute("data-reduced") == "true"
    assert not page.errors


@pytest.mark.parametrize("url, words", [("/dua", "This week at a glance"), ("/dua?tab=people", "People you already know")])
def test_work_search_pages_have_their_own_tour(live, browser, url, words):
    guide.save(live["s"].data_dir, {"seen": {"tour:today": "2026-12-01"}})
    page = _page(live, browser)
    page.goto(live["url"] + url)
    assert words in page.wait_for_selector(".pg-card", timeout=5000).inner_text()


def test_job_page_tour(live, browser):
    guide.first_read(live["s"].data_dir, ready=False)  # a new person opened the app before any job was found
    live["db"].upsert_job({"id": "greenhouse:acme:1", "ats": "greenhouse", "company": "Acme", "title": "Analyst",
                           "location": "Remote", "url": "https://boards.greenhouse.io/acme/1",
                           "apply_url": "https://boards.greenhouse.io/acme/1", "description": "Data work."})
    page = _page(live, browser)
    page.goto(live["url"] + "/job/greenhouse:acme:1")
    assert "Step 1 of" in page.wait_for_selector(".pg-card", timeout=5000).inner_text()
    assert not page.errors


def test_getting_started_list_on_today(live, browser):
    guide.save(live["s"].data_dir, {"seen": {"tour:today": "2026-12-01"}})
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    box = page.wait_for_selector("#getting-started .pg-checklist", timeout=5000)
    text = box.inner_text()
    for words in ("Getting started", "Add your resume", "Connect your AI", "Send your first application"):
        assert words in text
    assert page.locator("#getting-started a[href='/welcome?step=1']").count() == 1
    assert not page.locator(".setup-notice").is_visible()  # the list replaces the one-line notice
    if page.locator("#plan-pop[open]").count():
        page.click("#plan-pop button:has-text('Not now')")
    page.click("#getting-started .pg-hide")
    for _ in range(40):
        if _saved(live).get("checklist_hidden"):
            break
        time.sleep(0.05)
    page.reload()
    page.wait_for_timeout(1000)
    assert page.locator("#getting-started .pg-checklist").count() == 0
    assert page.locator(".setup-notice").is_visible()  # hidden list: the notice is back


@pytest.mark.parametrize("step, how, title, n", [("4", "chatgpt", "Connect ChatGPT", 5), ("4", "claude", "Connect Claude", 5),
                                                 ("5", "gmail", "Make an email app password", 4)])
def test_show_me_how_sheets(live, browser, step, how, title, n):
    page = _page(live, browser)
    page.goto(live["url"] + f"/welcome?step={step}")
    page.click(f"[data-guide-how={how}]")
    sheet = page.wait_for_selector(".pg-sheet[role=dialog]", timeout=5000)
    assert title in sheet.inner_text()
    assert page.locator(".pg-sheet ol li").count() == n
    for img in page.locator(".pg-sheet img").all():
        assert img.get_attribute("alt")
        assert f"v={guide.ART_VERSION}" in img.get_attribute("src")
        assert page.evaluate("(i) => i.complete && i.naturalWidth > 0", img.element_handle())
    page.click(".pg-sheet .pg-later")
    page.wait_for_function("!document.querySelector('.pg-sheet')")
    assert page.locator(".pg-card").count() == 0  # no tour on the welcome steps
    assert not page.errors


def test_email_sheet_links_to_google(live, browser):
    page = _page(live, browser)
    page.goto(live["url"] + "/welcome?step=5")
    page.click("[data-guide-how=gmail]")
    page.wait_for_selector(".pg-sheet")
    hrefs = [a.get_attribute("href") for a in page.locator(".pg-sheet a").all()]
    assert "https://myaccount.google.com/signinoptions/twosv" in hrefs
    assert "https://myaccount.google.com/apppasswords" in hrefs


def test_first_morning_card_closes_for_good(live, browser):
    db = live["db"]
    db.upsert_job({"id": "greenhouse:acme:1", "ats": "greenhouse", "company": "Acme", "title": "Analyst", "location": "Remote",
                   "url": "https://boards.greenhouse.io/acme/1", "apply_url": "https://boards.greenhouse.io/acme/1", "description": "x"})
    db.conn.execute("update jobs set status='filled' where id='greenhouse:acme:1'")
    db.conn.commit()
    guide.save(live["s"].data_dir, {"seen": {"tour:today": "2026-12-01"}})
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    if page.locator("#plan-pop[open]").count():
        page.click("#plan-pop button:has-text('Not now')")
    card = page.locator("[data-guide-intro='card:first-morning']")
    assert card.is_visible()
    card.locator(".pg-intro-close").click()
    assert not card.is_visible()
    for _ in range(40):
        if "card:first-morning" in _saved(live).get("seen", {}):
            break
        time.sleep(0.05)
    assert "card:first-morning" in _saved(live)["seen"]


def test_phone_tour_reaches_the_tab_bar_without_covering_it(live, browser):
    page = _page(live, browser, width=390, height=844, reduced=True)
    page.goto(live["url"] + "/")
    page.wait_for_selector(".pg-card")
    for _ in range(6):
        if "work-search log" in page.locator(".pg-card").inner_text():
            break
        page.click(".pg-next")
    assert "work-search log" in page.locator(".pg-card").inner_text()
    page.wait_for_timeout(300)
    y = page.evaluate("scrollY")
    page.wait_for_timeout(300)
    assert page.evaluate("scrollY") == y
    tab = page.locator(".tabbar [data-guide=worksearch]").bounding_box()
    card = page.locator(".pg-card").bounding_box()
    assert card["y"] + card["height"] <= tab["y"]


def test_demo_still_asks_about_the_week(live, browser, monkeypatch):
    from autoapply import demo
    monkeypatch.setattr(demo, "ON", True)
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    assert page.locator("#plan-pop").count() == 1  # the public demo shows the planning question as before


def test_new_person_tour_starts_with_the_getting_started_list(live, browser):
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    card = page.wait_for_selector(".pg-card", timeout=5000)
    assert "Getting started" in card.inner_text() or "get started" in card.inner_text()
    assert "of 4" in card.inner_text() or "of 3" in card.inner_text() or "of 5" in card.inner_text()


def test_phone_today_tour_keeps_the_work_search_stop(live, browser):
    live["db"].upsert_job({"id": "greenhouse:acme:9", "ats": "greenhouse", "company": "Acme", "title": "Analyst", "location": "Remote",
                           "url": "https://boards.greenhouse.io/acme/9", "apply_url": "https://boards.greenhouse.io/acme/9", "description": "x"})
    live["db"].conn.execute("update jobs set status='filled'")
    live["db"].conn.commit()
    guide.save(live["s"].data_dir, {"seen": {}})  # a new person whose first roles are ready
    page = _page(live, browser, width=390, height=844, reduced=True)
    page.goto(live["url"] + "/")
    page.wait_for_selector(".pg-card")
    seen = []
    for _ in range(6):
        seen.append(page.locator(".pg-title").inner_text())
        if page.locator(".pg-next").inner_text() == "Done":
            break
        page.click(".pg-next")
    assert "Your work-search log" in seen and seen[-1] == "Help is always here", seen
