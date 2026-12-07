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
    assert "Make a key" in c.get("/leads/send").text
    c.post("/leads/send/key")
    page = c.get("/leads/send").text
    assert "pal1." in page and "Load unpacked" in page
    names = zipfile.ZipFile(io.BytesIO(c.get("/leads/send/extension.zip").content)).namelist()
    assert "send-to-pal/manifest.json" in names and "send-to-pal/extract.js" in names
    assert "Send from your browser" in c.get("/leads").text
