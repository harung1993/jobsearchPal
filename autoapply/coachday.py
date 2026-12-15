"""The coach: one call a morning that reads the person's whole search and says what to do next to get hired.

Python gathers the facts (the digest), one model call with no tools coaches and judges, and Python checks every id,
person, number and name in the reply against the digest before anything is saved. The person sends every message
themselves.
"""
from __future__ import annotations

import hashlib

SCHEMA = """
create table if not exists coach_day (   -- one validated coach reply a day
  day text primary key, json text, usage_id integer, fallback integer default 0,
  at text default (datetime('now', 'localtime'))
);
create table if not exists outreach (    -- people the coach suggested reaching; the person sends each note
  key text primary key, day text, person text, email text, company text, job_id text, kind text, why text,
  draft_path text, state text default 'suggested', changed text
);
"""

STAGES = ("coach", "drafts")


def ensure(db) -> None:
    db.conn.executescript(SCHEMA)


def enabled(prefs) -> bool:
    return bool(prefs.data.get("coach", False))


def model(prefs, stage: str) -> str:
    """The coach and drafts default to sonnet: the judgement and the voice are the point (Daily run settings)."""
    return prefs.data.get(f"{stage}_model") or "sonnet"


def outreach_key(person: str, kind: str, job_id: str | None) -> str:
    parts = [(person or "").strip().lower(), (kind or "").strip().lower(), job_id or ""]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


# ---- the digest: everything the coach may use, computed here ------------------------------------

import email.utils  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from datetime import date, datetime, timedelta  # noqa: E402

DIGEST_CHARS = 60000
CANDIDATES = 15
RECENT_OUTREACH_DAYS = 30
NAMED = re.compile(r"(?:hiring manager|reports? to|work(?:ing)? with|recruiter)[:\s,\-]+(?:is\s+)?([A-Z][a-z]+ [A-Z][a-z]+)")


def fmt_day(d: date) -> str:
    """The one date form the coach sees and may repeat: "Tue 24 Nov"."""
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def _day(s: str | None) -> str:
    return (s or "")[:10]


def _utc_day(s: str) -> date:
    """jobs.found_at is SQLite's current_timestamp (UTC): the local day it was found."""
    from datetime import timezone
    try:
        return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone().date()
    except ValueError:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()


def people(db, cands: list[dict], now: datetime) -> list[dict]:
    """Everyone the person has a real link to, each with a ref the coach must use: contacts, people who wrote to them
    about a job, and names a candidate posting gives next to a cue ("the hiring manager, Dana Wu")."""
    from . import coach
    coach.ensure(db)
    out: list[dict] = []
    by_email: dict[str, dict] = {}
    by_name: dict[tuple, dict] = {}

    def add(name: str, company: str, addr: str, link: str, last: str):
        addr = (addr or "").lower()
        key = (name.lower(), coach._norm(company))
        p = by_email.get(addr) if addr else None
        p = p or by_name.get(key)
        if p:
            p["last"] = max(p["last"], last)
            p["email"] = p["email"] or addr
            p["company"] = p["company"] or company
            if addr:
                by_email[addr] = p
            return
        p = {"name": name, "company": company or "", "email": addr, "link": link, "last": last}
        out.append(p)
        by_name[key] = p
        if addr:
            by_email[addr] = p

    for c in coach.contacts(db):
        add(c["name"], c.get("company") or "", c.get("email") or "", "contact", _day(c["at"]))
    jobs = {j["id"]: j for j in db.all()}
    for e in reversed(db.events()):  # oldest first, so "last" ends on the latest
        if e["kind"] in ("rejected",):
            continue
        name, addr = email.utils.parseaddr(e["sender"] or "")
        if not name or not addr or any(n in addr.lower() for n in ("no-reply", "noreply", "donotreply", "notifications@")):
            continue
        company = (jobs.get(e["job_id"]) or {}).get("company") or ""
        add(name.strip().strip('"'), company, addr, "wrote to you", _day(e["at"]))
    for srow in db.sent():  # your mail to someone already known moves their last touch
        for addr in (srow["to_addrs"] or "").lower().split():
            if addr in by_email:
                by_email[addr]["last"] = max(by_email[addr]["last"], _day(srow["at"]))
    for c in cands:
        for m in NAMED.finditer(c.get("description") or ""):
            add(m.group(1), c.get("company") or "", "", "named in posting", "")
    from . import people as _people  # Coach contacts (2026-12-02): people known at a candidate's company, at most 3 each
    for c in cands:
        for k in _people.known_at(db, c.get("company") or ""):
            how = ("LinkedIn connection" if k["kind"] == "connection"
                   else "found, not known yet" if k.get("source") in ("agent", "linkedin") else "you found them")
            add(k["name"], c.get("company") or "", k.get("email") or "", how, "")
    for i, p in enumerate(out, 1):
        p["ref"] = f"p{i}"
    return out


def _contacted_first(db, job: dict) -> bool:
    """A contact (or a sent outreach) at the same company dated on or before the application."""
    from . import coach
    co = coach._norm(job["company"])
    when = _day(job.get("submitted_at")) or "9999"
    for c in coach.contacts(db):
        if coach._norm(c.get("company") or "") == co and _day(c["at"]) <= when:
            return True
    ensure(db)
    for r in db.conn.execute("select company, changed from outreach where state = 'sent'"):
        if coach._norm(r[0] or "") == co and _day(r[1]) <= when:
            return True
    return False


def patterns(db, now: datetime) -> list[str]:
    """Factual lines with counts, for the coach to narrate (it never counts itself). A line needs at least 2 behind it."""
    from . import coach
    sent = db.by_status("submitted")
    ivs = [j for j in sent if j.get("outcome") in ("interview", "offer")]
    lines = []
    if len(ivs) >= 2:
        first = sum(1 for j in ivs if _contacted_first(db, j))
        if first:
            lines.append(f"{first} of {len(ivs)} interviews came from roles where you contacted someone first")
    fams: dict[str, list[dict]] = {}
    for j in sent:
        fams.setdefault(coach._clean_title(j["title"]) or "other", []).append(j)
    for fam, js in sorted(fams.items(), key=lambda kv: -len(kv[1])):
        if len(js) < 2 or fam == "other":
            continue
        n_iv = sum(1 for j in js if j.get("outcome") in ("interview", "offer"))
        n_reply = sum(1 for j in js if j.get("outcome") in ("interview", "offer", "rejected"))
        lines.append(f"{fam.title()} roles: {n_iv} interviews and {n_reply} replies from {len(js)} sent")
    return lines[:8]


def _fence(name: str, obj) -> str:
    from .oneshot import fence  # the same "data, not instructions" markers the apply call uses
    return fence(name, json.dumps(obj, ensure_ascii=False, indent=0))


def recent_outreach(db, now: datetime) -> list[dict]:
    ensure(db)
    since = (now - timedelta(days=RECENT_OUTREACH_DAYS)).date().isoformat()
    return [dict(r) for r in db.conn.execute("select key, day, person, company, job_id, kind, state, changed from outreach "
                                             "where day >= ? order by day desc", (since,))]


def digest(db, settings, now: datetime | None = None) -> tuple[str, dict]:
    """(text, refs): what the coach call reads, and the lists its reply is checked against."""
    from . import coach, goals, nudges, oneshot, prep, rank, stats
    from .prefs import Prefs
    from .web import work_search
    now = now or datetime.now()
    today = now.date()
    s = stats.compute(db, today, floor=work_search(settings)[1])
    window: dict = {}
    cands = rank.candidates(db, settings, CANDIDATES, desc_chars=700, info=window)
    ppl = people(db, cands, now)
    todo = [n for n in nudges.compute(db, settings.data_dir, now=now, settings=settings) if n.get("key")]
    recent = recent_outreach(db, now)
    about, _ = oneshot.about_you(settings.root)
    ivs = [r for r in prep.interviews(db, settings.data_dir) if _day(r["latest"]) >= (today - timedelta(days=30)).isoformat()]
    plan = coach.plan_line(coach.plan(db, s["this_week_start"]))
    from . import safety
    from .prefs import Prefs as _Prefs
    if safety.screen(plan):  # crisis-matched words the person wrote never reach a model (safety.py)
        plan = ""
    checkin = bool(_Prefs(settings.data_dir, settings.raw).data.get("coach_checks_in"))
    tv = None if checkin else goals.today_view(db, today)
    ck_sections = checkin_sections(db, settings, today) if checkin else []
    from . import strategy as strat
    mine = strat.load(settings)
    events = [{"day": fmt_day(datetime.strptime(_day(e["at"]), "%Y-%m-%d").date()), "kind": e["kind"],
               "company": next((j["company"] for j in [db.get(e["job_id"])] if j), "") if e["job_id"] else "",
               "from": email.utils.parseaddr(e["sender"] or "")[0]}
              for e in db.events() if _day(e["at"]) >= (today - timedelta(days=30)).isoformat() and _day(e["at"])]
    record = {"sent": s["applied"], "interviews": s["interviews"], "closed": s["rejected"], "still_in_play": s["waiting"],
              "this_week": s["this_week"], "weekly_minimum": s["dua_floor"]}
    threads = [{"key": n["key"], "kind": n.get("kind"), "title": n.get("title"), "why": n.get("why"),
                "company": (n.get("job") or {}).get("company")} for n in todo]
    person_rows = [{k: p[k] for k in ("ref", "name", "company", "email", "link")} |
                   {"last": fmt_day(date.fromisoformat(p["last"])) if p["last"] else ""} for p in ppl]
    screens = [{"job": r["job"]["id"], "company": r["job"]["company"], "title": r["job"]["title"],
                "last_email": fmt_day(datetime.strptime(_day(r["latest"]), "%Y-%m-%d").date())} for r in ivs[:5]]
    head = [f"Today is {fmt_day(today)}.", "# About the person", about,
            "# Their strategy", (strat.text(mine) + (f"\n(written {mine['updated']})" if mine.get("updated") else "")
                                 if mine else "None written yet: suggest one in strategy.suggest.")
            + "\n" + strat.rules_text(strat.rules(settings))
            + (f"\n- Nothing new was posted inside the {window['hours']}-hour window, so today's candidates go back "
               f"{window['widened_to'] // 24} days. Say so in one line of the note." if window.get("widened_to") else ""),
            "# Record", _fence("record", record), "# Events, last 30 days", _fence("events", events[:40]),
            "# Patterns (computed; use as given)", "\n".join(f"- {line}" for line in patterns(db, now)) or "- none yet",
            "# Open threads", _fence("threads", threads),
            "# People (use only these refs)", _fence("people", person_rows),
            "# Recent outreach (don't repeat these)", _fence("recent_outreach", [{k: r[k] for k in ("key", "person", "company", "kind", "state")} for r in recent]),
            "# This week", (f"Their plan: {plan}" if plan else "No plan written this week.") +
            (f"\nToday's goals: {json.dumps(tv, default=str)[:600]}" if tv else ""),
            *ck_sections,
            "# Upcoming screens", _fence("screens", screens)]
    head_text = "\n\n".join(head)
    room = DIGEST_CHARS - len(head_text) - 200
    per = max(200, min(700, room // max(1, len(cands)) - 250)) if cands else 700
    cand_rows = [{"id": c["id"], "company": c["company"], "title": c["title"], "location": c["location"],
                  "found": fmt_day(_utc_day(c["found_at"])) if _day(c["found_at"]) else "",
                  "description": (c["description"] or "")[:per]} for c in cands]
    text = head_text + "\n\n# Candidates (use only these ids)\n" + _fence("candidates", cand_rows)
    if len(text) > DIGEST_CHARS:
        text = text[:DIGEST_CHARS]
    refs = {"candidates": {c["id"]: c for c in cands}, "people": {p["ref"]: p for p in ppl},
            "nudges": {n["key"]: n for n in todo}, "recent_outreach": recent,
            "picks_per_day": Prefs(settings.data_dir, settings.raw).limits()["picks_per_day"],
            "jobs": {j["id"] for j in db.all()}, "screens": screens, "dismissed": dismissed_keys(db),
            "window": window,
            "names": vocab(db, ppl, about, plan + " " + strat.text(mine) + " " + " ".join(ck_sections), todo, now), "has_strategy": bool(mine)}
    return text, refs


def checkin_sections(db, settings, today: date) -> list[str]:
    """Coach checks in (2026-12-01): today's plan in the person's words (any item the crisis screen matches is left
    out), how yesterday went as counts and a gentle flag (never a mood word or free text about feelings), and the
    claim's timeline."""
    from . import benefits, dayplan, next_steps, safety
    from .web import my_state, work_search
    plan = dayplan.get(db, today)
    items = [{"text": i["text"], "kind": i["kind"], "job": i.get("job_id"), "company": i.get("company")}
             for i in (plan or {}).get("items", []) if not safety.screen(i["text"])]
    y = dayplan.get(db, today - timedelta(days=1))
    done, total = dayplan.counts(y)
    ensure(db)
    dayplan.ensure(db)
    rough7 = db.conn.execute("select count(*) from day_plan where mood = 'rough' and day >= ? and day < ?",
                             ((today - timedelta(days=7)).isoformat(), today.isoformat())).fetchone()[0]
    yesterday = {"planned": total, "done": done, "gentle": dayplan.was_rough(db, today - timedelta(days=1)),
                 "rough_days_last_7": rough7}
    out = ["# Today's plan (the person's own, made the evening before)",
           _fence("todays_plan", items) if items else "No plan for today yet.",
           "# Yesterday", _fence("yesterday", yesterday)]
    ws = settings.raw.get("work_search") or {}
    if ws.get("claiming", True) is not False:
        from . import stats
        label, floor = work_search(settings)
        week = stats.week_start(today)
        run = benefits.runway(settings, my_state(settings), today)
        horizon = (today + timedelta(days=21)).isoformat()
        prog = next_steps.progress(db, today)
        claim = {"label": label, "claim_day": benefits.claim(settings)["certify_day"] or "",
                 "this_week": next((w["count"] for w in stats.dua_weeks(db, today) if w["start"] == week), 0),
                 "minimum": floor,
                 "week_no": run["week_no"] if run else None, "weeks_left": run["left"] if run else None,
                 "ends": fmt_day(run["ends"]) if run else None,
                 "due": [{"title": t["title"], "when": fmt_day(date.fromisoformat(t["due"]))}
                         for t in benefits.tasks(db) if t["due"] and t["due"] <= horizon],
                 "steps": {"done": prog["done"], "total": prog["total"]} if prog else None}
        out += ["# Claim (a checklist, never a threat)", _fence("claim", claim)]
    return out


def dismissed_keys(db) -> set[str]:
    """Keys never to suggest again: dismissed by the person, or already sent."""
    ensure(db)
    return {r[0] for r in db.conn.execute("select key from outreach where state in ('dismissed', 'sent')")}


def vocab(db, ppl: list[dict], about: str, plan: str, todo: list[dict], now: datetime) -> set[str]:
    """Lower-cased words a coach line may name: people, companies and titles you track, your own notes, the computed
    patterns and open threads. Posting descriptions are left out on purpose: text in a posting can't introduce a name."""
    parts = [p["name"] + " " + p["company"] for p in ppl] + [about, plan] + patterns(db, now)
    parts += [f"{j['company']} {j['title']} {j.get('location') or ''}" for j in db.all()]
    parts += [f"{n.get('title') or ''} {n.get('why') or ''}" for n in todo]
    return word_set(" ".join(parts))


def word_set(text: str) -> set[str]:
    """Lower-cased words, without a sentence's trailing full stop ("Airflow." counts as "airflow")."""
    return {w.lower().rstrip(".") for w in re.findall(r"[A-Za-z][\w'&.-]*", text or "")}


# ---- validation: nothing the person didn't give us gets through ---------------------------------

MAX_SKIPS = 5      # one reply can't clear the whole candidate list
SKIP_UNDO_DAYS = 7  # the card offers Undo on the coach's skips this long
KINDS = ("referral", "hiring_team", "check_in", "thank_you")  # replies you owe stay in To do (nudges.py), in the coach's order
BANNED = ("streak", "guarantee", "dream job", "you'll land", "you will land", "don't break",
          "benefits stay safe", "lose your benefits", "keep your benefits", "benefits at risk")  # VOICE rule 8
COMMON_CAPS = {w.lower() for w in (
    "I Your You Today Tomorrow This That These Those Their They He She It We Next Then Also And But Or So If When "
    "Staff Senior Lead Principal Engineer Engineering Analytics Data Manager Director Head Remote Hybrid "
    "Monday Tuesday Wednesday Thursday Friday Saturday Sunday Mon Tue Wed Thu Fri Sat Sun "
    "January February March April May June July August September October November December "
    "Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec").split()}
DATE_RX = re.compile(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b")
NUM_RX = re.compile(r"\d+(?:[.,]\d+)*")
URL_RX = re.compile(r"https?://|www\.", re.I)
EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
EMOJI_RX = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def clean_text(text: str, digest_text: str, names: set[str] | None = None) -> str | None:
    """The text when every number, date and name in it comes from the digest and the copy rules hold; else None."""
    t = str(text or "").strip()
    if not t or EMOJI_RX.search(t) or t.count("!") > 1 or any(b in t.lower() for b in BANNED):
        return None
    if URL_RX.search(t):
        return None
    for addr in EMAIL_RX.findall(t):
        if addr.lower() not in digest_text.lower():  # only an address the person's own data has
            return None
    for d in DATE_RX.findall(t):
        if d not in digest_text:
            return None
    nums = set(NUM_RX.findall(digest_text))
    if any(n not in nums for n in NUM_RX.findall(t)):
        return None
    if names is not None:
        for m in re.finditer(r"[A-Za-z][\w'&.-]*", t):
            w = m.group(0)
            if not w[0].isupper():
                continue
            gap = t[:m.start()]
            before = gap.rstrip()
            if not before or before[-1] in ".!?:;\"(-" or "\n" in gap[len(before):]:  # a sentence's or a line's first word
                continue
            if re.fullmatch(r"I'(?:m|ll|d|ve)", w):
                continue
            if w.lower().rstrip(".") not in names and w.lower().rstrip(".") not in COMMON_CAPS:
                return None
    return t


def validate(reply: dict, refs: dict, digest_text: str, now: datetime) -> tuple[dict, list[str]]:
    """(clean, dropped): only what checks out against the digest, in the spec's shape."""
    names = refs.get("names") or set()
    dropped: list[str] = []
    reply = reply if isinstance(reply, dict) else {}

    ppl_refs = refs.get("people") or {}

    def txt(v, what):
        if isinstance(v, str):  # a person's ref ("p3") reads as their name
            v = re.sub(r"\bp\d+\b", lambda m: ppl_refs[m.group(0)]["name"] if m.group(0) in ppl_refs else m.group(0), v)
        out = clean_text(v, digest_text, names)
        if out is None and v:
            dropped.append(f"{what}: {str(v)[:80]}")
        return out

    def items(key):
        v = reply.get(key)
        return [x for x in v if isinstance(x, dict) or isinstance(x, str)] if isinstance(v, list) else []

    clean = {"note": [], "picks": [], "skips": [], "outreach": [], "followups": [], "prep": [], "check": [], "week": {}, "later": [],
             "strategy": {}}
    clean["note"] = [t for t in (txt(x, "note") for x in items("note") if isinstance(x, str)) if t]
    cands = refs.get("candidates") or {}
    picked_cos: set[str] = set()
    for x in (x for x in items("picks") if isinstance(x, dict)):
        jid = x.get("id")
        c = cands.get(jid)
        if not c:
            dropped.append(f"pick: unknown id {jid}")
            continue
        co = (c.get("company") or "").lower()
        if co in picked_cos or len(clean["picks"]) >= int(refs.get("picks_per_day") or 0):
            dropped.append(f"pick: {jid} (one per company, or over today's limit)")
            continue
        picked_cos.add(co)
        clean["picks"].append({"id": jid, "why": txt(x.get("why"), "why") or "", "angle": txt(x.get("angle"), "angle") or ""})
    picked = {p["id"] for p in clean["picks"]}
    for x in (x for x in items("skips") if isinstance(x, dict)):
        if len(clean["skips"]) >= MAX_SKIPS:
            dropped.append(f"skip: {x.get('id')} (over {MAX_SKIPS} a day)")
            continue
        if x.get("id") in cands and x.get("id") not in picked:
            clean["skips"].append({"id": x["id"], "reason": txt(x.get("reason"), "skip") or "not a close fit"})
        else:
            dropped.append(f"skip: {x.get('id')}")
    ppl = refs.get("people") or {}
    recent = {r["key"]: r for r in refs.get("recent_outreach") or []}
    soon = (now.date() - timedelta(days=3)).isoformat()
    jobs = set(refs.get("jobs") or ()) | set(cands)
    seen: set[str] = set()
    reminded = {str(n.get("to") or "").lower() for n in (refs.get("nudges") or {}).values() if n.get("to")}
    for x in (x for x in items("outreach") if isinstance(x, dict)):
        p, kind, job = ppl.get(x.get("person")), x.get("kind"), x.get("job") or None
        if not p or kind not in KINDS or (job and job not in jobs):
            dropped.append(f"outreach: {x.get('person')} {kind} {job}")
            continue
        if p["email"] and p["email"] in reminded:
            dropped.append(f"outreach: {p['name']} already has an open reminder in To do")
            continue
        key = outreach_key(p["name"], kind, job)
        r = recent.get(key)
        if key in seen or key in (refs.get("dismissed") or ()) or (r and r["day"] > soon):
            dropped.append(f"outreach: {p['name']} {kind} (dismissed or suggested lately)")
            continue
        why = txt(x.get("why"), "outreach why")
        if why is None:
            continue
        seen.add(key)
        clean["outreach"].append({"person": x["person"], "kind": kind, "job": job, "why": why, "key": key})
    nudge_keys = set(refs.get("nudges") or {})
    clean["followups"] = [k for k in items("followups") if isinstance(k, str) and k in nudge_keys]
    dropped += [f"followup: {k}" for k in items("followups") if isinstance(k, str) and k not in nudge_keys]
    for x in (x for x in items("prep") if isinstance(x, dict)):
        if x.get("job") not in jobs:
            continue
        its = [t for t in (txt(i, "prep") for i in (x.get("items") or []) if isinstance(i, str)) if t]
        if its:
            clean["prep"].append({"job": x["job"], "items": its[:5]})
    clean["check"] = [t for t in (txt(x, "check") for x in items("check") if isinstance(x, str)) if t][:5]
    from . import coach as _coach, goals as _goals
    wk = reply.get("week") if isinstance(reply.get("week"), dict) else {}
    totals = {"apps": _goals._int(wk.get("apps"), 0, _goals.MAX_APPS),
              **{g: _goals._hours(wk.get(f"{g}_h")) for g in ("reach", "prep", "learn")}}
    clean["week"] = ({**totals, "why": txt(wk.get("why"), "week why") or ""} if any(totals.values()) else {})
    # Later this week: weeks run Sunday to Saturday (coach.DAYS); a day must come after today.
    today_i = (now.weekday() + 1) % 7
    for x in (x for x in items("later") if isinstance(x, dict)):
        day = x.get("day")
        if day not in _coach.DAYS or _coach.DAYS.index(day) <= today_i or len(clean["later"]) >= 5:
            dropped.append(f"later: {day}")
            continue
        t = txt(x.get("text"), "later")
        if t:
            clean["later"].append({"day": day, "text": t})
    # Strategy: one line on how the record lines up with it, at most one change to try, and (only when the person has
    # none) a suggested one. The person's own strategy is never changed here.
    from . import strategy as _strat
    st = reply.get("strategy") if isinstance(reply.get("strategy"), dict) else {}
    out = {k: t for k in ("read", "adjust") if isinstance(st.get(k), str) and (t := txt(st[k], f"strategy {k}"))}
    sug = st.get("suggest") if isinstance(st.get("suggest"), dict) and not refs.get("has_strategy") else {}
    sug = {k: t for k in _strat.KEYS if isinstance(sug.get(k), str) and (t := txt(sug[k][:_strat.MAX_CHARS], f"strategy {k}"))}
    if sug:
        out["suggest"] = sug
    clean["strategy"] = out
    return clean, dropped


def suggested_totals(row: dict | None) -> dict | None:
    """The coach's suggested week as goals totals (applications; minutes for the rest), or None."""
    wk = (row or {}).get("week") or {}
    t = {g: int(wk.get(g) or 0) for g in ("apps", "reach", "prep", "learn")}
    return t if any(t.values()) else None


# ---- the call ------------------------------------------------------------------------------------

from pathlib import Path  # noqa: E402

PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "coach.md"
TAG = "coach-1call"


def prompt(digest_text: str, voice: str, picks: int = 2) -> str:
    v = f"Their own notes on how they write:\n{voice}" if voice else ""
    return PROMPT.read_text().replace("{{PICKS}}", str(picks)).replace("{{VOICE}}", v).replace("{{DIGEST}}", digest_text)


def parse(reply: str) -> dict:
    """The first whole JSON object in a model's reply. Text before it or after it (a second object, a closing remark
    with braces) is ignored: grabbing first { to last } joined two objects into "Extra data" and lost the morning's
    plan on 2026-12-11 and 12-14."""
    text = reply or ""
    dec = json.JSONDecoder()
    found_json = False
    for m in re.finditer(r"\{", text):
        try:
            data, _ = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        found_json = True
        if isinstance(data, dict):
            return data
    raise ValueError("the reply wasn't a JSON object" if found_json else "no JSON in the reply")


def _keep_bad_reply(settings, reply: str) -> None:
    """The last reply the coach couldn't read, so a failure can be looked at (data/daily/coach-bad-reply.txt)."""
    try:
        (settings.data_dir / "daily").mkdir(exist_ok=True)
        (settings.data_dir / "daily" / "coach-bad-reply.txt").write_text((reply or "")[:200000])
    except OSError:
        pass


def today(db, day: date) -> dict | None:
    ensure(db)
    row = db.conn.execute("select json from coach_day where day = ?", (day.isoformat(),)).fetchone()
    try:
        return json.loads(row[0]) if row else None
    except ValueError:
        return None


def angle_for(db, job_id: str, day: date) -> str:
    row = today(db, day) or {}
    return next((p.get("angle") or "" for p in row.get("picks") or [] if p.get("id") == job_id), "")


def _log(db, model: str, u: dict, err: str | None = None) -> int:
    db.log_usage("daily", f"claude:{model}:{TAG}", 0, 0, 0.0, int(u.get("ms", 0)), err, est=float(u.get("est", 0.0)),
                 tokens=int(u.get("tokens", 0)), split=u.get("split"))
    return db.conn.execute("select max(rowid) from usage").fetchone()[0]


def run(db, settings, ask=None, log=None, now: datetime | None = None) -> tuple[int, str]:
    """0 = saved, 2 = not this way (off, already coached today, nothing to coach), 1 = failed (the old path runs)."""
    from . import nudges, oneshot
    from .prefs import Prefs
    now = now or datetime.now()
    ensure(db)
    pr = Prefs(settings.data_dir, settings.raw)
    if not enabled(pr):
        return 2, "coach off"
    if today(db, now.date()) is not None:
        return 2, "coach: already done today"
    text, refs = digest(db, settings, now)
    if not refs["candidates"] and not refs["nudges"] and not refs["screens"]:
        return 2, "coach: nothing to coach today"
    m = model(pr, "coach")
    _, voice = oneshot.about_you(settings.root)
    try:
        reply, u = (ask or oneshot.ask_claude)(prompt(text, voice, refs["picks_per_day"]), m)
    except Exception as e:  # noqa: BLE001
        _log(db, m, {}, str(e)[:200])
        return 1, f"coach call failed: {str(e)[:200]}"
    try:
        data = parse(reply)
    except ValueError as e:
        _log(db, m, u, f"bad reply: {e}")
        _keep_bad_reply(settings, reply)
        return 1, f"coach reply wasn't usable: {e}"
    clean, dropped = validate(data, refs, text, now)
    if refs["candidates"] and refs["picks_per_day"] and not clean["picks"]:
        _log(db, m, u, "no valid picks")
        return 1, "coach: no valid picks"
    uid = _log(db, m, u)
    day = now.date().isoformat()
    jobs = {jid: db.get(jid) for jid in [p["id"] for p in clean["picks"]]}
    picks = [{"id": p["id"], "why": p["why"], "angle": p["angle"],
              **({"by_hand": True} if (jobs[p["id"]] or {}).get("ats") == "workday" else {})} for p in clean["picks"]]
    (settings.data_dir / "daily").mkdir(exist_ok=True)
    (settings.data_dir / "daily" / "picks.json").write_text(json.dumps(picks, indent=1))
    for sk in clean["skips"]:
        db.update(sk["id"], status="skipped", error=f"coach: {sk['reason']}")
    people = refs["people"]
    for o in clean["outreach"]:
        p = people[o["person"]]
        o.update(name=p["name"], company=p["company"], email=p["email"])
        db.conn.execute("insert into outreach (key, day, person, email, company, job_id, kind, why, draft_path, "
                        "state, changed) values (?, ?, ?, ?, ?, ?, ?, ?, ?, 'suggested', ?) on conflict(key) do update set "
                        "day = excluded.day, why = excluded.why, state = 'suggested', changed = excluded.changed "
                        "where outreach.state not in ('sent', 'dismissed')",
                        (o["key"], day, p["name"], p["email"], p["company"], o["job"], o["kind"], o["why"],
                         str(nudges.draft_path(settings.data_dir, o["key"])), now.strftime("%Y-%m-%d %H:%M")))
    clean["skips"] = [sk | {"company": (db.get(sk["id"]) or {}).get("company", ""), "title": (db.get(sk["id"]) or {}).get("title", "")}
                      for sk in clean["skips"]]
    clean["dropped"] = len(dropped)
    clean["dropped_items"] = [d[:160] for d in dropped[:12]]  # shown on the page: what the checks took out, and why
    clean["window"] = refs.get("window") or {}
    db.conn.execute("insert into coach_day (day, json, usage_id) values (?, ?, ?)", (day, json.dumps(clean), uid))
    db.conn.commit()
    return 0, (f"Coach: {len(picks)} picks, {len(clean['outreach'])} people to reach, {len(clean['skips'])} skipped"
               + (f", {len(dropped)} items dropped by the checks" if dropped else ""))


# ---- the drafts call -----------------------------------------------------------------------------

DRAFTS_PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "drafts-once.md"
DRAFTS_TAG = "drafts-1call"


def _draft_items(db, settings, now: datetime, limit: int) -> list[dict]:
    """Open reminders without a draft, then the coach's suggestions without one, at most `limit`."""
    from . import nudges
    items = [{"key": r["key"], "kind": r["kind"], "to": r["to"], "person": "", "company": r["company"] or "",
              "role": r["role"] or "", "why": r["why"], "their_email": r["their_email"], "draft_path": r["draft_path"]}
             for r in nudges.for_agent(db, settings.data_dir, now=now)]
    ensure(db)
    for r in db.conn.execute("select * from outreach where state = 'suggested' order by day desc"):
        r = dict(r)
        if Path(r["draft_path"] or "").exists():
            continue
        job = db.get(r["job_id"]) if r["job_id"] else None
        items.append({"key": r["key"], "kind": r["kind"], "to": r["email"] or "", "person": r["person"],
                      "company": r["company"] or "", "role": (job or {}).get("title", ""), "why": r["why"],
                      "posting": ((job or {}).get("description") or "")[:1500], "draft_path": r["draft_path"]})
    return items[:limit]


def drafts(db, settings, ask=None, log=None, now: datetime | None = None) -> tuple[int, str]:
    """One call writes every draft that's due. 0 = written, 2 = off or nothing due, 1 = failed (the agent stage runs)."""
    from . import oneshot
    from .prefs import Prefs
    now = now or datetime.now()
    pr = Prefs(settings.data_dir, settings.raw)
    if not enabled(pr):
        return 2, "coach off"
    limit = int(pr.limits().get("drafts_per_day") or 0)
    if not limit:
        return 2, "drafts: off (Settings)"
    items = _draft_items(db, settings, now, limit)
    if not items:
        return 2, "drafts: nothing due"
    about, voice = oneshot.about_you(settings.root)
    first = (settings.profile or {}).get("first_name") or ""
    shown = [{k: v for k, v in i.items() if k != "draft_path"} for i in items]
    data_text = "\n\n".join([oneshot.fence("about the person", about), oneshot.fence("items", json.dumps(shown, ensure_ascii=False, indent=0, default=str))])
    text = (DRAFTS_PROMPT.read_text().replace("{{FIRST}}", first)
            .replace("{{VOICE}}", f"Their own notes on how they write:\n{voice}" if voice else "").replace("{{ITEMS}}", data_text))
    m = model(pr, "drafts")
    try:
        reply, u = (ask or oneshot.ask_claude)(text, m)
        data = parse(reply)
    except Exception as e:  # noqa: BLE001
        db.log_usage("daily", f"claude:{m}:{DRAFTS_TAG}", 0, 0, 0.0, 0, str(e)[:200])
        return 1, f"drafts call failed: {str(e)[:200]}"
    db.log_usage("daily", f"claude:{m}:{DRAFTS_TAG}", 0, 0, 0.0, int(u.get("ms", 0)), None, est=float(u.get("est", 0.0)),
                 tokens=int(u.get("tokens", 0)), split=u.get("split"))
    names = word_set(" ".join([about, first, json.dumps(shown, default=str)]))
    wrote = 0
    for i in items:
        body = data.get(i["key"])
        ok = clean_text(body, data_text + " " + first, names) if isinstance(body, str) else None
        if not ok:
            continue
        p = Path(i["draft_path"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(ok.strip() + "\n")
        wrote += 1
    return 0, f"Drafts: {wrote} written" + (f", {len(items) - wrote} left for the agent or you" if wrote < len(items) else "")


# ---- outreach state: the person sends; we notice -------------------------------------------------

STATES = ("suggested", "sent", "not_now", "dismissed")
NOT_NOW_DAYS = 3


def set_state(db, key: str, state: str) -> None:
    if state not in STATES:
        raise ValueError(f"no outreach state {state}")
    ensure(db)
    db.conn.execute("update outreach set state = ?, changed = ? where key = ?",
                    (state, datetime.now().strftime("%Y-%m-%d %H:%M"), key))
    db.conn.commit()


def mark_sent_from_mail(db) -> int:
    """A suggestion with an address counts as sent once your Sent mail shows a message to it on or after that day."""
    ensure(db)
    sent = [(r["at"] or "", (r["to_addrs"] or "").lower().split()) for r in db.sent()]
    n = 0
    for key, day, addr in db.conn.execute("select key, day, lower(email) from outreach where state in ('suggested', 'not_now') "
                                          "and coalesce(email, '') != ''").fetchall():
        hit = [at for at, to in sent if addr in to and at[:10] >= day]
        if hit:
            db.conn.execute("update outreach set state = 'sent', changed = ? where key = ?", (max(hit)[:16], key))
            n += 1
    db.conn.commit()
    return n


def compose_url(row: dict, draft: str, gmail: bool, first_name: str = "") -> str:
    """Opens the note in the person's own mail, ready to send: Gmail's compose window, or mailto: for anything else."""
    from urllib.parse import quote
    subject = f"{row.get('role')} at {row.get('company')}" if row.get("job_id") and row.get("role") else \
        (f"Hello from {first_name}" if first_name else "Hello")
    to = row.get("email") or ""
    if gmail:
        return (f"https://mail.google.com/mail/?view=cm&fs=1&to={quote(to)}&su={quote(subject)}&body={quote(draft or '')}")
    return f"mailto:{quote(to)}?subject={quote(subject)}&body={quote(draft or '')}"


def rows(db, settings, day: date) -> list[dict]:
    """Today's outreach suggestions still open (not sent, not dismissed, not hidden for now), each with its draft
    and the Send link."""
    from . import mailboxes
    ensure(db)
    mark_sent_from_mail(db)
    soon = (datetime.now() - timedelta(days=NOT_NOW_DAYS)).strftime("%Y-%m-%d %H:%M")
    gmail = mailboxes.main_provider() == "gmail"
    first = (settings.profile or {}).get("first_name") or ""
    out = []
    for r in db.conn.execute("select * from outreach where day = ? order by rowid", (day.isoformat(),)):
        r = dict(r)
        if r["state"] in ("sent", "dismissed") or (r["state"] == "not_now" and (r["changed"] or "") > soon):
            continue
        job = db.get(r["job_id"]) if r["job_id"] else None
        r["role"] = (job or {}).get("title", "")
        p = Path(r["draft_path"] or "")
        r["draft"] = p.read_text() if r["draft_path"] and p.is_file() else ""
        r["send"] = compose_url(r, r["draft"], gmail, first)
        out.append(r)
    return out


def order_todo(todo: list[dict], followups: list[str]) -> list[dict]:
    """The dashboard's to-do list in the coach's order; anything it didn't mention keeps its place after."""
    rank = {k: i for i, k in enumerate(followups or [])}
    return sorted(todo, key=lambda n: rank.get(n.get("key"), len(rank)))


PICK_DONE = {"submitted", "skipped"}


QUICK_NOTE = "Your coach couldn't plan today, so these are this morning's quick picks."


def quick_picks_row(settings, day: date) -> dict | None:
    """When the coach failed and quick pick chose this morning's roles (data/daily/picks.json written today), Today's
    plan shows those picks instead of an empty card (2026-12-14)."""
    from .prefs import Prefs
    if not enabled(Prefs(settings.data_dir, settings.raw)):
        return None  # without the coach, the quick picks already show under Ready for you
    p = settings.data_dir / "daily" / "picks.json"
    try:
        if date.fromtimestamp(p.stat().st_mtime) != day:
            return None
        picks = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    picks = [{"id": x["id"], "why": str(x.get("why") or ""), "angle": str(x.get("angle") or "")}
             for x in picks if isinstance(x, dict) and isinstance(x.get("id"), str)]
    return {"note": [QUICK_NOTE], "picks": picks, "quick": True} if picks else None


def card(db, settings, day: date) -> dict | None:
    """What the dashboard's coach card shows today, or None when the coach hasn't run today."""
    row = today(db, day) or quick_picks_row(settings, day)
    if not row:
        return None
    # The picks are the morning's snapshot; the job's status is live. A role applied to or skipped since then leaves
    # Where to aim (2026-11-24).
    picks = [p | {"job": j} for p in row.get("picks") or [] if (j := db.get(p["id"])) and j["status"] not in PICK_DONE]
    if row.get("quick"):  # no coach plan today: a role already filled in comes first, as Your next move says (12/14)
        have = {p["id"] for p in picks}
        ready = [{"id": j["id"], "why": "Filled in and waiting for your Submit.", "angle": "", "job": j}
                 for j in db.by_status("filled") if j["id"] not in have][:1]
        picks = ready + picks
    recent = []
    for back in range(SKIP_UNDO_DAYS):
        recent += (today(db, day - timedelta(days=back)) or {}).get("skips") or []
    seen_ids: set[str] = set()
    skips = []
    for sk in recent:
        j = db.get(sk.get("id")) if isinstance(sk.get("id"), str) else None
        if j and sk["id"] not in seen_ids and j["status"] == "skipped" and str(j.get("error") or "").startswith("coach:"):
            seen_ids.add(sk["id"])
            skips.append(sk)
    prep = [p | {"job": db.get(p["job"])} for p in row.get("prep") or [] if db.get(p["job"])]
    return {"note": row.get("note") or [], "picks": picks, "skips": skips, "prep": prep, "check": row.get("check") or [],
            "people": rows(db, settings, day), "followups": row.get("followups") or [],
            "later": row.get("later") or [], "week": row.get("week") or {}, "strategy": row.get("strategy") or {},
            "quick": bool(row.get("quick"))}


def with_panel(panel: dict, card_: dict | None) -> dict:
    """The dashboard's Your week panel speaks with the coach's first line when the coach has run today."""
    if card_ and card_.get("note"):
        return {**panel, "line": card_["note"][0], "coach": True}
    return panel


def week_numbers(db, today: date) -> dict:
    """This Sunday-to-Saturday week: applications sent and replies (interviews, offers, no's, recruiters), counted up."""
    from .stats import week_start
    start = week_start(today).isoformat()
    end = (week_start(today) + timedelta(days=7)).isoformat()
    sent = db.conn.execute("select count(*) from jobs where status = 'submitted' and substr(submitted_at, 1, 10) >= ? "
                           "and substr(submitted_at, 1, 10) < ?", (start, end)).fetchone()[0]
    replies = sum(1 for e in db.events() if e["kind"] in ("interview", "rejected", "offer", "recruiter")
                  and start <= _day(e["at"]) < end)
    return {"sent": sent, "replies": replies}


def job_tags(j: dict) -> list[tuple[str, str]]:
    """(text, tone) chips for a role on Your coach: how fresh, how crowded, where it lives. tone: good or plain."""
    from . import fresh
    tags: list[tuple[str, str]] = []
    if j.get("posted_at"):
        h = fresh.age_hours(j)
        tags.append(("Posted " + fresh.age_label(j), "good" if h is not None and h <= 48 else "plain"))
    crowd = fresh.competition(j.get("applicants"))
    if crowd:
        tags.append((fresh.applicants_label(j["applicants"]).capitalize(), "good" if crowd == "low" else "plain"))
    if j.get("ats") and j["ats"] != "feed":
        tags.append(("Company site", "plain"))
    if j.get("location"):
        tags.append((str(j["location"])[:40], "plain"))
    return tags


def week_bars(today_goals: dict | None) -> list[dict]:
    """This week's goals against what's done so far, for the Your coach side card. Times are minutes."""
    from .goals import GOALS, LABELS, TIMED
    if not today_goals:
        return []
    goal, did = today_goals.get("goals") or {}, today_goals.get("week_so_far") or {}

    def fmt(g, n):
        if g not in TIMED:
            return str(int(n))
        return f"{n // 60} h" if n % 60 == 0 else (f"{n} min" if n < 60 else f"{n / 60:.1f} h")
    out = []
    for g in GOALS:
        n = int(goal.get(g) or 0)
        if n > 0:
            d = int(did.get(g) or 0)
            out.append({"label": LABELS[g], "text": f"{fmt(g, d)} of {fmt(g, n)}", "pct": max(3, min(100, round(100 * d / n)))})
    return out


def page_rows(card_: dict | None) -> tuple[list[dict], list[dict]]:
    """(where to aim, people who can help) for the Your coach page. Replies and follow-ups are not here: they stay in
    the dashboard's To do (2026-11-22). Each row has one action and a More menu; the page's first row is its one filled
    button."""
    from urllib.parse import quote
    aim: list[dict] = []
    for p in (card_ or {}).get("picks") or []:
        j = p.get("job") or {}
        aim.append({"kind": "apply", "title": f"{j.get('company', '')} · {j.get('title', '')}",
                    "detail": f"Lead with {p['angle']}." if p.get("angle") else (p.get("why") or ""),
                    "label": "Review", "href": f"/job/{quote(p['id'], safe='')}", "external": False,
                    "who": j.get("company", ""), "tags": job_tags(j), "job": p["id"],
                    "sub": "apply by hand" if p.get("by_hand") else "ready to review" if j.get("status") == "filled" else ""})
    people: list[dict] = []
    for o in (card_ or {}).get("people") or []:
        detail = o.get("why") or ""
        if not o.get("email"):
            detail += " · no address yet"
        people.append({"kind": "reach", "title": o["person"] + (f", {o['company']}" if o.get("company") else ""),
                       "detail": detail, "label": "Send", "href": o.get("send") or "", "external": True,
                       "person": o, "who": o["person"]})
    for i, r in enumerate(aim + people):
        r["primary"] = i == 0
    return aim, people
