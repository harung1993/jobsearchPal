"""Builds a demo folder with fictional data, for screenshots and trying the dashboard:
    python3 scripts/demo-data.py /tmp/demo && cd /tmp/demo && autoapply serve   # http://127.0.0.1:8799
Sign in as demo@example.org with the password "demo password" (demo only).
"""
import sys, json, random
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autoapply.db import DB
from autoapply import auth, history
root = Path(sys.argv[1]); (root/"data").mkdir(parents=True, exist_ok=True)
db = DB(root/"data"/"autoapply.db")
auth.save(root/"data", "demo@example.org", "demo password")  # sign-in is always on; a demo account
# Demo data only: fictional companies.
rows = [["Position","Company","Location","Date Applied","Salary","Found on","Applied via","Notes"]]
cos = ["Brightline","Cobalt Labs","Fernwood Health","Gridpoint","Harbor AI","Juniper Data","Kestrel","Lumen Works","Maple Analytics","Nimbus","Orchard","Pinecrest","Quarry","Redwood Metrics","Summit Health","Tidewater"]
plat = ["Greenhouse","Lever","Ashby","Workday","Greenhouse","Ashby"]
random.seed(4)
d0 = datetime(2026,7,20)
for i,c in enumerate(cos*2):
    d = d0 + timedelta(days=int(i*3.4))
    note = random.choice(["","",f"Rejected {(d+timedelta(days=random.randint(5,25))).month}/{(d+timedelta(days=random.randint(5,25))).day}",""])
    rows.append([random.choice(["Senior Analytics Engineer","Staff Data Engineer","Analytics Engineering Manager","Data Platform Lead"]), c+("" if i<16 else " Group"), "Remote", f"{d.month}/{d.day}/2026", "$150K–$190K", "", random.choice(plat), note])
history.import_rows(db, rows)
now = datetime.now()
# A search a few weeks in has interviews and an offer, so Progress > Where your applications went shows every step.
_sent = sorted(db.by_status("submitted"), key=lambda j: j["submitted_at"])
for j, out in zip([j for j in _sent if not j["outcome"]][2:8], ["interview", "interview", "interview", "offer", "confirmed", "confirmed"]):
    db.update(j["id"], outcome=out, outcome_at=(datetime.strptime(j["submitted_at"][:10], "%Y-%m-%d") + timedelta(days=12)).strftime("%Y-%m-%d"))
descs = [  # fictional postings, so the Skills page has something to count
    "Build ELT pipelines with dbt and Snowflake, orchestrated in Airflow. Python and SQL. Looker dashboards for stakeholders.",
    "Own our lakehouse on Databricks (Spark, Delta Lake). Terraform and Kubernetes experience a plus. Mentor junior engineers.",
    "SQL, Python, dbt, BigQuery. Partner with cross-functional teams; experience with A/B testing and Looker.",
    "Data platform on AWS: Kafka streaming, Spark, Airflow, Docker and Kubernetes. Manage a team of 4 engineers.",
    "Analytics engineering with dbt, Snowflake and Tableau. Strong data modeling (Kimball). CI/CD with GitHub Actions.",
    "LLM features: RAG with vector search, Python, AWS. Experience with Databricks or Spark preferred.",
]
for k in range(40):
    jid=f"greenhouse:demo:{k}"
    db.upsert_job({"id":jid,"ats":"greenhouse","company":random.choice(cos),"title":"Analytics Engineer","location":"Remote (US)","url":"https://example.com","apply_url":"https://example.com","description":descs[k % len(descs)]})
    db.update(jid, found_at=(now-timedelta(days=random.randint(0,120))).strftime("%Y-%m-%d %H:%M"))
for k,(c,t,p) in enumerate([("Harbor AI","Senior Analytics Engineer","$170K–$200K"),("Pinecrest","Staff Data Engineer, Platform","$185K–$215K")]):
    jid=f"greenhouse:ready:{k}"
    db.upsert_job({"id":jid,"ats":"greenhouse","company":c,"title":t,"location":"Remote (US)","url":"https://example.com","apply_url":"https://example.com","description":""})
    db.update(jid,status="filled",pay=p,plan_json={"url":"https://example.com"},report_json={"filled":[],"held":[],"unanswered":[],"errors":[]})
for k in range(6):
    db.update(f"greenhouse:demo:{k}", status="skipped", error=random.choice(["onsite only","pay below range","title too junior"]))
ev=[("interview","Jordan Lee <jordan@cobaltlabs.example>","Next steps: schedule time with the hiring manager"),("rejected","Fernwood Health Talent <no-reply@greenhouse.io>","Update on your application"),("confirmed","Harbor AI <no-reply@ashbyhq.com>","Thank you for applying to Harbor AI"),("recruiter","Sam Rivera <sam@talentco.example>","Senior Analytics Engineer, remote, fintech client"),("recruiter","Priya Nair <priya@recruitpartners.example>","Data platform lead role"),("recruiter","Alex Kim <alex@staffingone.example>","Contract-to-hire analytics engineer")]
for i,(k,s,sub) in enumerate(ev):
    db.add_event({"id":f"e{i}","job_id":None,"kind":k,"at":(now-timedelta(days=i*2)).strftime("%Y-%m-%d %H:%M"),"sender":s,"subject":sub})
from autoapply import leads
demo_leads=[("Senior Analytics Engineer","Quarry Labs","Remote","$165K–$190K","LinkedIn"),("Staff Analytics Engineer","Tidewater Bank","Boston, MA","","LinkedIn"),
            ("Analytics Engineering Manager","Lumen Works","Remote","$180K–$210K","Indeed"),("Senior Data Engineer","Orchard Health","Cambridge, MA (Hybrid)","$150K–$175K","Indeed"),
            ("Lead Data Scientist","Summit Robotics","Waltham, MA","","LinkedIn"),("Head of Data","Kestrel Finance","Remote","$200K–$240K","Built In"),
            ("Data Platform Engineer","Nimbus Retail","New York, NY","","Glassdoor"),("Senior BI Developer","Maple Insurance","Remote","$130K–$150K","Indeed")]
for i,(t,c,l,sal,src) in enumerate(demo_leads):
    leads.save(db,[{"title":t,"company":c,"location":l,"salary":sal,"url":"https://example.com"}],src,now-timedelta(days=i%4),{"title_keywords":["analytics engineer","data engineer","head of data"]},set())
leads.set_status(db,leads.key("Lumen Works","Analytics Engineering Manager"),"starred")
leads.set_status(db,leads.key("Maple Insurance","Senior BI Developer"),"dismissed")
for kind in ["daily","find","sync-email","brief"]:
    db.log_run(kind, True, "demo")
# A set-up demo user, so screenshots show the app in use rather than the first-run Setup prompts.
import yaml
start=(now-timedelta(weeks=7)).date()
(root/"config.yaml").write_text(yaml.safe_dump({"data_dir":"./data","review":{"host":"127.0.0.1","port":8799},
 "search":{"title_keywords":["analytics engineer","data engineer","head of data"],"exclude_keywords":["intern","junior"],"us_only":True},
 "boards":[{"ats":"greenhouse","slug":s} for s in ("harborai","pinecrest","cobaltlabs","gridpoint","juniperdata")]+[{"ats":"ashby","slug":s} for s in ("kestrel","nimbus","orchard")],
 "feeds":["remoteok","remotive","hn_whos_hiring","themuse","himalayas"],
 "work_search":{"label":"Work search","weekly_minimum":3,"state":"MA","claim_start":start.isoformat(),"weekly_benefit":"812","weeks_allowed":"26","certify_day":"Sunday"}},sort_keys=False))
prof=yaml.safe_load((Path(__file__).resolve().parents[1] / "profile.example.yaml").read_text())
prof.update({"first_name":"Alex","last_name":"Morgan","email":"alex.morgan@example.org"})
(root/"profile.yaml").write_text(yaml.safe_dump(prof,sort_keys=False))
(root/"materials").mkdir(exist_ok=True); (root/"materials"/"Morgan Resume - Base.docx").write_bytes(b"")
(root/"data"/"sources.json").write_text(json.dumps({"at":now.strftime("%Y-%m-%d %H:%M"),"sources":{
 "remoteok":{"fetched":96,"matched":4,"new":2,"error":""},"remotive":{"fetched":14,"matched":1,"new":0,"error":""},
 "hn_whos_hiring":{"fetched":212,"matched":6,"new":3,"error":""},"themuse":{"fetched":118,"matched":3,"new":1,"error":""},
 "himalayas":{"fetched":100,"matched":2,"new":1,"error":""}}}))
from autoapply import benefits
benefits.add_resea(db, "MA")
for n,(tid,) in enumerate(db.conn.execute("select id from ui_tasks where kind = 'resea' order by id").fetchall()):
    db.conn.execute("update ui_tasks set due = ?, done = ? where id = ?", ((now+timedelta(days=[-3,6,20][min(n,2)])).date().isoformat(), int(n == 0), tid))
db.conn.commit()
benefits.add_task(db, "Upload ID to the claim portal", (now+timedelta(days=9)).date().isoformat())

(root/"materials"/"context").mkdir(parents=True, exist_ok=True)
(root/"materials"/"context"/"about.md").write_text("Analytics engineer: SQL, Python, dbt, Snowflake, Tableau, Airflow. Data modeling and stakeholder work.\n")

# The Leads board (11/18): a few starred roles at different steps, so the Board view has something to show.
from autoapply import board
for i, (co, t, col, steps, nxt, due) in enumerate([
        ("Lumen Works", "Analytics Engineering Manager", 0, 1, "", ""),
        ("Quarry Labs", "Senior Analytics Engineer", 1, 2, "Find who leads data there", 2),
        ("Tidewater Bank", "Staff Analytics Engineer", 2, 2, "Message Sam Rivera", 0),
        ("Kestrel Finance", "Head of Data", 3, 4, "Prep files, then apply", 1)]):
    k = leads.key(co, t)
    if board.add(db, k, now - timedelta(hours=i)):
        board.move(db, k, col, now - timedelta(hours=i))
        for j in range(steps):
            board.toggle_step(db, k, j)
        if nxt:
            board.save(db, k, nxt, (now + timedelta(days=due)).date().isoformat(), "")

# The coach (11/21): a morning's note, picks, a person to reach and a skip, so the dashboard card has something to show.
# Fictional, like everything here; the real card comes from `autoapply coach` on a live install.
from autoapply import coachday
from autoapply.coach import DAYS as coach_days
from autoapply.prefs import Prefs
today_i = (now.weekday() + 1) % 7  # weeks run Sunday to Saturday
coachday.ensure(db)
pr = Prefs(root/"data", {}); pr.data["coach"] = True; pr.save()
for jid, co, t, loc, d in [
        ("gh:brightwater:1", "Brightwater", "Senior Analytics Engineer", "Remote (US)", "Own our dbt project and Snowflake models. The hiring manager, Riley Chen, leads analytics."),
        ("ashby:fennel:1", "Fennel", "Analytics Engineer", "Remote", "dbt, Looker, stakeholder work with finance."),
        ("gh:corvid:1", "Corvid Systems", "Staff Data Engineer", "New York, NY (on-site)", "On-site five days a week in New York.")]:
    db.upsert_job({"id": jid, "ats": jid.split(":")[0].replace("gh", "greenhouse"), "company": co, "title": t, "location": loc,
                   "url": "https://example.org/" + jid, "apply_url": "https://example.org/" + jid, "description": d})
db.update("gh:corvid:1", status="skipped", error="coach: On-site five days a week in New York")
key = coachday.outreach_key("Riley Chen", "hiring_team", "gh:brightwater:1")
draft = root/"data"/"drafts"/f"{key}.md"
draft.parent.mkdir(parents=True, exist_ok=True)
draft.write_text("Hi Riley,\n\nI applied for the Senior Analytics Engineer role on your team. I've spent the last few years "
                 "owning dbt projects and Snowflake models, and I'd welcome a short conversation about what the team is building.\n\nBest,\nMorgan\n")
db.conn.execute("insert or replace into outreach (key, day, person, email, company, job_id, kind, why, draft_path, state) values "
                "(?, ?, 'Riley Chen', '', 'Brightwater', 'gh:brightwater:1', 'hiring_team', ?, ?, 'suggested')",
                (key, now.date().isoformat(), "Riley Chen leads analytics there. A short note with your application can help.", str(draft)))
db.conn.execute("insert or replace into coach_day (day, json) values (?, ?)", (now.date().isoformat(), json.dumps({
    "note": ["Lean into Analytics Engineer roles this week, and reach someone at each company before you apply.",
             "Analytics Engineer roles are your warmest lane: 4 replies from 9 sent."],
    "picks": [{"id": "gh:brightwater:1", "why": "Remote, your dbt and Snowflake stack", "angle": "your dbt and Snowflake modeling work"},
              {"id": "ashby:fennel:1", "why": "Remote, dbt with finance stakeholders", "angle": "stakeholder work with finance teams"}],
    "skips": [{"id": "gh:corvid:1", "reason": "On-site five days a week in New York", "company": "Corvid Systems", "title": "Staff Data Engineer"}],
    "outreach": [], "followups": [], "prep": [],
    "check": ["Fennel doesn't say which time zones it hires in. Confirm before applying."],
    "week": {"apps": 4, "reach": 120, "prep": 60, "learn": 0, "why": "Your replies came from Analytics Engineer roles, so four of those, plus time to reach people there."},
    "later": [{"day": coach_days[min(6, today_i + 2)], "text": "Check in on your Fennel application if there's no reply."}] if today_i < 5 else [],
    "strategy": {"read": "Your replies came from Analytics Engineer roles where you reached someone first, which is your plan working.",
                 "adjust": "Two of this week's applications had no note to anyone; try one note per application."}})))
db.conn.commit()
from autoapply import strategy  # the person's own strategy (Your coach page), fictional
from autoapply.config import Settings
strategy.save(Settings(root=root, raw={"data_dir": "data"}, profile={}), {
    "aim": "Senior analytics engineer roles at remote-first companies, mid-size and up",
    "edge": "I own a dbt and Snowflake stack end to end and turn it into numbers finance teams trust",
    "channels": "Roles posted in the last 48 hours, and a note to someone on the team before I apply",
    "not_now": "On-site roles and staff titles that want 10 years of management"})

# Coach checks in (12/1): the setting on, yesterday's plan (2 of 4 done, an OK day) and today's plan, so the Today page,
# the evening page and the morning coach have something to show. Fictional, like everything here.
from datetime import date as _date
from autoapply import dayplan
pr = Prefs(root/"data", {}); pr.data.update({"coach_checks_in": True, "evening_at": "20:00", "ask_mood": True}); pr.save()
_today = _date.today()
dayplan.save(db, _today - timedelta(days=1), [
    {"text": "Send Harbor AI, Senior Analytics Engineer", "kind": "apply", "company": "Harbor AI", "done": True, "done_by": "auto"},
    {"text": "Message Sam Rivera about Tidewater Bank", "kind": "reach", "person": "Sam Rivera", "company": "Tidewater Bank",
     "done": True, "done_by": "tap"},
    {"text": "Interview prep, 30 min", "kind": "prep"},
    {"text": "A walk after lunch", "kind": "you"}], "evening")
dayplan.set_mood(db, _today - timedelta(days=1), "ok")
dayplan.save(db, _today, [
    {"text": "Send Brightwater, Senior Analytics Engineer", "kind": "apply", "job_id": "gh:brightwater:1", "company": "Brightwater"},
    {"text": "Message Riley Chen about Brightwater", "kind": "reach", "person": "Riley Chen", "company": "Brightwater"},
    {"text": "Interview prep, 30 min", "kind": "prep"},
    {"text": "Coffee with Jo", "kind": "you"}], "evening")

# Resume check (2026-12-01): a fictional resume with a few things to fix, its free check, and one finished advanced review.
# The demo never starts a review (resumereview.available is False in the demo).
import docx as _docx
from autoapply import resumecheck
from types import SimpleNamespace as _NS
_r = _docx.Document()
_r.sections[0].header.paragraphs[0].text = "Morgan Lee | Denver, CO | morgan@example.org | 303-555-0142"
for _line in ["MORGAN LEE", "Analytics engineer who builds the models finance and operations teams run on.",
              "S K I L L S", "SQL, Python, dbt, Snowflake, Tableau", "PROFESSIONAL EXPERIENCE",
              "Senior Analytics Engineer | Fernwood Health\tMar 2022 - Aug 2026",
              "Responsible for the weekly operations dashboard used by 9 teams",
              "Rebuilt the claims model in dbt, cutting the nightly run from 4 hours to 40 minutes",
              "I worked with clinicians to define quality metrics", "Analytics Engineer | Orchard\tJun 2019 - Feb 2022",
              "Built the first warehouse in Snowflake and moved 30 reports onto it", "EDUCATION",
              "BS Statistics | Colorado State University\t2015 - 2019"]:
    _r.add_paragraph(_line)
_t = _r.add_table(rows=1, cols=2); _t.cell(0, 0).text = "Stakeholder reporting"; _t.cell(0, 1).text = "Data modelling"
_r.save(str(root/"materials"/"Morgan Resume - Base.docx"))
_s = _NS(root=root, data_dir=root/"data", raw={}, profile={})
_free = resumecheck.run_free(db, _s, now)
_adv = {"skim": {"status": "done", "findings": [
            {"id": "skim:0", "reviewer": "skim", "title": "Your summary doesn't name the role you want",
             "body": "The first two lines decide whether the rest gets read. Yours describe your work well but never say analytics engineer.",
             "quote": "Analytics engineer who builds the models finance and operations teams run on.",
             "suggestion": "Senior analytics engineer who rebuilt a health system's claims model in dbt, cutting the nightly run from 4 hours to 40 minutes."}]},
        "manager": {"status": "done", "findings": [
            {"id": "manager:0", "reviewer": "manager", "title": "The roles you save ask for stakeholder work; your bullets hide it",
             "body": "Working with clinicians is the strongest proof you have of it. Say what the metrics changed.",
             "quote": "I worked with clinicians to define quality metrics", "suggestion": ""}]},
        "bullets": {"status": "done", "findings": [
            {"id": "bullets:0", "reviewer": "bullets", "title": "A duty, not a result",
             "body": "\"Responsible for\" says what you were asked to do. Say what the dashboard made possible.",
             "quote": "Responsible for the weekly operations dashboard used by 9 teams",
             "suggestion": "Built and ran the weekly operations dashboard 9 teams plan their week from"}]},
        "story": {"status": "done", "findings": [
            {"id": "story:0", "reviewer": "story", "title": "Your move from Orchard to Fernwood reads as a step up; say so",
             "body": "Senior in the title shows it. One line in your summary about leading the claims rebuild would make the growth plain.",
             "quote": "", "suggestion": ""}]}}
db.conn.execute("insert into resume_check (file_sha, kind, made_at, findings, status, started_at) values (?, 'advanced', ?, ?, 'done', ?)",
                (_free["file_sha"], now.isoformat(timespec="seconds"), json.dumps(_adv), now.isoformat(timespec="seconds")))
db.conn.commit()

# Coach contacts (2026-12-02): a few fictional LinkedIn connections (one at a ready role's company) and one person found.
from autoapply import people as _people
_people.replace_connections(db, [
    {"first": f, "last": l, "name": f"{f} {l}", "url": f"https://www.linkedin.com/in/{f.lower()}{l.lower()}-example",
     "email": "", "company": co, "position": pos, "connected_on": when}
    for f, l, co, pos, when in [("Dana", "Whitfield", "Harbor AI", "Analytics Manager", "14 Feb 2023"),
                                ("Marco", "Ellis", "Gridpoint", "Data Engineer", "02 Sep 2021"),
                                ("Ines", "Okoro", "Summit Health", "Product Analyst", "19 May 2024")]])
_people.add_found(db, "Theo Park", "Pinecrest", "Head of Data Platform", "https://pinecrest.example/about/team",
                  source="you")
# Connection notes (2026-12-14): fictional people the search found for a pick, each with a note to copy.
db.upsert_job({"id": "greenhouse:connect:0", "ats": "greenhouse", "company": "Juniper Data", "title": "Analytics Engineer",
               "location": "Remote (US)", "url": "https://example.com", "apply_url": "https://example.com", "description": ""})
for nm, ti, role, note in [
        ("Maya Chen", "Technical Recruiter", "recruiter",
         "Hi Maya, I am an analytics engineer who builds dbt and Snowflake models that teams rely on. I am interested in the "
         "Analytics Engineer role at Juniper Data and would love to connect."),
        ("Owen Brooks", "Director of Data", "manager",
         "Hi Owen, I lead analytics engineering work in dbt and Snowflake and saw the Analytics Engineer opening on your team. "
         "I would love to connect and learn more about what the team is building."),
        ("Lena Ortiz", "Senior Analytics Engineer", "peer",
         "Hi Lena, fellow analytics engineer here. I saw Juniper Data is hiring on your team and would love to connect and "
         "hear what the work is like.")]:
    _people.add_found(db, nm, "Juniper Data", ti, "https://juniper.example/team", source="agent", why="team page",
                      job_id="greenhouse:connect:0", role=role, note=note)
