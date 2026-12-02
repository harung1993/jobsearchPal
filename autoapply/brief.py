"""Morning brief email: the pal's welcome, good news first, today's picks, and where every application stands.

Sent to yourself over Gmail SMTP with the same app password the email sync uses, so it lands in
the inbox your morning brief already reads. The subject always starts "Job search brief": the email sync
recognises its own brief by that prefix (emailsync.py), and filters can rely on it. What follows the prefix is
the best news of the day, never a rejection (VOICE.md).
"""
from __future__ import annotations

import os
import smtplib
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from html import escape

from . import pal, stats
from .db import DB

LABELS = {"confirmed": "received", "rejected": "closed"}  # same words as the dashboard


FOOTER_TEXT = "jobsearchPal, part of palStack.io (https://palstack.io): privacy-first tools that run on your own computer."


def _recent_events(db: DB, hours: int = 30) -> list[dict]:
    cut = datetime.now() - timedelta(hours=hours)
    out = []
    for e in db.events():
        try:
            at = datetime.strptime(e["at"][:16], "%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            continue
        if at >= cut and e["kind"] != "applied":
            out.append(e)
    return out


def _co(name: str) -> str:
    # Board slugs come through lower-case ("acme"); tracker rows keep their own spelling.
    return name.title() if name and name.islower() else (name or "")


GOOD_FIRST = {"offer": 0, "interview": 1, "recruiter": 2, "confirmed": 3, "agency": 4, "rejected": 5}


def _good_first(news: list[dict]) -> list[dict]:
    return sorted(news, key=lambda e: GOOD_FIRST.get(e["kind"], 4))


def headline(db: DB, news: list[dict], ready: list[dict]) -> str:
    """The best news for the subject line: an offer, an interview, a reply, then what's ready. Never a rejection."""
    parts = []
    for kind, say in (("offer", "An offer from {co}"), ("interview", "{co} wants to talk"), ("recruiter", "{co} wrote back")):
        hit = next((e for e in news if e["kind"] == kind), None)
        if hit:
            parts.append(say.format(co=pal.company(db, hit)))
            break
    if ready:
        parts.append(f"{len(ready)} role{'' if len(ready) == 1 else 's'} ready for you")
    return ", and ".join(parts) if parts else "nothing new this morning"


def compose(db: DB, review_url: str = "", today: date | None = None, label: str = "Work search",
            floor: int = 3, data_dir=None, settings=None) -> tuple[str, str, str]:
    """Returns (subject, text, html)."""
    s = stats.compute(db, today, floor=floor)
    from . import nudges
    ready, news = s["ready"], _recent_events(db)
    todo = nudges.compute(db, data_dir, settings=settings) if data_dir else []
    left = max(0, s["dua_floor"] - s["this_week"])
    dua = f"{s['this_week']} of {s['dua_floor']} this week" + (", covered" if not left else f", {left} to go")
    now = datetime.now() if today is None else datetime.combine(today, datetime.now().time())
    first = ((getattr(settings, "profile", None) or {}).get("first_name") or "") if settings else ""
    g = pal.greeting(db, s, now, first)
    market = g["market"] or (pal.market_line(now.date()) if now.day <= 7 else None)  # once a month, in the first week
    count = f" · {label} {s['this_week']}/{s['dua_floor']}" if s["dua_floor"] else ""  # no goal, no count (not claiming)
    from .agentlogin import login_warning
    signin = login_warning()  # first, in the subject and above the news: nothing below runs until it's fixed
    subject = f"Job search brief: {'Claude sign-in needs you · ' if signin else ''}{headline(db, news, ready)}{count}" + (
        f" · {len(todo)} to do" if todo else "")
    base = review_url.rstrip("/")
    from . import finish_here
    here = bool(settings is not None and finish_here.box_from(settings))  # Finish it here is on

    from . import coachday
    cday = coachday.today(db, (today or date.today()))
    cnote = (cday or {}).get("note") or []
    effort = _effort(db, s, left if s["dua_floor"] else 0)
    t = ([f"FIX FIRST: {signin}", ""] if signin else []) + [g["title"], *(cnote or [g["line"]]), effort, ""]
    if market:
        t += [f"{market['text']} ({market['source']}, checked {market['checked']})", ""]
    from . import coach
    my_plan = coach.plan_line(coach.plan(db, s["this_week_start"]))  # the person's own words; no nagging when there's none
    from . import goals  # weekly goals: today's share, and on Sunday a look-back (no nagging when there's none)
    day = now.date()
    lb = goals.lookback(db, day)
    lb_line = f"Last week: {goals.summary(lb['did'])}. Plan this week: {base}/plan" if lb and goals.summary(lb["did"]) else ""
    today_line = "" if lb else goals.today_line(goals.today_view(db, day))
    t += [f"{label}: {dua}"] + ([f"Your plan this week: {my_plan}"] if my_plan else [])
    t += ([lb_line] if lb_line else []) + ([f"Today's plan: {today_line}"] if today_line else []) + [""]
    if todo:
        t.append(f"TO DO ({len(todo)})")
        t += [f"- {n['title']} · {n['about']} · {n['why']}" for n in todo[:8]]
        t += [f"  {base}/#todo" if base else "", ""]
    t.append(f"READY FOR YOU ({len(ready)})")
    for j in ready:
        t.append(f"- {_co(j['company'])} · {j['title']}" + (f" · {j['pay']}" if j["pay"] else ""))
        t.append(f"  review: {base}/job/{j['id']}   " + (f"finish it here: {base}/job/{j['id']}#finish" if here
                                                         else f"finish on Mac: autoapply-finish {j['id']}"))
    if not ready:
        t.append("- nothing new today")
    from . import prep
    recent = ((today or date.today()) - timedelta(days=30)).isoformat()
    ivs = [r for r in prep.interviews(db, data_dir) if r["latest"] >= recent][:5] if data_dir else []
    if ivs:
        t += ["", f"INTERVIEWS ({len(ivs)})"]
        for r in ivs:
            st = {"ready": f"prep pack: {base}/prep/{r['job']['id']}", "update": "prep pack updating next run",
                  "due": "prep pack next run"}[r["state"]]
            t.append(f"- {_co(r['job']['company'])} · {r['job']['title']} · {st}")
    t += ["", f"NEW REPLIES ({len(news)})"]
    t += [f"- {LABELS.get(e['kind'], e['kind'])}: {e['sender'].split(' <')[0]} · {e['subject']}" for e in _good_first(news)] or ["- none yet"]
    if any(e["kind"] == "rejected" for e in news):
        t.append("  The closed ones need nothing from you. Most applications end this way, even good ones.")
    t += ["", f"APPLICATIONS: {s['applied']} sent · {s['interviews']} interviews · {s['waiting']} still in play · "
              f"{s['rejected']} closed · {s['no_reply']} no reply yet · {s['response_rate']}% response rate"]
    for j in s["applications"][:15]:
        t.append(f"- {j['applied_label']}: {_co(j['company'])} · {j['title']} · {LABELS.get(j['state'], j['state'])}")
    stale = [r for r in s["runs"] if r["state"] in ("fail", "stale")]
    if stale:
        t += ["", "CHECK: " + "; ".join(f"{r['label']} {r['state']} ({r['when']})" for r in stale)]
    if base:
        t += ["", f"Dashboard: {base}/"]
    t += ["", "--", FOOTER_TEXT]
    text = "\n".join(t)

    html = _coach_html(subject=subject, signin=signin, greeting=g["title"], note=cnote or [g["line"]], effort=effort,
                       now=now, market=market, base=base, here=here, ready=ready, ivs=ivs, todo=todo, news=news, s=s,
                       label=label, my_plan=my_plan, lb_line=(goals.summary(lb["did"]) if lb_line else ""),
                       today_line=today_line, stale=stale)
    return subject, text, html


def _effort(db: DB, s: dict, left: int) -> str:
    """One line of praise from the record (VOICE.md rules 2, 5, 7, 8): what you sent this week, counted up; a quiet
    week gets kindness, never a zero."""
    start = s["this_week_start"].isoformat()
    n = db.conn.execute("select count(*) from jobs where status = 'submitted' and submitted_at >= ?", (start,)).fetchone()[0]
    if n:
        line = f"You've sent {n} application{'' if n == 1 else 's'} this week. That's real work."
        if left:
            line += f" {'One more' if left == 1 else f'{left} more'} by Saturday covers your work-search week."
        return line
    if not s.get("applied"):
        return "Starting a search is a lot. We'll take it one morning at a time."
    return "A quiet week so far, and that happens. One step today is enough."


def _coach_html(*, subject, signin, greeting, note, effort, now, market, base, here, ready, ivs, todo, news, s, label,
                my_plan, lb_line, today_line, stale) -> str:
    """The morning brief as a note from your coach (design B, 2026-12-02): templates/brief_email.html."""
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from markupsafe import Markup
    from pathlib import Path
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=select_autoescape(["html"]))
    rows = []
    for j in ready:
        url = f"{base}/job/{j['id']}"
        rows.append({"company": _co(j["company"]), "title": j["title"], "pay": j.get("pay"),
                     "how": "Answers ready" if j.get("status") == "filled" else "Ready to apply by hand",
                     "url": url, "link_label": "Open it ready to send" if here else "Review",
                     "command": None if here else f"autoapply-finish {j['id']}"})
    interviews = [{"company": _co(r["job"]["company"]), "title": r["job"]["title"],
                   "url": f"{base}/prep/{r['job']['id']}" if r["state"] == "ready" else "",
                   "state": "Your prep pack is updating" if r["state"] == "update" else "Your prep pack comes with the next run"}
                  for r in ivs]
    replies = [{"label": LABELS.get(e["kind"], e["kind"]).capitalize(), "sender": e["sender"].split(" <")[0], "subject": e["subject"]}
               for e in _good_first(news)]
    totals = (f"{s['applied']} sent so far · {s['interviews']} interview{'' if s['interviews'] == 1 else 's'} · "
              f"{s['waiting']} still in play")
    # Labels are our own words (Markup: "Today's" keeps its apostrophe); the values are escaped as usual.
    plan_lines = [(Markup(k), v) for k, v in (("Your plan this week:", my_plan), ("Last week:", lb_line),
                                               ("Today's plan:", today_line)) if v]
    if s["dua_floor"]:
        plan_lines.append((f"{label}:", f"{s['this_week']} of {s['dua_floor']} this week"))
    return env.get_template("brief_email.html").render(
        subject=subject, preview=subject.removeprefix("Job search brief: "), signin=signin,
        dateline=f"{now:%A}, {now:%b} {now.day}", greeting=greeting, note=note, effort=effort, plan_lines=plan_lines,
        market=market, main_url=f"{base}/#ready-h" if ready else f"{base}/",
        main_label=Markup("Open today's roles") if ready else "Open the dashboard", ready=rows, interviews=interviews,
        todo=todo, news=replies, closed_note=any(e["kind"] == "rejected" for e in news), totals=totals, base=base,
        stale="; ".join(f"{r['label']} {r['state']} ({r['when']})" for r in stale))


def send(subject: str, text: str, html: str) -> str:
    """Sends the brief from the main inbox (Gmail, iCloud or Yahoo) to BRIEF_TO, or to itself."""
    from . import mailboxes
    acct = mailboxes.main()
    if not acct:
        raise RuntimeError("set GMAIL_USER and GMAIL_APP_PASSWORD in .env, or connect your email on Setup")
    user, pw = acct["user"], acct["password"]
    to = os.environ.get("BRIEF_TO") or user
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    host, port, mode = mailboxes.PROVIDERS[acct["provider"]]["smtp"]
    if mode == "ssl":
        with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
            smtp.login(user, pw)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as smtp:
            smtp.starttls()
            smtp.login(user, pw)
            smtp.send_message(msg)
    return to
