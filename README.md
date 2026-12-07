# jobsearchPal

Your job search, and the unemployment paperwork if you have it.

A self-hosted assistant for people looking for work. It runs on a computer you own (a Mac or Windows PC with Docker
Desktop, or a small always-on server) and does two jobs:

- **The job search.** Every weekday morning an AI agent on your own subscription
  ([Claude Code](https://claude.com/claude-code) or OpenAI's [Codex CLI](https://github.com/openai/codex)) finds new
  roles, picks the best fits, tailors your resume and cover letter, and fills in the real application form, PDFs
  included. **It never presses Submit.** You review each application on a private dashboard and send it yourself.
- **The unemployment paperwork, if you're claiming.** Say so in the welcome steps and it keeps your state's work-search log as you go (every application, recruiter
  contact and interview, with the original emails and submit screenshots as proof), knows your state's weekly
  rule, and reminds you about claim day, RESEA meetings and other deadlines. Rules for all 50 states, DC,
  Puerto Rico and the US Virgin Islands are built in.

It reads your job email (read-only), files every reply, reminds you who to follow up with and drafts the reply,
and writes an interview prep pack when an interview comes in.

jobsearchPal is part of [palStack.io](https://palstack.io), a family of privacy-first tools built to make everyday
life a little easier. Like the other pals, it runs on your own computer: no tracking, no ads, nothing sold.

![Dashboard](docs/dashboard.png)

**Today** is one page for the whole morning: the greeting with this week's numbers, then your coach's plan for the
day in order (the roles worth your time and what each letter should lead with, people who could help, the note drafted
and sent by you), what's ready to submit, your strategy and search rules, this week's plan, replies and To do. Under
them, **What your search is telling us** (where replies come from and how long they take, counted from your own record)
and **Support for you** (your benefits week, wins so far, people to talk to, and a pause for the coach).

<details><summary>Work-search log, job sources, stats, emails, settings and the phone layout</summary>

![Work-search log](docs/work-search.png)
![Leads and job sources](docs/leads.png)
![The Leads board](docs/board.png)
![Skills and a learning plan](docs/skills.png)
![Stats](docs/stats-dark.png)
![Emails](docs/emails.png)
![Settings](docs/settings.png)
<img src="docs/dashboard-phone.png" width="300" alt="Dashboard on a phone"> <img src="docs/coach-phone.png" width="300" alt="The coach on a phone (before Today merged it)">
</details>

The screenshots use fictional demo data (`scripts/demo-data.py`; regenerate them with `scripts/screenshots.py`).

## At a glance

- **Runs on its own.** Cron (or the Docker scheduler) starts the run at 6:30am on weekdays on your server.
  Your laptop, Claude desktop and any chat app can be closed; they're only for setup and fixes.
- **Prepares, never sends.** Each morning a few applications are tailored and filled in, follow-up replies
  are drafted, and a brief arrives by email. You read them on the dashboard and press Submit yourself.
- **Any resume.** Upload it as a Word file or a PDF. If it isn't in the plain format tailoring uses, your own AI
  rebuilds it once, using only what's already in it (no new numbers, titles or dates), keeps your original beside it,
  and you check it before anything is sent.
- **A coach for where to aim.** Each morning it reads your whole search and says where to lean this week, which
  roles are worth your time and what to lead with, and who could help, with the note drafted for you to send.
- **A check-in, if you want one.** Turn on **Coach checks in** and the dashboard becomes Today: a short plan for the
  day that ticks itself as things get done, and each evening a few questions about tomorrow with the list filled in for
  you. No AI, nothing about how you felt leaves your computer, and one button pauses it. If something you type sounds
  like a crisis, a card written by a person gives the 988 Lifeline and 911.
- **A resume check.** Every upload gets a free check, with no AI, for what breaks applicant tracking software (contact
  details only in a header, tables, columns, a scanned PDF) and what recruiters skim past. Press **Advanced review**
  for four AI reviewers on your own subscription (a recruiter, a hiring manager, a bullet editor, your career story);
  you see the token cost first, and lines you accept are used in every tailored resume. No score, and your file is
  never edited.
- **Shown around, the first time.** A short tour on the first visit to each main page (the rest of the page dims and
  each part is explained in a card beside it), a Getting started list that ticks itself as you go, and a walk-through the
  first time an application is ready to send. Written for people who don't use a computer much; **?** plays a tour again.
- **Who you know there.** Upload your LinkedIn connections (the file from LinkedIn's own data export) and each role
  says when you know someone at that company, with an ask in the evening plan. With no one known, a role offers
  searches for the hiring manager and a way to add who you found. Nothing logs in to LinkedIn; the file stays on your
  computer.
- **Send to Pal from any job site.** A Chrome button (Leads > + Add job > Send from your browser) sends the job you're looking at
  on LinkedIn, Indeed, Glassdoor, Wellfound, Dice or any careers page, or every job on a search page, to your Leads,
  starred, with when it was posted and how many applied when the page shows it. It reads only the page you press it on,
  in your own browser; nothing browses or signs in to a job site for you.
- **A board for the roles you pick.** Star a lead and it lands on your board: Shortlist, Research, Reach out,
  Ready to apply, with small steps to tick, a next step with a day, and notes. Starring costs nothing.
- **A plan for what you're missing.** Skills shows what the roles found for you ask for that your resume doesn't;
  tick up to three and get a four-week learning plan built on what you already know, with links to each tool's
  own docs or free course.
- **Sounds like you.** Pick how your cover letters read (tone, opening, length, words to avoid), and rewrite
  any one letter with a short note.
- **Your AI, your order.** Pick the models on the Settings page: your Claude or ChatGPT subscription first,
  then pay-per-token sources (Jev, any OpenRouter model) or a local Ollama model as backups.
- **Your data stays with you.** Everything lives in one folder on your server, behind your own sign-in.
  Nothing is sent anywhere except to the models you turn on, and, only on an install connected to palStack, a
  problem report you choose to send and counts (never names or text) for palStack's admin console.

## How it works

```
6:30am weekdays (cron or the Docker scheduler) ─► scripts/daily.sh, in short steps:
  no AI:     autoapply sync-email (a small model sorts the emails) · autoapply find (boards, job sites)
  light model, one fresh session each (prompts/stages/):
    ├─ prep      interviews ─► prep pack: reported questions with sources, your stories
    ├─ drafts    follow-up reminders ─► drafted replies
    └─ rank      autoapply candidates (pre-ranked in Python) + alert emails ─► today's picks
  main model, one fresh session per pick:
    └─ apply     tailor resume + cover letter ─► autoapply scan ─► plan.json ─► autoapply fill --check (types nothing)
  ─► autoapply brief --send      morning email: what's ready, new replies, where everything stands
you ─► dashboard ─► check answers, decide consents ─► Open it ready to send
       ─► the form fills in a browser on your server, the emailed code shows beside it, you submit
   or: autoapply-finish <job> on your laptop ─► a real Chrome window, filled in, you submit
```

The details, step by step: [How it works](docs/how-it-works.md).

## What it will not do

- **Submit for you.** The CLI has no submit command. The only Submit button is on the dashboard, behind a review tick
  box.
- **Answer consents or self-ID questions.** Only your own standing answers are pre-filled, and highlighted for you to
  check on every application.
- **Get past bot checks.** No captcha solving, no reading verification codes, no logins, no account creation.
- **Workday and other account-based sites** get materials prepared and are marked "apply by hand".

More in [Privacy and permissions](docs/privacy-and-permissions.md).

## Quick start

You need a computer that's on in the morning (a Mac or Windows PC with Docker Desktop, or an always-on Linux box)
and either a ChatGPT subscription (Plus or Pro) or a Claude subscription (Pro or Max). On a Mac or PC, install
[Docker Desktop](https://www.docker.com/products/docker-desktop/) and open it first. Then paste one line into a
terminal (on Windows, the Ubuntu terminal that comes with WSL):

```
curl -fsSL https://raw.githubusercontent.com/palStack-io/jobsearchPal/main/scripts/get.sh | bash
```

It checks Docker is running, downloads jobsearchPal into `~/jobsearchPal`, starts the dashboard and the daily
scheduler, and opens `http://localhost:8787/`. Run the same line again to update; your files are never touched.
([Read the script](scripts/get.sh) first if you like; `JSP_DIR=~/elsewhere` changes the folder, `PORT=8790` the port.)

<details><summary>Or by hand</summary>

```
git clone https://github.com/palStack-io/jobsearchPal.git ~/jobsearchPal && cd ~/jobsearchPal
docker compose up -d                        # dashboard + the daily scheduler (pulls the published image)
# then sign in to Claude or ChatGPT on the dashboard's Setup page (or: docker compose run --rm web claude)
docker compose --profile finish up -d       # the browser on this server that Open it ready to send uses
```
</details>

Create your account on the dashboard, and six short welcome steps take you through the rest: **your
situation** (laid off, thinking about a change, or just looking), your resume (Word or PDF), a few details, the roles
you want, your AI and, if you like, your email. Every step has Skip, and the two that take some doing (connecting your AI
and making an email app password) have **Show me how**: numbered steps with a picture of each screen. Then press
**Run it now** to see your first roles. The first visit to each main page plays a short tour of what's there, and the **?**
beside a page's heading plays it again.

Just laid off, or thinking about leaving? **[Your next step](https://palstack.io/next-step)** shows what to do and by
when (the claim, the 60-day health window, severance, your 401(k)) with nothing to install, and jobsearchPal's first
step takes the plan it saves. Your situation can change later: **Settings > Something changed?**

![Your situation, the first welcome step](docs/situation.png)

![A first-visit tour of Today](docs/tour.png)

![Show me how: making an email app password](docs/show-me-how.png)

![The welcome steps](docs/welcome.png) The full guide, including a plain install without Docker and reaching the dashboard from your
phone, is in [docs/setup.md](docs/setup.md).

## Documentation

| Guide | What is in it |
|---|---|
| [Setup](docs/setup.md) | install on a Linux server or with Docker, the Setup page, updating |
| [How it works](docs/how-it-works.md) | the morning run step by step, where jobs come from, email sorting, interview prep, follow-up reminders |
| [The dashboard and the pal](docs/dashboard.md) | every page, the Settings tabs, the pal's voice, what helps a search |
| [Unemployment help](docs/unemployment.md) | the work-search log, your state's rules, claim and RESEA reminders |
| [Costs and limits](docs/costs-and-limits.md) | daily caps, the monthly budget, Quick pick, skill matching |
| [Privacy and permissions](docs/privacy-and-permissions.md) | what it will not do, and what each piece you turn on can reach |
| [FAQ](docs/faq.md) | common questions |
| [Development](docs/development.md) | running it locally, commands, code layout, contributing |

## Status and limits

> **Rather not run a server?** We're looking into a hosted jobsearchPal, if there's interest. Tell us at
> [support@palstack.io](mailto:support@palstack.io?subject=jobsearchPal%20hosting) or on
> [Discord](https://discord.gg/mcgcp7RdYs).

jobsearchPal is young: it's used daily by its author and has been tested from a clean Docker install, but expect
rough edges. Known limits today:

- **You need a computer that's on in the morning** (your own Mac or Windows PC with Docker Desktop, or a home server,
  mini PC or cheap cloud VM) and to run a few terminal commands once. The welcome steps and everything after happen in
  the browser. On a laptop that sleeps, press **Run now** whenever you sit down instead.
- **You need an AI subscription:** ChatGPT Plus or Pro, or Claude Pro or Max (an OpenRouter key works too).
- **Email is Gmail, iCloud or Yahoo** (an app password, read-only). Outlook.com and Hotmail need forwarding. Off Gmail,
  the recruiter search uses plain keywords, so it is a little broader.
- **US-focused.** "US roles only" is on by default, and the unemployment rules cover US states and territories.
- **Some sites need you.** Workday and other account-based sites get materials prepared and are marked "apply by
  hand"; captchas and emailed codes are finished by you: **Open it ready to send** fills the form in a browser on your
  server that you use from the job page (with the site's emailed code shown beside it), or `autoapply-finish` opens it
  in Chrome on your Mac.
- **AI usage is real.** A full morning run is roughly 1-2 million tokens on your subscription; caps and a monthly
  budget for paid APIs are on Settings > Costs & limits. **Tailor in one call** (Settings > Daily run > Advanced,
  off by default) writes each role's resume, letter and answers in a single model call, about 20K tokens a role
  instead of several hundred thousand, for Greenhouse, Lever and Ashby forms; see
  [Costs and limits](docs/costs-and-limits.md).
- **Forms are filled at a person's pace** (typed, clicked and read like a person, a couple of minutes a form), because
  the boards score how a form was filled and add a verification step for bot-like filling. It never solves a captcha
  or hides the browser; see [Bot checks](docs/bot-checks.md).
- **The coach** (Settings > Daily run, on for new installs): each morning one call reads your whole search (replies,
  interviews, patterns, open threads, the people you know) and writes a short note on what's working and the next
  thing to do, picks the day's roles, skips weak ones (with an undo) and suggests people to reach, with the notes
  drafted. You send every note yourself; nothing goes out on its own. It replaces the rank and drafts agent sessions,
  so a morning is tens of thousands of tokens instead of hundreds of thousands. Fresh job-alert roles that aren't on a watched
  company board reach it too, and when nothing is inside your "posted within" window it looks back a week and says so.

## Contributing

We have paused code contributions while we work out how to review AI-assisted changes well. Issues are very welcome,
especially: corrections to a state's rules (with the agency link), ATS forms that fail to fill, other email
providers, and reply-sorting mistakes (share the subject and sender, never the body). Questions: join us on
[Discord](https://discord.gg/mcgcp7RdYs). Security problems: report privately, see
[SECURITY.md](https://github.com/palStack-io/.github/blob/main/SECURITY.md).
Please keep personal data out of issues, tests and screenshots; use `scripts/demo-data.py`. See
[Development](docs/development.md) to get started.

## License

**AGPL-3.0** (version 3 or later), from version 1.0. Use it, change it, run it for yourself. If you run a modified
version as a service for other people, share your changes under the same license. See [LICENSE](LICENSE).
jobsearchPal is built for people running their own search; for commercial use without the AGPL's obligations, contact
support@palstack.io.

Copyright (C) 2026 Harun Gunasekaran. Releases before 1.0 (v0.1.0 and earlier) were published under the MIT license
and stay available under it.
