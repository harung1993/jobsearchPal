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
    guide.save(s.data_dir, {"seen": {"tour:today": "2026-12-02", "tour:worksearch": "2026-12-02"}})  # no tour over the sheets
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


def _ask_settled(page):
    """Open Ask and wait for Your week to arrive and the drawer to stop moving (a loaded machine is slow to settle)."""
    page.locator("#askd-launch").click()
    page.locator("#askd .askw-plan").wait_for()
    page.wait_for_function("!document.getElementById('askd').getAnimations({subtree:true}).length")
    return page.locator("#askd .askw-plan")


def _plan_from_ask(page):
    """Your week lives in Ask (2026-12-13): open the drawer, wait for the week, press its plan link."""
    _ask_settled(page).click()
    return _sheet_settled(page)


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
    _plan_from_ask(page)
    assert not page.evaluate("document.documentElement.classList.contains('askd-on')")  # the drawer handed over
    page.fill("#plan input[name=apps]", "10")
    with page.expect_navigation(url=lambda u: "/plan" not in u and "planned" not in u):
        page.locator("#plan .plan-form button.primary").click()
    assert "/plan" not in page.url and "planned" not in page.url
    page.wait_for_timeout(300)
    assert not page.eval_on_selector("#plan", "d=>d.open")
    page.locator("#askd .askw-sum").wait_for()                 # Ask opens on Your week, with the plan just saved
    assert "10" in page.locator("#askd .askw").inner_text()
    _shot(page, "ask-your-week.png")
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
    _plan_from_ask(page)
    page.fill("#plan input[name=learn_h]", "7")
    for d in days:
        page.locator(f"#plan input[name=days][value={d}]").check()
    with page.expect_navigation():
        page.locator("#plan .plan-form button.primary").click()
    page.locator("#askd .askw-plan").wait_for()
    page.locator("#askd .askw-plan").click()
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


def test_ask_elsewhere_takes_you_to_the_planner_on_today(live, browser):
    """Away from Today there's no sheet on the page: Plan it in Ask goes to /plan, which lands on Today with it open."""
    page = _page(live, browser)
    page.goto(live["url"] + "/dua")
    link = _ask_settled(page)
    assert "Your week" in page.locator("#askd").inner_text()
    with page.expect_navigation():
        link.click()
    _sheet_settled(page)
    assert not page.errors


def test_dot_then_seen_after_opening_coach(live, browser, monkeypatch):
    """The coach speaks first (2026-12-13): a dot and a preview line; opening Coach shows the moment and clears both."""
    from datetime import date
    from autoapply import moments
    entry = {"id": "t-hello", "kind": "moment", "trigger": "t_always", "priority": 50, "once": "day", "approved": True,
             "title": "Four quiet days happen.", "body": "Searches have slow stretches. One small thing today counts.",
             "why": "Small steps keep a search going.", "action": {"label": "Find one role", "href": "/roles"},
             "source": {"name": "A study", "url": "https://example.org/s", "checked": date.today()}}
    monkeypatch.setattr(moments, "load", lambda path=None: [entry])
    monkeypatch.setitem(moments.TRIGGERS, "t_always", lambda sig: sig["today"].isoformat())
    page = _page(live, browser)
    page.goto(live["url"] + "/dua")
    page.wait_for_selector("#askd-launch.has-moment")
    assert page.locator(".askd-peek").inner_text() == "Four quiet days happen."
    _shot(page, "coach-dot.png")
    page.locator("#askd-launch").click()
    page.locator("#askd .askm").wait_for()
    page.wait_for_function("!document.getElementById('askd').getAnimations({subtree:true}).length")
    _shot(page, "coach-moment.png")
    page.wait_for_function("!document.getElementById('askd-launch').classList.contains('has-moment')")
    page.reload()
    page.wait_for_timeout(600)
    assert not page.evaluate("document.getElementById('askd-launch').classList.contains('has-moment')")
    assert not page.errors


def test_chat_turn_labelled(live, browser, monkeypatch):
    """Chat with your coach (2026-12-13): on when turned on; each reply says which model wrote it; crisis gets 988."""
    from autoapply import coachchat
    from autoapply.prefs import Prefs
    p = Prefs(live["s"].data_dir, live["s"].raw)
    p.data.update(coach_chat=True, enabled=["claude"], order=["claude"])
    p.save()
    monkeypatch.setattr(coachchat, "_ask", lambda name, prefs, prompt: ("That's a lot. One small step: message Sam today.", 0.0))
    page = _page(live, browser)
    page.goto(live["url"] + "/dua")
    page.locator("#askd-launch").click()
    page.get_by_role("tab", name="Chat").click()
    page.locator("#askd .askc-head").wait_for()            # chat is on: Talk it over, with Clear chat
    page.fill("#askd textarea", "I feel stuck this week")
    page.keyboard.press("Enter")
    page.locator("#askd .askc-coach").wait_for()
    text = page.locator("#askd .askc-coach").inner_text()
    assert "message Sam today" in text and "Written by Claude subscription" in text
    _shot(page, "coach-chat.png")
    page.fill("#askd textarea", "I want to end my life")
    page.keyboard.press("Enter")
    page.locator("#askd .askc-crisis").wait_for()
    assert "988" in page.locator("#askd .askc-crisis").inner_text()
    assert not page.errors


def test_practice_session_end_to_end(live, browser):
    """Interview practice (2026-12-13): three questions, type one and keep it, say one out loud, finish; minutes go
    to the plan and the story is listed."""
    from datetime import date
    db = live["db"]
    db.upsert_job({"id": "gh:h:1", "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": "SQL and Python every day."})
    db.update("gh:h:1", status="submitted", submitted_at=f"{date.today().isoformat()} 10:00")
    page = _page(live, browser)
    page.goto(live["url"] + "/practice")
    steps = page.locator(".pr-step")
    assert steps.count() == 3
    first = steps.nth(0)
    first.get_by_role("button", name="Type it").click()
    first.locator("[data-answer]").fill("I led the data team through a migration and cut costs by a third.")
    first.get_by_role("button", name="Keep as one of my stories").click()
    first.locator("[data-kept]").wait_for()
    _shot(page, "practice-step.png")
    first.get_by_role("button", name="Next question").click()
    second = steps.nth(1)
    second.get_by_role("button", name="Say it out loud").click()
    second.get_by_role("button", name="Start").click()
    page.wait_for_timeout(1100)
    assert second.locator("[data-clock]").inner_text() in ("1:59", "1:58")
    second.get_by_role("button", name="Next question").click()
    third = steps.nth(2)
    third.get_by_role("button", name="Type it").click()
    third.get_by_role("button", name="Finish").click()
    page.locator(".pr-done [data-minutes]").wait_for()
    page.wait_for_function("document.querySelector('.pr-done [data-minutes]').textContent.includes('minute')")
    _shot(page, "practice-done.png")
    page.goto(live["url"] + "/practice/stories")
    assert "cut costs by a third" in page.content()
    assert not page.errors


def test_coach_tabs_today_practice_chat(live, browser):
    """Layout A (Harun 2026-12-13): Coach opens on Today; Start practice runs a session in the Practice tab without
    leaving the page; Chat holds the questions and Let's practise."""
    from datetime import date
    db = live["db"]
    db.upsert_job({"id": "gh:h:1", "ats": "greenhouse", "company": "Hooli", "title": "Data Engineer", "location": "",
                   "url": "u", "apply_url": "u", "description": "SQL and Python every day."})
    db.update("gh:h:1", status="submitted", submitted_at=f"{date.today().isoformat()} 10:00")
    for w, h in ((1280, 900), (390, 844)):
        page = _page(live, browser, width=w, height=h)
        page.goto(live["url"] + "/dua")
        page.locator("#askd-launch").click()
        page.locator("#askd .askp").wait_for()
        assert page.get_by_role("tab", name="Today").get_attribute("aria-selected") == "true"
        _shot(page, f"coach-tab-today-{w}.png")
        page.locator("#askd .askp a").click()
        page.locator("#askd [data-practice] .pr-step").first.wait_for()
        assert page.url.endswith("/dua") and page.get_by_role("tab", name="Practice").get_attribute("aria-selected") == "true"
        step = page.locator("#askd .pr-step").first
        step.get_by_role("button", name="Type it").click()
        step.locator("[data-answer]").fill("I rebuilt the reporting queries; the report went from 40 minutes to 3.")
        _shot(page, f"coach-tab-practice-{w}.png")
        step.get_by_role("button", name="Next question").click()
        assert page.locator("#askd .pr-step").nth(1).is_visible()
        page.get_by_role("tab", name="Chat").click()
        page.locator("#askd .askd-chip >> text=Let's practise").wait_for()
        _shot(page, f"coach-tab-chat-{w}.png")
        page.locator("#askd .askd-chip >> text=Let's practise").click()
        page.locator("#askd [data-practice]").wait_for()
        assert not page.errors


def test_practice_interview_in_the_chat(live, browser, monkeypatch):
    """With chat on (2026-12-13), the Chat tab runs a practice interview turn by turn: a question, the person's typed
    answer, notes from their own AI labelled with the model; after three, the minutes go to the plan."""
    from autoapply import coachchat
    from autoapply.prefs import Prefs
    p = Prefs(live["s"].data_dir, live["s"].raw)
    p.data.update(coach_chat=True, enabled=["claude"], order=["claude"])
    p.save()
    monkeypatch.setattr(coachchat, "_ask", lambda name, prefs, prompt: ("Good scene. Add the result, with a number.", 0.0))
    page = _page(live, browser)
    page.goto(live["url"] + "/dua")
    page.locator("#askd-launch").click()
    page.get_by_role("tab", name="Chat").click()
    page.locator("#askd .askd-chip >> text=Practise here, with notes").click()
    for n in (1, 2, 3):
        page.locator(f"#askd .askc-coach >> text=Question {n} of 3").wait_for()
        page.fill("#askd textarea", f"Answer {n}: I did the thing and it went well.")
        page.keyboard.press("Enter")
        page.wait_for_function(f"document.querySelectorAll('#askd .askc-coach .askc-by').length >= {n * 2 - (0 if n else 0)}")
    page.locator("#askd .askc-coach >> text=Three done").wait_for()
    assert page.locator("#askd .askc-coach >> text=Written by Claude subscription").count() == 3
    _shot(page, "coach-chat-practice.png")
    assert not page.errors
