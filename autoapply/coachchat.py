"""Chat with your coach (2026-12-13): an option the person turns on, on their own model (Claude or OpenAI subscription,
OpenRouter, Ollama), inside their monthly budget. Off by default and always off on the public demo.

What the model sees is built here and nowhere else: this week's counts and plan, the work-search week and the state's
rule, the next dated steps, interviews (company and date) and the person's own strategy lines. Never day plans, mood
answers, Think-it-through notes, contact notes, email bodies or resume files (AGENTS.md: those are the person's).
Crisis words never reach a model: safety.screen() runs first and the fixed crisis card answers.
Design: monorepo docs/superpowers/specs/2026-12-13-jobsearchpal-coach-mentor-design.md, section 6."""
from __future__ import annotations

from datetime import date


def context(db, settings, today: date) -> str:
    """The plain-text summary a chat model may see. Read only."""
    from . import benefits, coach, coachday, dayplan, goals, prep, strategy
    from .stats import week_start
    week = week_start(today)
    nums = coachday.week_numbers(db, today)
    lines = [f"Today is {today:%A, %B} {today.day}, {today.year}.",
             f"This week (from {week:%b} {week.day}): {nums['sent']} applications sent, {nums['replies']} replies."]
    plan = coach.plan(db, week)
    wg = goals.week_goals(plan)
    if wg:
        lines.append(f"Their plan for the week: {goals.summary(wg)}.")
    ws = dayplan.dua_week(db, settings, today)
    if ws and ws.get("floor"):
        lines.append(f"Unemployment work search ({ws['label']}): {ws['done']} of {ws['floor']} activities this week, "
                     f"{ws['left']} more needed by Saturday." + (f" Claim day: {ws['claim_day']}." if ws["claim_day"] else ""))
        if ws.get("rule"):
            lines.append(f"{ws['rule']['name']}'s rule: {ws['rule']['rule']}.")
    steps = [t for t in benefits.tasks(db) if t.get("due")][:5]
    if steps:
        lines.append("Next dated steps: " + "; ".join(f"{t['title']} ({str(t['due'])[:10]})" for t in steps) + ".")
    ivs = prep.interviews(db, settings.data_dir)[:5]
    if ivs:
        lines.append("Interviews: " + "; ".join(f"{r['job']['company']} ({str(r['latest'])[:10]})" for r in ivs) + ".")
    st = strategy.text(strategy.load(settings))
    if st:
        lines.append("Their own strategy: " + " ".join(st.split())[:600])
    return "\n".join(lines)


def enabled(prefs_data: dict) -> bool:
    """The person turned chat on, and this isn't the public demo."""
    from . import demo
    return bool(prefs_data.get("coach_chat")) and not demo.ON
