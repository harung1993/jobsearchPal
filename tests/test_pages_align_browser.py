"""The other pages line up too (2026-12-10, after Today's pass): measured on the demo data, in Chromium."""
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from autoapply import auth, config, guide
from autoapply.db import DB
from autoapply.web import make_app
from test_guide_browser import browser  # noqa: F401 (fixture)

pw = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    import uvicorn
    root = tmp_path_factory.mktemp("demo")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo-data.py"), str(root)], check=True, capture_output=True)
    s = config.load(str(root / "config.yaml"), str(root / "profile.yaml"))
    db = DB(s.data_dir / "autoapply.db")
    guide.save(s.data_dir, {"seen": {k: "2026-12-01" for k in ("tour:today", "tour:roles", "tour:job", "tour:dua", "tour:applied")}})
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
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


def _open(demo, browser, path, width=1440):
    ctx = browser.new_context(viewport={"width": width, "height": 1000})
    ctx.add_cookies([{"name": auth.COOKIE, "value": auth.make_cookie(auth.load(demo["s"].data_dir)), "url": demo["url"]}])
    page = ctx.new_page()
    page.goto(demo["url"] + path)
    page.wait_for_timeout(400)
    page.evaluate("document.querySelectorAll('dialog[open]').forEach(d => d.close()); document.querySelectorAll('.pg-layer,.pg-card').forEach(e => e.remove())")
    return page


def _spread(xs):
    return max(xs) - min(xs)


@pytest.mark.parametrize("path", ["/applied", "/dua", "/", "/leads"])
def test_tags_are_in_sentence_case(demo, browser, path):
    page = _open(demo, browser, path)
    bad = page.evaluate("""() => [...document.querySelectorAll('.pill')].map(p => p.innerText.trim()).filter(t =>
      t && (t[0] !== t[0].toUpperCase() || t.split(/\\s+/).slice(1).some(w => /^[A-Z][a-z]/.test(w))))""")
    assert not bad, bad  # "No reply yet", not "No Reply Yet" or "no reply yet"


def test_inbox_date_and_subject_line_up_with_the_category(demo, browser):
    page = _open(demo, browser, "/emails?show=all")
    rows = page.evaluate("""() => [...document.querySelectorAll('table.emails tbody tr')].filter(r => r.querySelector('select')).map(r => {
      const mid = e => { const b = e.getBoundingClientRect(); return b.top + b.height / 2 };
      const line = e => { const g = document.createRange(); g.selectNodeContents(e); const b = g.getClientRects()[0]; return b.top + b.height / 2 };
      return [line(r.cells[0]), line(r.querySelector('summary b')), mid(r.querySelector('select[name=kind]'))] })""")
    assert rows
    for date, subj, sel in rows:
        assert abs(date - sel) <= 3 and abs(subj - sel) <= 3, (date, subj, sel)


def test_inbox_category_names_fit(demo, browser):
    page = _open(demo, browser, "/emails?show=all")
    cut = page.evaluate("""() => { const c = document.createElement('canvas').getContext('2d');
      return [...document.querySelectorAll('select[name=kind]')].filter(s => { const cs = getComputedStyle(s);
        c.font = cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
        const room = s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
        return c.measureText(s.options[s.selectedIndex].text).width > room + 1 }).map(s => s.options[s.selectedIndex].text) }""")
    assert not cut, cut


def test_inbox_on_a_phone_gives_the_email_the_width(demo, browser):
    page = _open(demo, browser, "/emails?show=all", width=390)
    widths = page.evaluate("() => [...document.querySelectorAll('table.emails summary')].map(s => s.getBoundingClientRect().width)")
    assert widths and min(widths) >= 260, widths
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_log_columns_line_up_from_week_to_week(demo, browser):
    page = _open(demo, browser, "/dua")
    cols = page.evaluate("""() => [...document.querySelectorAll('section table')].filter(t => t.tHead && /Activity/.test(t.tHead.innerText))
      .map(t => [...t.tHead.rows[0].cells].map(c => Math.round(c.getBoundingClientRect().left)))""")
    assert len(cols) >= 2
    for i in range(len(cols[0])):
        assert _spread([c[i] for c in cols]) <= 1, cols


def _new_job(demo):
    return next(j["id"] for j in demo["db"].all() if j["status"] == "new")


def test_a_new_role_has_no_empty_column(demo, browser):
    from urllib.parse import quote
    page = _open(demo, browser, "/job/" + quote(_new_job(demo), safe=""))
    # The document workspace (2026-12-15): documents on the left, the side panel on the right. A new role has no
    # documents yet, so the job description fills the left column instead of leaving it empty.
    lefts = page.evaluate("() => [...document.querySelectorAll('.ws-main section.card')].filter(s => s.offsetParent).map(s => Math.round(s.getBoundingClientRect().left))")
    assert lefts and _spread(lefts) <= 1, lefts
    docs = page.evaluate("() => { const d = document.querySelector('.ws-docs'); return [d.getBoundingClientRect().height, !document.getElementById('jd').hidden] }")
    assert docs[0] > 100 and docs[1], docs


def test_person_links_line_up_with_the_text_above(demo, browser):
    from urllib.parse import quote
    page = _open(demo, browser, "/job/" + quote(_new_job(demo), safe=""))
    d = page.evaluate("""() => { const a = [...document.querySelectorAll('a.btn.ghost')].find(x => /hiring manager/i.test(x.textContent));
      if (!a) return null; const p = a.closest('p').previousElementSibling, r = document.createRange();
      r.selectNodeContents(a); const t = document.createRange(); t.selectNodeContents(p);
      return [t.getClientRects()[0].left, r.getClientRects()[0].left] }""")
    assert d and abs(d[0] - d[1]) <= 2, d


def test_sources_header_reads_on_a_phone(demo, browser):
    page = _open(demo, browser, "/leads", width=390)
    h = page.evaluate("""() => { const s = document.querySelector('summary h2 > span'); const r = document.createRange(); r.selectNodeContents(s);
      return r.getClientRects().length }""")
    assert h == 1  # "Where your jobs come from" on one line, the count under it
