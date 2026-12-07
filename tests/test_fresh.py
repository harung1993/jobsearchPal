"""Fresh roles with less competition: posting dates from each source, applicant counts where shown, the window and cap
in Settings, and the Leads page's Fresh tab."""
from datetime import datetime, timedelta

from autoapply import fresh, leads, rank
from autoapply.prefs import Prefs
from test_daily import make, upd
from web_client import client

NOW = datetime(2026, 11, 30, 9, 0)


def test_parse_when_handles_each_source_shape():
    assert fresh.parse_when("2026-11-29T14:00:00Z") is not None
    assert fresh.parse_when("2026-11-29T14:00:00.123456789-05:00") is not None  # nanoseconds
    assert fresh.parse_when(1764460800000) == fresh.parse_when(1764460800)  # Lever ms vs. epoch seconds
    assert fresh.parse_when("Sat, 29 Nov 2026 14:00:00 +0000") is not None  # RSS
    assert fresh.parse_when("2026-11-29") == datetime(2026, 11, 29)
    for junk in (None, "", "soon", 0, True):
        assert fresh.parse_when(junk) is None
    assert fresh.stamp("2026-11-29") == "2026-11-29 00:00:00" and fresh.stamp(None) == ""


def test_age_and_applicants_from_text():
    assert fresh.age_from_text("Boston, MA · Reposted 2 days ago · Over 100 applicants", NOW) == NOW - timedelta(days=2)
    assert fresh.age_from_text("3 hours ago", NOW) == NOW - timedelta(hours=3)
    assert fresh.age_from_text("an hour ago", NOW) == NOW - timedelta(hours=1)
    assert fresh.age_from_text("Just posted", NOW) == NOW
    assert fresh.age_from_text("Join us today and grow", NOW) is None
    assert fresh.applicants_from_text("Over 100 applicants") == 101
    assert fresh.applicants_from_text("· 37 applicants") == 37
    assert fresh.applicants_from_text("Among the first 25 applicants") == 25
    assert fresh.applicants_from_text("Be an early applicant") == fresh.EARLY
    assert fresh.applicants_from_text("Great team") is None
    assert [fresh.competition(n) for n in (fresh.EARLY, 12, 60, 101, None)] == ["low", "low", "medium", "high", ""]


def test_why_not_window_and_cap_and_unknowns_pass():
    opts = {"hours": 48, "max_applicants": 50}
    assert fresh.why_not({"posted_at": "2026-11-29 09:00:00"}, opts, NOW) == ""
    assert "outside" in fresh.why_not({"posted_at": "2026-11-25 09:00:00"}, opts, NOW)
    assert "over your cap" in fresh.why_not({"posted_at": "2026-11-29 09:00:00", "applicants": 101}, opts, NOW)
    assert fresh.why_not({"posted_at": "2026-11-29 09:00:00", "applicants": fresh.EARLY}, opts, NOW) == ""
    assert fresh.why_not({"found_at": "2026-11-30 06:30:00"}, opts, NOW) == ""  # no post date: first seen stands in
    assert fresh.why_not({}, opts, NOW) == ""


LINKEDIN = """Your job alert for analytics engineer
Senior Analytics Engineer
Hooli
Cambridge, MA
Be an early applicant
View job: https://www.linkedin.com/comm/jobs/view/111/?trackingId=abc

---------------------------------------------------------

Analytics Engineer
Initech
Boston, MA
3 days ago
Over 100 applicants
View job: https://www.linkedin.com/comm/jobs/view/222/?trackingId=def
"""


def test_alert_parse_reads_age_and_applicants_without_breaking_fields():
    got = leads.parse(LINKEDIN, NOW)
    assert [(j["company"], j["location"]) for j in got] == [("Hooli", "Cambridge, MA"), ("Initech", "Boston, MA")]
    assert got[0]["applicants"] == fresh.EARLY and got[0]["posted_at"] == ""
    assert got[1]["applicants"] == 101 and got[1]["posted_at"] == "2026-11-27 09:00:00"


def test_upsert_keeps_post_date_and_fills_it_in_later(tmp_path):
    s, db, _ = make(tmp_path)
    j = db.get("gh:a:1")
    assert j["posted_at"] is None and j["applicants"] is None
    db.upsert_job({**j, "posted_at": "2026-11-29 08:00:00", "applicants": 12})  # seen again with a date
    assert db.get("gh:a:1")["posted_at"] == "2026-11-29 08:00:00" and db.get("gh:a:1")["applicants"] == 12
    db.upsert_job({**j, "posted_at": "2026-11-30 08:00:00"})  # the first date stays
    assert db.get("gh:a:1")["posted_at"] == "2026-11-29 08:00:00"


def test_candidates_keep_to_the_window_and_lift_few_applicants(tmp_path):
    s, db, _ = make(tmp_path)
    old = (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
    new = (datetime.now() - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M:%S")
    db.update("gh:a:1", posted_at=old)
    db.update("wd:c:3", posted_at=new, applicants=fresh.EARLY)
    assert {c["id"] for c in rank.candidates(db, s)} >= {"gh:a:1", "wd:c:3"}  # window off by default
    upd(Prefs(s.data_dir, s.raw), fresh_hours=48)
    c = rank.candidates(db, s)
    assert "gh:a:1" not in [x["id"] for x in c] and c[0]["id"] == "wd:c:3"
    assert c[0]["applicants"] == "early applicant" and c[0]["posted_at"] == new
    assert db.get("gh:a:1")["status"] == "new"  # left out, not skipped: widen the window and it's back
    parts = dict(rank.score_parts(db.get("wd:c:3"), s.raw["search"], set()))
    assert parts["Few applicants so far (early applicant)"] == 1.5
    off = dict(rank.score_parts(db.get("wd:c:3"), s.raw["search"], set(), favor_few=False))
    assert not any("applicant" in k for k in off)


def test_listing_merges_jobs_and_leads_fewest_applicants_first(tmp_path):
    s, db, _ = make(tmp_path)
    db.update("gh:a:1", posted_at=(NOW - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S"))
    db.update("wd:c:3", posted_at=(NOW - timedelta(hours=60)).strftime("%Y-%m-%d %H:%M:%S"))
    db.update("gh:b:2", posted_at=(NOW - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"), applicants=150)
    leads.save(db, leads.parse(LINKEDIN, NOW), "Linkedin", NOW, s.raw["search"], set())
    rows = fresh.listing(db, s, hours=48, now=NOW, company_first=False)
    names = [r["company"] for r in rows]
    assert names[0] == "Hooli"  # early applicant first
    assert "Initech" not in names  # the 3-day-old alert role and the 60-hour board role are outside 48 hours
    assert names.index("Acme") < names.index("Globex")  # unknown count before a crowded one
    assert "Globex" not in [r["company"] for r in fresh.listing(db, s, hours=48, max_applicants=100, now=NOW)]
    first = [r["company"] for r in fresh.listing(db, s, hours=48, now=NOW)]  # company sites first (the default)
    assert first[-1] == "Hooli" and first.index("Acme") < first.index("Globex")  # the alert-only lead waits


def test_settings_and_fresh_tab(tmp_path):
    s, db, _ = make(tmp_path)
    c = client(s, db)
    r = c.post("/settings", data={"tab": "daily", "fresh_form": "1", "fresh_hours": "24", "max_applicants": "50",
                                  "favor_few_applicants": "1"}, follow_redirects=False)
    assert r.status_code == 303
    d = Prefs(s.data_dir, s.raw).data
    assert (d["fresh_hours"], d["max_applicants"], d["favor_few_applicants"]) == (24, 50, True)
    c.post("/settings", data={"tab": "daily", "fresh_form": "1", "fresh_hours": "999"})  # not an offered window: kept
    assert Prefs(s.data_dir, s.raw).data["fresh_hours"] == 24
    page = c.get("/settings?tab=daily").text
    assert "Only roles posted within" in page and "Favor roles with few applicants" in page
    page = c.get("/leads?show=fresh").text
    assert "Fresh" in page and "Senior Analytics Engineer" in page and "company sites first, then fewest applicants" in page.lower()
    assert c.get("/leads?show=fresh&hours=48").status_code == 200


def test_company_first_ranks_feed_roles_down(tmp_path):
    s, db, _ = make(tmp_path)
    feed = {"title": "Analytics Engineer", "ats": "feed", "description": "", "found_at": "2026-11-30 06:30:00"}
    on = dict(rank.score_parts(feed, s.raw["search"], set(), now=NOW, company_first=True))
    off = dict(rank.score_parts(feed, s.raw["search"], set(), now=NOW, company_first=False))
    assert -3.0 in on.values() and -0.5 in off.values()


def test_strategy_rules_save_and_reach_the_coach(tmp_path):
    from autoapply import coachday, strategy
    s, db, _ = make(tmp_path)
    c = client(s, db)
    assert strategy.rules(s) == {"hours": 0, "company_first": True}
    page = c.get("/coach").text
    assert "Pull roles posted in the" in page and "Company's own site first" in page
    r = c.post("/coach/strategy", data={"rules_form": "1", "fresh_hours": "48"}, follow_redirects=False)
    assert r.status_code == 303
    assert strategy.rules(s) == {"hours": 48, "company_first": False}  # unticked box: off
    assert strategy.load(s) == {}  # a rules-only save leaves the written strategy alone
    c.post("/coach/strategy", data={"rules_form": "1", "fresh_hours": "24", "company_first": "1"})
    assert Prefs(s.data_dir, s.raw).data["fresh_hours"] == 24  # the same setting as Settings > Daily run
    text, _ = coachday.digest(db, s)
    assert "only roles posted in the last 24 hours; the company's own careers site first" in text


def test_fresh_alert_leads_reach_the_coach_as_feed_roles(tmp_path):
    from test_leads import LINKEDIN as ALERT
    s, db, _ = make(tmp_path)
    upd(Prefs(s.data_dir, s.raw), fresh_hours=48)
    now = datetime.now()
    leads.save(db, leads.parse(ALERT, now), "Linkedin", now - timedelta(hours=3), s.raw["search"], set())
    db.conn.execute("update leads set first_seen = ? where company = 'Initech'",
                    ((now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M"),))  # an old alert stays a lead
    assert leads.promote_fresh(db, s, now=now) == 1
    j = db.get("linkedin:111")
    assert (j["ats"], j["company"], j["status"]) == ("feed", "Hooli", "new")
    assert leads.get(db, leads.key("Hooli", "Senior Analytics Engineer"))["job_id"] == "linkedin:111"
    assert leads.promote_fresh(db, s, now=now) == 0  # once only
    assert "linkedin:111" in [c["id"] for c in rank.candidates(db, s)]
    parts = dict(rank.score_parts(j, s.raw["search"], set(), company_first=True))
    assert parts["From a job alert: the apply step looks for it on the company's own site first"] == -1.0


def test_an_empty_window_widens_to_a_week_and_says_so(tmp_path):
    from autoapply import coachday
    s, db, _ = make(tmp_path)
    upd(Prefs(s.data_dir, s.raw), fresh_hours=48)
    db.update("gh:a:1", posted_at=(datetime.now() - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"))
    for jid in ("gh:b:2", "wd:c:3"):
        db.update(jid, posted_at=(datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S"))
    info = {}
    assert [c["id"] for c in rank.candidates(db, s, info=info)] == ["gh:a:1"]  # 4 days old: in the week, not 20
    assert info == {"hours": 48, "widened_to": 168}
    text, refs = coachday.digest(db, s)
    assert "go back 7 days" in text and refs["window"]["widened_to"] == 168
    db.update("wd:c:3", posted_at=(datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S"))
    info = {}
    assert [c["id"] for c in rank.candidates(db, s, info=info)] == ["wd:c:3"] and info["widened_to"] == 0
