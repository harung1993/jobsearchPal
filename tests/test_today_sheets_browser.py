"""Today's side sheets in a real browser (2026-12-13): the week planner slides in from the right, from Plan it, the
weekly question and a /plan link; Escape and the backdrop put it away; a saved plan doesn't pop it back up."""
import os
import socket
import threading
import time

import pytest

from autoapply import auth, guide
from autoapply.config import Settings
from autoapply.db import DB
from autoapply.web import make_app

pw = pytest.importorskip("playwright.sync_api")
SHOTS = os.environ.get("JSP_SHOTS")  # a folder: save what the sheets look like, for a person to check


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
    guide.save(s.data_dir, {"seen": {"tour:today": "2026-12-02"}})  # the tour first, then the weekly question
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


def _page(live, browser, width=1280, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_cookies([{"name": auth.COOKIE, "value": auth.make_cookie(auth.load(live["s"].data_dir)),
                      "url": live["url"]}])
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    return page


def _shot(page, name):
    if SHOTS:
        page.wait_for_timeout(500)
        page.screenshot(path=os.path.join(SHOTS, name))


def _sheet_settled(page, sel="#plan"):
    page.wait_for_function(f"(()=>{{const d=document.querySelector('{sel}');return d&&d.open&&!d.getAnimations().length}})()")
    return page.eval_on_selector(sel, "d=>{const r=d.getBoundingClientRect();return {l:r.left,r:r.right,w:innerWidth}}")


def test_weekly_question_leads_into_the_sheet(live, browser):
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    pop = page.locator("#plan-pop")
    assert pop.is_visible()
    pop.get_by_role("button", name="Plan my week").click()
    box = _sheet_settled(page)
    assert not page.eval_on_selector("#plan-pop", "d=>d.open")  # swapped, not stacked
    assert box["r"] > box["w"] - 40 and box["l"] > box["w"] / 3   # on the right
    assert page.locator("#plan .plan-form").is_visible()
    _shot(page, "plan-sheet-desktop.png")
    page.keyboard.press("Escape")
    page.wait_for_function("!document.getElementById('plan').open")
    assert not page.errors


def test_plan_it_and_a_plan_link_open_it_and_save_puts_it_away(live, browser):
    page = _page(live, browser)
    page.goto(live["url"] + "/plan")                       # the morning email's link: Today, with the sheet open
    _sheet_settled(page)
    page.mouse.click(40, 450)                              # the backdrop puts it away
    page.wait_for_function("!document.getElementById('plan').open")
    page.get_by_role("button", name="Plan it").click()
    _sheet_settled(page)
    page.fill("#plan input[name=apps]", "10")
    with page.expect_navigation(url=lambda u: "/plan" not in u and "planned" not in u):
        page.locator("#plan .plan-form button.primary").click()
    assert "/plan" not in page.url and "planned" not in page.url
    page.wait_for_timeout(300)
    assert not page.eval_on_selector("#plan", "d=>d.open")
    assert "10" in page.locator(".yc-plan-open").inner_text()   # the week card's line shows the plan just saved
    assert not page.errors


def test_phone_sheet_fills_the_screen(live, browser):
    page = _page(live, browser, width=390, height=844)
    page.goto(live["url"] + "/plan")
    box = _sheet_settled(page)
    assert box["l"] == 0 and box["r"] == box["w"]
    _shot(page, "plan-sheet-phone.png")


def test_done_inside_the_sheet_keeps_it_open(live, browser):
    """Done and Adjust a day save and reload Today; the sheet comes back open, without sliding in again."""
    from datetime import date
    from autoapply import goals
    days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    page = _page(live, browser)
    page.goto(live["url"] + "/")
    if page.evaluate("(()=>{const d=document.getElementById('plan-pop');return !!(d&&d.open)})()"):
        page.keyboard.press("Escape")
    page.get_by_role("button", name="Plan it").click()
    _sheet_settled(page)
    page.fill("#plan input[name=learn_h]", "7")
    for d in days:
        page.locator(f"#plan input[name=days][value={d}]").check()
    with page.expect_navigation():
        page.locator("#plan .plan-form button.primary").click()
    page.locator(".yc-plan-open").click()
    _sheet_settled(page)
    with page.expect_navigation():
        page.locator("#plan #today button", has_text="Done").first.click()
    page.wait_for_function("document.getElementById('plan').open")
    assert "Done for today" in page.locator("#plan #today").inner_text()
    _shot(page, "tiles-and-done.png")
    assert not page.errors


def test_work_search_tile_opens_this_weeks_sheet(live, browser):
    """The work-search tile (Harun 2026-12-13): what this week needs, in a sheet from the right."""
    from datetime import date
    live["s"].raw["work_search"] = {"label": "DUA", "weekly_minimum": 3, "state": "MA", "certify_day": "Sunday"}
    db = live["db"]
    db.upsert_job({"id": "gh:hooli:1", "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": ""})
    db.update("gh:hooli:1", status="submitted", submitted_at=f"{date.today().isoformat()} 10:00")
    for w, h in ((1280, 900), (390, 844)):
        page = _page(live, browser, width=w, height=h)
        page.goto(live["url"] + "/")
        if page.evaluate("(()=>{const d=document.getElementById('plan-pop');return !!(d&&d.open)})()"):
            page.keyboard.press("Escape")
        page.get_by_role("button", name="DUA: 1 of 3 this week. See what this week needs").click()
        box = _sheet_settled(page, "#dua-week")
        assert box["r"] > box["w"] - 40
        text = page.locator("#dua-week").inner_text()
        assert "Hooli" in text and "Massachusetts" in text and "What counts" in text
        _shot(page, f"dua-week-{w}.png")
        page.locator("#dua-week [data-close]").click()
        page.wait_for_function("!document.getElementById('dua-week').open")
        assert not page.errors
