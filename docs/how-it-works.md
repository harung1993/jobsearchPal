# How it works

What happens each morning, where roles come from, and how replies, interviews and follow-ups are handled.

```
6:30am weekdays (cron or the Docker scheduler) ─► scripts/daily.sh, in short steps:
  no AI:     autoapply sync-email (a small model sorts the emails) · autoapply find (boards, job sites)
  the coach (Settings > Daily run), one call each, checked against your data:
    ├─ autoapply drafts-once   follow-ups and outreach ─► drafted notes you send yourself
    └─ autoapply coach         your record + patterns + people + candidates ─► note, picks, skips, people to reach
  light model, one fresh session each (prompts/stages/), when the coach is off or a call fails:
    ├─ prep      interviews ─► prep pack: reported questions with sources, your stories
    ├─ drafts    follow-up reminders ─► drafted replies
    └─ rank      autoapply candidates (pre-ranked in Python) + alert emails ─► today's picks
  main model, one fresh session per pick:
    └─ apply     tailor resume + cover letter ─► autoapply scan ─► plan.json ─► autoapply fill (stops before Submit)
  ─► autoapply brief --send      morning email: what's ready, new replies, where everything stands
you ─► dashboard ─► check answers, decide consents ─► Submit
   or: autoapply-finish <job> on your laptop ─► a real Chrome window, filled in, you submit
```

## A morning, step by step

0. **Your resume, once.** If a resume you uploaded is still waiting to be put in the tailoring format (see
   [Your resume](setup.md#your-resume)), that happens first.

1. **Email first.** New mail from application systems and recruiters is gathered over read-only
   IMAP. Keyword rules only pick the candidates. A model then reads each one and files it as a
   confirmation, interview, rejection, offer, recruiter contact or not job-related, and matches it to
   the application it's about (see [Email sorting](#email-sorting)).
2. **Interview prep and follow-ups.** Any application with a new interview email gets a prep pack, and
   each [follow-up reminder](#follow-up-reminders) gets a drafted reply (see [Interview prep](#interview-prep)).
3. **Find roles** from the sources below. Anything already tracked or applied to is skipped.
4. **Coach, rank and pick.** With the coach on, one call reads your whole search and writes a short note
   (what's working, the next thing), picks the best one or two with what each letter should lead with, skips the
   clear misses with a reason (undo on the dashboard) and suggests people to reach, from your contacts, people who
   wrote to you, names in a posting, and your LinkedIn connections and people you found at a candidate's company (at
   most three a company; `autoapply/people.py`). Python checks every id, name, number and date against your data first. With
   it off, or if the call fails, the rank session does this step as before (the Stats page shows why roles were skipped).
5. **Tailor** a resume and cover letter from your base resume and `CLAUDE.local.md`, plus a
   `notes.md` with the fit/gap table, form answers and pay ask. Letters follow **How your letters sound**
   (Settings, then Letters): tone, how a letter opens, length, words to never use, your own notes and letters you
   liked, each choice shown with a sample line first. It's saved to `materials/context/voice.md`.
6. **Check the real form.** Playwright reads every question and works out each answer (`autoapply fill --check`),
   without typing anything, so the checks before sending can run. Consent and self-ID questions get only your own
   standing answers, highlighted for you to check. The form itself is filled once, when you open it (step 8).
7. **Brief.** One email (sent to yourself over Gmail SMTP) with what's ready, interview prep
   packs, new replies, your work-search count for the week, and the status of every application.
8. **You decide.** Open the dashboard, read the answers, and press **Open it ready to send**: the form fills in the
   browser on your server while you watch. Answer any captcha; if the site emails a code, it shows beside the form
   (read from your inbox only while the form is open, never stored) with **Put it in the form**. Press Submit on the
   site; jobsearchPal sees the confirmation page and logs it. Without the server browser, the old Submit button and
   the laptop command (`autoapply-finish`) still work.

## An evening, step by step (Coach checks in)

Only when **Settings > Daily run > Coach checks in** is on. At the evening time you set, the same scheduler runs
`autoapply evening --push` (crontab installs add that line; see [Setup](setup.md)). It reads your mail so today's count
is current, ticks what you did on today's plan, and, when tomorrow is one of your search days and has no plan yet,
sends one push with counts only. No AI runs in the evening. The morning coach then reads your plan, how yesterday went
(counts, and whether it was a rough day), and your claim's dates. Roles you picked for tomorrow go first in the
morning's picks, inside the usual limit. More in [Dashboard](dashboard.md#coach-checks-in-today-page-and-the-evening-check-in).

## Resume check

An upload runs the free check in code (`autoapply/resumecheck.py`) and stores it per file. The advanced review
(`autoapply/resumereview.py`, prompts in `prompts/resume/`) runs only from the Resume check page, as
`autoapply resume-review --row N` in the background; a run older than 25 minutes is marked as stopped. Accepted lines
go to `materials/context/resume-wording.md` (`autoapply/resumewording.py`), read first by tailoring. More in
[Dashboard](dashboard.md#resume-check-more--resume-check).

## People search (optional)

With **Look for people at your roles** on (Settings > Daily run), `autoapply daily-stages` adds a `people` stage when a
ready role is at a company where you know no one (`people.search_targets`: at most two companies, each again after 21
days). The agent gets `prompts/stages/people.md` and may save only through `autoapply people add-found`, which refuses
anyone without an https link to the page they were seen on. It runs on the light model.

## Where jobs come from

- **Company job boards you watch** (Greenhouse, Lever, Ashby, Workable, SmartRecruiters) through
  their public APIs: the freshest source, and apply-ready. The run adds good companies as it finds
  them (`autoapply board add`), and on Mondays it looks for about 10 new ones.
- **Job sites with open APIs:** RemoteOK, Remotive, Hacker News "Who is hiring?", The Muse, Himalayas
  and Jobicy. No key needed.
- **Job sites with a free key:** Adzuna (a large US aggregator) and USAJOBS (federal jobs). Add the keys on
  the Setup page or in `.env`.
- **Any RSS or Atom job feed** (`rss_feeds` in `config.yaml`, or the Setup page): We Work Remotely, jobs.ac.uk and
  many others have them. Sites that answer automated requests with a bot check (HigherEdJobs does) are
  left to their job-alert emails; jobsearchPal doesn't try to get around those checks.
- **Job-alert emails** from LinkedIn, Indeed (including its job-match emails), HigherEdJobs (Job Agent emails), Built In,
  Glassdoor, Wellfound, ZipRecruiter and Dice. Every role in them is saved on the **Leads** page with its location,
  salary when given, source and a rough fit score (point at a score, or tap it on a phone, to see what made it up:
  title keywords, level, words shared with your resume, freshness). After each email sync the top leads are looked up on the
  company's own job board (no AI) and join the roles the daily run can tailor; star others to put them on your
  board, and press **Find it on their site** on a card to have the next run search the web for it (a star alone spends no credits). Parsing is plain Python, from the "View job" blocks these emails use.
- **Send to Pal, from your browser.** A Chrome button (Leads > + Add job > Send from your browser) sends the job you're
  looking at, or the jobs you tick on a search page, straight to Leads. It knows LinkedIn, Indeed and Glassdoor pages
  (search lists too) and reads the job data most careers sites publish (Greenhouse, Lever, Ashby, Workday, Dice,
  ZipRecruiter, Built In, Wellfound), with a heading-and-text fallback for any other page. Roles land starred, with
  when they were posted and how many applied when the page shows it. See [Send to Pal](#send-to-pal) below.
- **Any job you paste.** Found a role somewhere else? Open **Add a job** on the Leads page and paste the whole post
  (a LinkedIn job page copied with Cmd+A, a careers page, a job email) or a link to a Greenhouse, Lever or Ashby
  posting. It reads out the company, title, location, work setting and pay range and drops the page clutter; you
  check the fields, then save. A role you already applied to is caught and nothing is added. Plain Python, no AI.

**See every source in one place.** The Leads page opens with *Where your jobs come from*: the sources finding
jobs now (with how many roles each brought in), the ones that need a step (a missing key, Gmail not connected),
and everything not on yet in one line. **See list** shows every company you watch, with a filter. The dashboard
nudges you when fewer than half are on.

Each run saves what every source returned to `data/sources.json`; the Setup page shows the counts, and a
source that failed, next to its name.

**LinkedIn** is covered only through its alert emails. LinkedIn has no public jobs API, and
scraping it or signing in as you breaks its terms and risks your account. To widen what the run
sees, set up several daily alerts with tight filters in LinkedIn (Jobs → set alert), for example
"analytics engineer · Remote · United States · past 24 hours" or "staff data engineer · Boston ·
Hybrid". Send them to the inbox the sync reads. Each alert you add shows up in the next morning's run.

How LinkedIn roles flow through a run:

1. The run reads the alert emails (from `jobalerts-noreply@linkedin.com` and `jobs-noreply@linkedin.com`)
   in the inbox the sync uses.
2. It lists the roles in them that fit your interests.
3. For each good one it looks up the same posting on the company's own careers page (Greenhouse, Lever,
   Ashby and so on) and prepares the application there.
4. Fresh alert roles it couldn't match to a watched company board (up to 10 a day, inside your "posted within"
   window) are handed to the coach as candidates anyway. If the coach picks one, the apply step finds the posting on
   the company's own site first and stops if it's gone there. Without this, a 48-hour window over company boards
   alone often left the coach with nothing to pick.

**When nothing is fresh.** If no role at all is inside your "posted within" window, the morning's candidates go
back 7 days for that run and the coach says so in its note, instead of picking nothing.

### Send to Pal

A small Chrome extension in `extension/`. Set it up from **Leads > + Add job > Send from your browser**: download
the zip, unzip it, load it in `chrome://extensions` (Developer mode, Load unpacked), then paste the one-line
connection code the page shows. Chrome asks once to let it reach your server's address.

- It reads only the page you press it on, when you press it, in your own signed-in browser. It never browses,
  scrolls or signs in to a job site by itself, so it stays within what LinkedIn and the other boards allow.
- It sends to `POST /api/send` with its own key (stored as `PAL_SEND_KEY` in `data/secrets.json`). The key opens that
  one route only: it can add or update leads, nothing else. **Make a new key** on the same page locks out the old one.
- A role you already applied to isn't added again; the button tells you when you applied.
- Shortcut: Alt+Shift+P opens it.

## Email sorting

**What each status means.** Every job email is filed as one of these, and the application takes the
latest one:

| Status | Means | Example |
|---|---|---|
| Received | the company got your application; you're still waiting | "Thank you for applying to …" auto-replies |
| Interview | a person asked to schedule a call or interview | a scheduling link, "are you free Tuesday?" |
| Closed | they said no, including "the position has been filled" | "we've decided to move forward with other candidates" |
| Offer | an offer | |
| Recruiter | a real person reaching out about a role | an agency or in-house recruiter's email |
| Unemployment agency | mail from your state's unemployment office | a RESEA appointment, a claim notice |
| Not job-related | alerts, newsletters, account and bank email | job-alert digests, sign-in links, statements |

An application with no reply beyond the automatic one for 30 days shows as **No reply yet**.

**A good order on the Settings page.** Sources are tried top to bottom, so put what you already pay for
first and pay-per-token last:

1. **Claude subscription** (Haiku is plenty for sorting) or **ChatGPT subscription** (Codex CLI). No extra cost.
2. **Jev** (needs an OpenRouter key): a classifier that returns a label with a probability. Anything below
   the minimum confidence moves on.
3. **OpenRouter**, any cheap chat model (for example `google/gemini-2.5-flash-lite`), for what's left.
4. **Ollama** if you run one, so nothing leaves the server.

Whatever no source is sure about waits for you on the Emails page.

- **Sources, in your order.** On the Settings page, turn on any of: your **Claude subscription**
  (Claude Code, run with no tools), your **ChatGPT subscription** (Codex CLI, read-only sandbox),
  **Jev** (TypeSafe's decision model on OpenRouter, which returns a label with a probability),
  any **OpenRouter** chat model, or a local **Ollama** model. Each email goes to the first source.
  If that source fails, or Jev is below your confidence threshold, the email goes to the next.
- **Only labels come back.** Email text is treated as data. Answers that aren't a known category or
  a known application are dropped.
- **Nothing counts until it's sorted.** Stats, outcomes, the brief and the work-search log use sorted
  emails only. Anything no source could sort waits on the **Emails** page.
- **You have the last word.** The Emails page lists every job email by tab (Not sorted, Replies,
  Recruiters, Not job-related, All), with the text, the keyword guess and who sorted it. Change the
  category or the application from a dropdown. Your choice survives rescans and later model runs.

## Interview prep

When an email is sorted as an interview, the next morning's run writes a prep pack for that company
and stage (recruiter screen, hiring manager, technical, onsite). It's shown on the dashboard's
**Interviews** card and in the morning brief, and you can print it.

- **What candidates report:** the interview process and questions others have shared for that company
  and role, from public pages only (Glassdoor and Indeed pages readable without signing in, Reddit,
  Blind, levels.fyi, the company's own blog and handbook). Every item links its source, and the pack
  says so when little is public instead of making questions up.
- **Likely questions** drawn from the posting, labeled as such.
- **Your stories:** STAR answers built only from your materials, with your real numbers.
- **About them**, **questions to ask**, and **pay** (your ask and the posted range).

When a later interview email arrives (the next stage), the pack is updated for it.
`autoapply list --prep` shows what's due.

## Follow-up reminders

The dashboard's **To do** card and the morning brief remind you when:

- a recruiter wrote and you haven't replied (after a day),
- you wrote last and a recruiter has gone quiet (after 5 days): check in,
- an interview invite is waiting for your answer, or a booking link for your time,
- an application has had no answer beyond the confirmation for two weeks: a short follow-up note, or let it go.

"Replied" is read from your Sent mail (headers only, read-only). The daily run drafts a short reply for
each one, from your materials only. **Reply in Gmail** opens a compose window with the draft filled in, and you
send it yourself. Each reminder has **Done** and **Snooze 3 days**. `autoapply list --nudges` shows what
needs a draft.
