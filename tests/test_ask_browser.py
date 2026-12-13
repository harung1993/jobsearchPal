"""The Ask drawer in a real browser (2026-12-10): opened from anywhere, answers, a pasted link, phone and keys."""
import pytest

from autoapply import guide, paste
from test_ask_links import FETCH, GH
from test_guide_browser import _page, browser, live  # noqa: F401 (fixtures)

pw = pytest.importorskip("playwright.sync_api")
TOURS = {f"tour:{t}": "2026-12-01" for t in ("today", "job", "people", "resume", "worksearch")}


def _open(live, browser, path="/", **kw):
    guide.save(live["s"].data_dir, {"seen": TOURS})
    page = _page(live, browser, **kw)
    page.goto(live["url"] + path)
    page.wait_for_selector("#askd-launch")
    page.evaluate("document.querySelectorAll('dialog[open]').forEach(d => d.close())")  # Today's plan-your-day pop-up
    return page


def test_launcher_on_shell_pages_not_on_sign_in(live, browser):
    page = _open(live, browser)
    assert page.locator("#askd-launch").is_visible()
    page.goto(live["url"] + "/roles")
    assert page.locator("#askd-launch").is_visible()
    page.context.clear_cookies()
    page.goto(live["url"] + "/login")
    assert page.locator("#askd-launch").count() == 0


def test_click_opens_with_motion_and_escape_returns_focus(live, browser):  # RF5
    page = _open(live, browser)
    page.click("#askd-launch")
    page.wait_for_selector("#askd.open")
    assert "instant" not in page.get_attribute("#askd", "class")
    assert page.evaluate("document.activeElement.id") == "askd-q"
    page.keyboard.press("Escape")
    page.wait_for_function("!document.querySelector('#askd').classList.contains('open')")
    assert page.evaluate("document.activeElement.id") == "askd-launch"
    assert page.errors == []


def test_close_button_returns_focus(live, browser):  # RF5
    page = _open(live, browser)
    page.click("#askd-launch")
    page.click("#askd .askd-x")
    page.wait_for_function("!document.querySelector('#askd').classList.contains('open')")
    assert page.evaluate("document.activeElement.id") == "askd-launch"


def test_ctrl_k_opens_at_once_and_plain_k_never_does(live, browser):  # RF5
    page = _open(live, browser)
    page.evaluate("const t=document.createElement('textarea');t.id='elsewhere';document.querySelector('main').append(t)")
    page.click("#elsewhere")
    page.keyboard.type("kkk")
    assert "open" not in page.get_attribute("#askd", "class")
    page.keyboard.press("Control+k")
    assert "open" in page.get_attribute("#askd", "class") and "instant" in page.get_attribute("#askd", "class")
    page.keyboard.press("Control+k")
    assert "open" not in page.get_attribute("#askd", "class")


def test_a_suggestion_answers_with_no_ai(live, browser):
    page = _open(live, browser)
    page.click("#askd-launch")
    page.click("#askd [role=tab] >> text=Chat")  # the questions live on the Chat tab (layout A, 2026-12-13)
    page.click("#askd .askd-chip >> text=Who should I follow up with?")
    page.wait_for_selector("#askd .askd-v")
    assert "no AI used" in page.inner_text("#askd .askd-src")


def test_a_pasted_link_shows_the_role_the_plan_and_one_filled_button(live, browser, monkeypatch):
    monkeypatch.setattr(paste, "from_link", lambda url, fetchers=None, _f=paste.from_link: _f(url, FETCH))
    page = _open(live, browser)
    page.click("#askd-launch")
    page.fill("#askd-q", GH)
    page.keyboard.press("Enter")
    page.wait_for_selector("#askd .askd-role h3")
    assert page.inner_text("#askd .askd-role h3") == "Data Lead"
    assert page.locator("#askd .askd-plan li").count() == 5
    assert page.locator("#askd .btn.primary:visible").count() == 1
    assert "uses credits" in page.inner_text("#askd .btn.primary")
    assert page.errors == []


def test_get_it_ready_follows_the_run(live, browser, monkeypatch):
    monkeypatch.setattr(paste, "from_link", lambda url, fetchers=None, _f=paste.from_link: _f(url, FETCH))
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: None)
    page = _open(live, browser)
    page.click("#askd-launch")
    page.fill("#askd-q", GH)
    page.keyboard.press("Enter")
    page.click("#askd .btn.primary")
    page.wait_for_selector("#askd .askd-steps li:nth-child(5)")
    assert page.locator("#askd .askd-steps li").count() == 5 and "You can close this" in page.inner_text("#askd")
    assert page.locator("#askd .askd-steps li.done").count() >= 1  # saved to Roles


def test_phone_sheet_fits(live, browser):
    page = _open(live, browser, width=390, height=844)
    page.click("#askd-launch")
    page.wait_for_selector("#askd.open")
    page.wait_for_timeout(500)
    box = page.locator("#askd").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.errors == []


def test_reduced_motion_fades_without_moving(live, browser):
    page = _open(live, browser, reduced=True)
    page.click("#askd-launch")
    page.wait_for_selector("#askd.open")
    assert page.evaluate("getComputedStyle(document.querySelector('#askd')).transform") in ("none", "")


def test_the_who_do_i_know_chip_waits_for_a_company(live, browser):
    page = _open(live, browser)
    page.click("#askd-launch")
    page.click("#askd [role=tab] >> text=Chat")  # the questions live on the Chat tab (layout A, 2026-12-13)
    page.click("#askd .askd-chip >> text=Who do I know at?")
    assert page.input_value("#askd-q") == "Who do I know at " and page.locator("#askd .askd-v").count() == 0


def test_reduced_motion_keyboard_open_is_instant_and_nothing_moves(live, browser):  # review
    page = _open(live, browser, reduced=True)
    page.keyboard.press("Control+k")
    d = page.evaluate("getComputedStyle(document.querySelector('#askd')).transitionDuration")
    assert set(d.replace(" ", "").split(",")) == {"0s"}, d
    css = page.evaluate("""() => { const s = document.createElement('div'); s.innerHTML =
      '<div class="askd-bar"><span></span></div><ol><li class="done"><span class="askd-dot"></span></li></ol>';
      document.querySelector('#askd .askd-body').append(s);
      return [getComputedStyle(s.querySelector('.askd-bar span')).transitionDuration,
              getComputedStyle(s.querySelector('.askd-dot')).animationName] }""")
    assert css == ["0s", "none"], css


def test_an_answer_offers_the_other_questions(live, browser):
    page = _open(live, browser)
    page.click("#askd-launch")
    page.click("#askd [role=tab] >> text=Chat")  # the questions live on the Chat tab (layout A, 2026-12-13)
    page.click("#askd .askd-chip >> text=Who should I follow up with?")
    page.wait_for_selector("#askd .askd-v")
    more = page.locator("#askd .askd-more .askd-chip").all_inner_texts()
    assert "What should I apply to?" in more and "Who should I follow up with?" not in more
    page.click("#askd .askd-more .askd-chip >> text=What should I apply to?")
    page.wait_for_function("document.querySelector('#askd .askd-q')?.textContent === 'What should I apply to?'")


def test_an_empty_box_brings_the_suggestions_back(live, browser):
    page = _open(live, browser)
    page.click("#askd-launch")
    page.click("#askd [role=tab] >> text=Chat")  # the questions live on the Chat tab (layout A, 2026-12-13)
    page.click("#askd .askd-chip >> text=Who should I follow up with?")
    page.wait_for_selector("#askd .askd-v")
    page.keyboard.press("Escape")  # the box is empty: back to the start, still open
    page.wait_for_selector("#askd .askd-intro")
    assert "open" in page.get_attribute("#askd", "class")
    page.keyboard.press("Escape")  # at the start, Escape closes
    page.wait_for_function("!document.querySelector('#askd').classList.contains('open')")
    page.click("#askd-launch")
    page.click("#askd [role=tab] >> text=Chat")  # the questions live on the Chat tab (layout A, 2026-12-13)
    page.click("#askd .askd-chip >> text=What should I apply to?")
    page.wait_for_selector("#askd .askd-v")
    page.fill("#askd-q", "abc")
    page.fill("#askd-q", "")
    page.dispatch_event("#askd-q", "input")
    page.wait_for_selector("#askd .askd-intro")
