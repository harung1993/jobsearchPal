"""Send to Pal: the browser button's endpoint takes jobs with its own key, saves them as starred leads with the
posting date and applicant count, and never adds a role already applied to."""
import io
import zipfile
from datetime import datetime

from autoapply import leads, sendtopal
from autoapply.prefs import Prefs
from test_daily import make
from web_client import client


def test_key_gates_the_endpoint_and_jobs_land_starred(tmp_path, monkeypatch):
    monkeypatch.setenv(sendtopal.KEY, "")  # undone after the test
    s, db, _ = make(tmp_path)
    c = client(s, db)
    job = {"company": "Hooli", "title": "Senior Analytics Engineer", "location": "Boston, MA", "url": "https://www.linkedin.com/jobs/view/42/",
           "meta": "Boston, MA · Reposted 3 hours ago · 12 applicants", "description": "dbt Snowflake"}
    assert c.post("/api/send", json={"jobs": [job]}).status_code == 401  # no key made yet
    k = sendtopal.new_key(Prefs(s.data_dir, s.raw))
    assert c.post("/api/send", json={"jobs": [job]}, headers={"x-pal-key": "wrong"}).status_code == 401
    r = c.post("/api/send", json={"site": "LinkedIn", "jobs": [job]}, headers={"x-pal-key": k})
    assert r.status_code == 200 and r.json()["added"] == 1 and r.headers["access-control-allow-origin"] == "*"
    lead = leads.get(db, leads.key("Hooli", "Senior Analytics Engineer"))
    assert lead["status"] == "starred" and lead["source"] == "sent" and lead["applicants"] == 12 and lead["posted_at"]
    again = c.post("/api/send", json={"jobs": [job]}, headers={"x-pal-key": k}).json()
    assert again["updated"] == 1 and again["added"] == 0
    assert c.post("/api/send", json={"jobs": []}, headers={"x-pal-key": k}).status_code == 400
    assert c.options("/api/send").status_code == 204
    # the key opens only this route
    assert c.get("/leads", headers={"x-pal-key": k}, follow_redirects=False).status_code in (200, 303)


def test_a_list_page_and_text_only_pages(tmp_path):
    s, db, _ = make(tmp_path)
    jobs = [{"company": "Initech", "title": "Data Engineer", "url": "https://www.indeed.com/viewjob?jk=1", "meta": "Just posted"},
            {"company": "", "title": "", "description": "Company: Globex\nTitle: Staff Data Engineer\nRemote\nBuild things."},
            {"company": "", "title": "", "description": ""},
            {"company": "Umbrella", "title": "Analytics Lead", "posted_at": "2026-12-06T10:00:00Z"}]
    out = sendtopal.save(db, s, jobs, "Indeed", now=datetime(2026, 12, 7, 9, 0))
    assert out["added"] == 3 and out["skipped"] == 1
    assert leads.get(db, leads.key("Umbrella", "Analytics Lead"))["posted_at"].startswith("2026-12-06")
    assert leads.get(db, leads.key("Initech", "Data Engineer"))["posted_at"].startswith("2026-12-07")


def test_setup_page_code_and_extension_zip(tmp_path, monkeypatch):
    monkeypatch.setenv(sendtopal.KEY, "")  # undone after the test
    s, db, _ = make(tmp_path)
    c = client(s, db)
    assert "Make a code" in c.get("/leads/send").text
    c.post("/leads/send/key")
    page = c.get("/leads/send").text
    assert "Load unpacked" in page
    names = zipfile.ZipFile(io.BytesIO(c.get("/leads/send/extension.zip").content)).namelist()
    assert "send-to-pal/manifest.json" in names and "send-to-pal/extract.js" in names
    assert "Send from your browser" in c.get("/leads").text


def test_no_extension_folder_means_no_empty_zip(tmp_path, monkeypatch):
    monkeypatch.setattr(sendtopal, "EXT_DIR", tmp_path / "missing")
    s, db, _ = make(tmp_path)
    assert client(s, db).get("/leads/send/extension.zip").status_code == 404
def test_the_extension_can_check_a_code_before_saving_it(tmp_path, monkeypatch):
    monkeypatch.setenv(sendtopal.KEY, "")
    s, db, _ = make(tmp_path)
    c = client(s, db)
    k = sendtopal.new_key(Prefs(s.data_dir, s.raw))
    assert c.options("/api/send/check").status_code == 204
    ok = c.post("/api/send/check", headers={"x-pal-key": k})
    assert ok.status_code == 200 and ok.json() == {"ok": True} and ok.headers["access-control-allow-origin"] == "*"
    bad = c.post("/api/send/check", headers={"x-pal-key": "guess-1234"})
    assert bad.status_code == 401 and "Roles" in bad.json()["error"] and "Leads" not in bad.json()["error"]


def test_wrong_codes_pause_that_address_and_the_right_one_still_waits(tmp_path, monkeypatch):
    monkeypatch.setenv(sendtopal.KEY, "")
    s, db, _ = make(tmp_path)
    c = client(s, db)
    k = sendtopal.new_key(Prefs(s.data_dir, s.raw))
    for _ in range(5):
        assert c.post("/api/send/check", headers={"x-pal-key": "wrong"}).status_code == 401
    paused = c.post("/api/send/check", headers={"x-pal-key": k})
    assert paused.status_code == 429 and "wait" in paused.json()["error"].lower()
    job = {"company": "Hooli", "title": "Data Engineer"}
    assert c.post("/api/send", json={"jobs": [job]}, headers={"x-pal-key": k}).status_code == 429
    assert paused.headers["access-control-allow-origin"] == "*"


def test_setup_page_shows_the_address_and_the_code_apart(tmp_path, monkeypatch):
    monkeypatch.setenv(sendtopal.KEY, "")
    s, db, _ = make(tmp_path)
    c = client(s, db)
    c.post("/leads/send/key")
    k = sendtopal.key(Prefs(s.data_dir, s.raw))
    page = c.get("/leads/send").text
    assert 'id="sendaddr"' in page and 'value="http://testserver"' in page
    assert 'id="sendcode"' in page and sendtopal.grouped(k) in page
    assert sendtopal.grouped(k).replace(" ", "") == k and " " in sendtopal.grouped(k)


def test_the_extension_needs_no_sign_in_only_the_code(tmp_path, monkeypatch):
    """The extension never signs in: both its routes answer on the code alone (the check was behind sign-in once)."""
    monkeypatch.setenv(sendtopal.KEY, "")
    s, db, _ = make(tmp_path)
    c = client(s, db, signed_in=False)
    k = sendtopal.new_key(Prefs(s.data_dir, s.raw))
    assert c.options("/api/send/check").status_code == 204
    assert c.post("/api/send/check", headers={"x-pal-key": k}).json() == {"ok": True}
    assert c.post("/api/send", json={"jobs": [{"company": "Hooli", "title": "Data Engineer"}]},
                  headers={"x-pal-key": k}).json()["added"] == 1
    assert c.get("/api/send/check").status_code in (401, 303, 405)  # nothing else opens up


def test_setup_page_offers_chrome_edge_and_safari(tmp_path, monkeypatch):
    monkeypatch.setenv(sendtopal.KEY, "")
    s, db, _ = make(tmp_path)
    page = client(s, db).get("/leads/send").text
    assert "edge://extensions" in page and "/leads/send/extension.zip" in page
    assert "releases/latest/download/send-to-pal-safari.zip" in page and "Settings &rarr; Extensions" in page
    assert "https://addons.mozilla.org/firefox/addon/send-to-pal/" in page and "under review" not in page and "coming soon" not in page.lower()
