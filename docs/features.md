# Every feature

What jobsearchPal does, in full, and its limits today. The [README](../README.md) is the short version.

## What it does

- **Runs on its own.** The desktop app, or cron (or the Docker scheduler) on a server, starts the run at 6:30am on
  weekdays. On a server, your laptop and any chat app can be closed; they're only for setup and fixes.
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
- **Coach** (the Coach button, named Ask until 2026-12-13, or Cmd K / Ctrl K, on every page). A mentor that speaks first:
  at most one moment a day (a dot on the button), with its source; tips from your record and a sourced tip for today; and,
  only if you turn it on in Settings, a chat on your own AI that never sees your check-ins or notes. It opens on **Your week**: the days, your plan and one
  place to start, with Plan it. Questions about your own search answered from your own
  record, with no AI: who to follow up with, what to apply to, how your claim week stands, who you know at a company.
  Paste a job link instead and it reads the role, shows the plan, and gets the application ready.
- **Shown around, the first time.** A short tour on the first visit to each main page (the rest of the page dims and
  each part is explained in a card beside it), a Getting started list that ticks itself as you go, and a walk-through the
  first time an application is ready to send. Written for people who don't use a computer much; **?** plays a tour again.
- **Who you know there.** Upload your LinkedIn connections (the file from LinkedIn's own data export) and each role
  says when you know someone at that company, with an ask in the evening plan. With no one known, a role offers
  searches for the hiring manager and a way to add who you found. Nothing logs in to LinkedIn; the file stays on your
  computer.
- **Send to Pal from any job site** ([Send to Pal](browser-extension.md)). A Chrome button (Roles > + Add job > Send from your browser) sends the job you're looking at
  on LinkedIn, Indeed, Glassdoor, Wellfound, Dice or any careers page, or every job on a search page, to your Roles,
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
  then pay-per-token sources (Jev, a decision model on OpenRouter, or any OpenRouter model) or a local Ollama model as backups.
- **Your data stays with you.** Everything lives in one folder on your server, behind your own sign-in.
  Nothing is sent anywhere except to the models you turn on, and, only on an install connected to palStack, a
  problem report you choose to send and counts (never names or text) for palStack's admin console.

## Status and limits

> **Rather not run a server?** The [desktop app](desktop-app.md) needs none. We're also looking into a hosted
> jobsearchPal, if there's interest. Tell us at
> [support@palstack.io](mailto:support@palstack.io?subject=jobsearchPal%20hosting) or on
> [Discord](https://discord.gg/mcgcp7RdYs).

jobsearchPal is young: it's used daily by its author and has been tested from a clean Docker install, but expect
rough edges. Known limits today:

- **You need a computer that's on in the morning** (your own Mac or Windows PC with the desktop app or Docker Desktop,
  or a home server, mini PC or cheap cloud VM). The server install needs a few terminal commands once; the desktop app
  needs none. The welcome steps and everything after happen in
  the dashboard (the app's window, or your browser). On a laptop that sleeps, press **Run now** whenever you sit down instead.
- **You need an AI subscription:** ChatGPT Plus or Pro, or Claude Pro or Max (an OpenRouter key works too).
- **Email is Gmail, iCloud or Yahoo** (an app password, read-only). Outlook.com and Hotmail need forwarding. Off Gmail,
  the recruiter search uses plain keywords, so it is a little broader.
- **US-focused.** "US roles only" is on by default, and the unemployment rules cover US states and territories.
- **Some sites need you.** Workday and other account-based sites get materials prepared and are marked "apply by
  hand"; captchas and emailed codes are finished by you: **Open it ready to send** fills the form in a browser on your
  server that you use from the job page (with the site's emailed code shown beside it), or `autoapply-finish` opens it
  in Chrome on your Mac.
- **AI usage is real.** With the coach off, a full morning run is roughly 1-2 million tokens on your subscription
  (with it on, tens of thousands; see The coach below); caps and a monthly
  budget for paid APIs are on Settings > Costs & limits. **Tailor in one call** (Settings > Daily run > Advanced,
  off by default) writes each role's resume, letter and answers in a single model call, about 20K tokens a role
  instead of several hundred thousand, for Greenhouse, Lever and Ashby forms; see
  [Costs and limits](costs-and-limits.md).
- **Forms are filled at a person's pace** (typed, clicked and read like a person, a couple of minutes a form), because
  the boards score how a form was filled and add a verification step for bot-like filling. It never solves a captcha
  or hides the browser; see [Bot checks](bot-checks.md).
- **The coach** (Settings > Daily run, on for new installs): each morning one call reads your whole search (replies,
  interviews, patterns, open threads, the people you know) and writes a short note on what's working and the next
  thing to do, picks the day's roles, skips weak ones (with an undo) and suggests people to reach, with the notes
  drafted. You send every note yourself; nothing goes out on its own. It replaces the rank and drafts agent sessions,
  so a morning is tens of thousands of tokens instead of hundreds of thousands. Fresh job-alert roles that aren't on a watched
  company board reach it too, and when nothing is inside your "posted within" window it looks back a week and says so.
