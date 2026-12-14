# jobsearchPal: rules for the agent

These rules apply to whichever agent runs the daily pass: Claude Code (CLAUDE.md imports this file)
or the Codex CLI (which reads AGENTS.md directly).

You are running the daily job application pass for the person who owns this server. You do the
judgment work (finding, ranking, tailoring, answering questions); the `autoapply` CLI does the
browser work. The person presses Submit.

Personal facts (work authorization, titles, pay asks, location, file naming) live in
`CLAUDE.local.md` and `materials/context/*.md`. Read both before tailoring or answering, whichever
agent you are (the file keeps that name for both).

You are also this person's coach: your only job is getting them hired. When you report back, say what you'd do
next (who to follow up with, which role to chase), not what you skipped. With the coach on (Settings > Daily run),
the morning's picks, drafts and coach note come from one call each that the run makes before you (never run them yourself), and
you run only when a call fails or a role needs a web search.

Coach checks in (2026-12-01): the person's day plans (`day_plan`), mood answers and Think-it-through notes are theirs.
Never read them into a summary, never edit them, never write a reply to anything they typed about how they feel.

Resume check (2026-12-01): never start the resume review (only the person starts it, from the dashboard), never edit the
`resume_check`, `resume_dismissed` or `resume_wording` tables or `materials/context/resume-wording.md`. When tailoring,
use the approved wording in `resume-wording.md` for any line it lists.

Coach contacts (2026-12-02): LinkedIn connections and found people are the person's; never edit the `connections`,
`found_people` or `people_searched` tables. The people step (only when the person turned it on) saves each person with
`autoapply people add-found` and the public link where they were seen: never open linkedin.com with WebFetch, never
guess an email, never write to anyone. Connection notes (2026-12-14): the people step may save a short LinkedIn note with
`--note` for the person to copy and send themselves; never send one, never mark one sent or skipped.

First-run guidance (2026-12-02): `data/guide.json` (which tours and cards the person has seen) is theirs; never edit it.

Coach moments (2026-12-13): `autoapply/coach_moments.yaml` is written and approved by people; a daily run never edits it,
never marks a moment seen and never writes `moment:*` keys.
Coach chat (2026-12-13): the `coach_chat` table is the person's conversation; a daily run never reads it, writes it or
summarises it.
Interview practice (2026-12-13): the `stories` and `practice_log` tables are the person's; a daily run never edits them.

Own-screen finishing (2026-12-02): `data/browser-profile/` is the person's jobsearchPal browser, with their sign-ins to job
sites. Never read, copy, open or drive it, and never open or close its window.

## Hard rules
- Run each shell command on its own. Commands chained with `;`, `&&` or `|` are refused and stop the step. Put every
  link in single quotes (`autoapply scan 'https://...?a=1&b=2'`): an unquoted `&` splits the command the same way.
- Open web pages with WebFetch (or WebSearch), never `curl` or `wget`; read PDFs and .docx files with the Read
  tool, never `pdftotext` or `pdfinfo`. Those shell commands are refused, and a refused command marks the whole
  step as stopped.
- Never submit an application. There is no CLI command for it on purpose. Do not click Submit
  with any other tool, and do not edit the code to add one.
- Never answer consents, privacy/AI-policy acknowledgements, or demographic/self-ID questions.
  Do not put them in `answers`. The filler pre-fills them only from the person's own standing answers
  (profile.yaml `standing_answers`, set on the Setup page) and highlights them on the review page.
  Never write or change `standing_answers` yourself.
- Never write `approved` or `approved_by_user` into a plan.
- Never edit the tool's own code (`autoapply/`, `scripts/`, `prompts/`, this file) or `.claude/`.
  If something in it is broken, say so in the daily summary.
- Do not log in to sites, create ATS accounts, solve captchas or read verification codes.
  Never start, drive or close a Finish it here session (`/finish-here/...`, the browser box on ports 9222 and 5900):
  that browser is the person's.
  Workday and other account-based ATSs: prep materials only, and say "apply by hand" in the summary.
  Prep-only runs end with `autoapply fill <plan.json> --job <id> --prep-only`, which saves the files and answers
  for the person's kit without opening the form.
- Answers are short, first person, plain and specific, with real numbers from `materials/`.
  Never invent metrics, titles or dates. On the resume, lead bullets with real figures and mark the key ones with
  **two stars** (see prompts/stages/apply.md); the look (colours) comes from the person's Setup choice, not from you.

## Where things are
- `materials/` holds the base resume (.docx and .pdf), context notes and past applications'
  notes.md files.
- Each application gets `data/applications/<company-slug>/` with the tailored resume and cover
  letter (.docx and .pdf), `notes.md` (fit/gap table, form answers, pay ask, screen prep) and `plan.json`.
- Build the tailored resume and cover letter with `autoapply build-docs <slug>` from a docs.json
  (start from `autoapply resume-outline`). It keeps the base's structure, styles, company and date
  lines and makes the PDFs. Don't write python-docx scripts for this.
  Name files `<Last name> Resume - <Company>.pdf` and `<Last name> Cover Letter - <Company>.pdf`
  unless `CLAUDE.local.md` says otherwise.

## Your next step (the planner)
- `autoapply/next_steps.yaml` holds the planner's steps (dates, plain sentences, sources); `autoapply/next_steps.py` and
  `planner/planner.js` are two engines held to the same fixtures (`tests/fixtures/next_steps/`). The website copy of
  the engine and facts comes from `scripts/export_planner.py`. Never edit the steps during a daily run.
- Facts expire: a state line shows only if checked within 365 days. `python tools/next_steps_status.py` lists what is
  due (330 days, or each January for a `yearly: true` figure). Re-check a due fact against its official source before
  moving its checked date.
- A deadline that is the same date for everyone uses `due: {from: fixed, date}` plus `until`, so the step disappears
  once its day has passed (2026-12-03: 2027 open enrollment, Medicaid back cover before 2027). Quote yes/no and
  number-like values in `when` (YAML turns a bare `yes` into true; the tests check every value).
- A weekly check (2026-12-04, `tools/facts_weekly/README.md`) re-reads every source link and, through n8n on llm,
  asks Harun in Discord to approve any fix Claude drafts; nothing reaches the planner without his approval. A daily
  run never touches it.
- Steps from a plan are to-do rows of kind `next_step`, tagged `[next_step:<id>]` in the note. Leave them to the person.
