# The dashboard and the pal

Every page of the dashboard, the Settings tabs, and how the pal talks and helps.

## Dashboard pages

- **Welcome** (`/welcome`, on a fresh install): five short steps (resume, about you, roles, your AI, email) that post
  to the same saves as the Setup page, then **Run it now**. See [Setup](setup.md).

- **Today** (the dashboard and Your coach on one page since 2026-12-07; `/coach` and `/plan` land here): the horizon
  greeting with the coach's **This week's shift** and four numbers (work-search log, applications sent, interviews,
  replies, counting up on the first visit of the day; each opens what it counts: the work-search tile opens a sheet
  from the right with what this week needs (how many more by Saturday, what's logged, what counts in your state, the
  next deadline, and on claim day the week being claimed first, with its proof), applications sent opens Leads >
  Applied, interviews the prep pack or the list of them, and replies the inbox's replies), the run status and **Run now**. Since 2026-12-09 the greeting is
  followed by **Your next move** (`autoapply/today.py`: the interview or offer the greeting announces, else a reply
  waiting on you, a role filled in and waiting for Submit, claim day or an appeal, the coach's first step, else new
  roles; that row leaves To do so it is said once) and four tiles: Ready to submit, New roles, This week and **Notes for
  you**, which opens the rejection note, setup left, the evening check-in and Something changed?. Then two columns. The day's work: your check-in plan (when the coach checks
  in), the coach's **Today's three** in order, then in the same card **Also ready**: what's **ready to submit** and a
  **shortlist** (Prepare, Add to board or Decline, with a reason), leaving out roles already in Today's three (a role never
  shows twice; with no coach run they keep their own Ready for you card), **Getting ready**, Worth checking and Skipped, and the
  weekly planner, kept as a sheet from the right (since 2026-12-13; totals, days, roles, one person to reach, today's
  part with **Done**; a suggested week waits there with **Use this plan**). **Your week** (day strip, tallies, the plan
  in a few words, one place to start) moved from Today into **Ask** on 2026-12-13; its **Plan it** / **Change your
  plan**, the once-a-week question and any `/plan` link open the planner's sheet. Escape or a click beside it puts it
  away; after **Save** it stays shut and Ask opens on Your week with the new plan. Beside it: **Your strategy** with
  the search rules, **Replies and recruiters** and **To do**. Last, **What your search is telling us** (up to four cards from your own record, no AI: insights.py) and
  **Support for you** (how the week feels, your benefits week, wins so far, people to talk to, 988, pause the coach).
  Charts live on **Progress** and the application list on **Applied**.
- **Stats:** four tabs, each about one screen: **Overview** opens with one plain sentence on what stands out (counted
  from your record, no AI), then the numbers, applications per week and where your applications went (a flow from sent to replies, interviews and offers, drawn on this computer with no script); **Pipeline**, **Sources** and
  **Work search** hold the rest.
- **Skills:** what the roles found for you ask for that your resume doesn't show yet. **I have this** adds one to your
  resume list. Tick up to three and **Make a plan**: one short model request writes a four-week learning plan built
  on what you already know, kept until you ask for another; its links come only from the checked list in the code.
- **Run log** (`/runs`, linked from the Running badge and the status strip): what each run did, step by step, read
  from `data/daily/*.md`. **Auto apply** on a lead also leaves its result under that lead (for example "the posting
  says it has been filled"). Confirmations and errors show in the app's own dialog, not browser popups.
- **Unemployment and RESEA emails** (Work search page): letters from your state's agency or career center (a .gov or
  state address, your state's agency domain, or names like MassHire, WorkSource, CareerSource, American Job Center),
  kept as proof, with any appointment or due date found. A RESEA date becomes a RESEA step automatically.
- **Coach** (named Ask until 2026-12-13; the button at the bottom right of every page, or Cmd/Ctrl K; since
  2026-12-10): the drawer is titled Your coach and has three tabs since 2026-12-13 (layout A, Harun's pick): **Today**
  (the moment, Your week, tips and a Practise for interviews card), **Practice** (a session right in the drawer, the same
  panel as /practice) and **Chat** (the questions, answers from your record, Let's practise, and your own AI when chat
  is on); the box sits at the bottom. Today opens on **Your week**
  (since 2026-12-13, Ask is the coach too: the week's strip and tallies, your plan, one place to start, and Plan it,
  from `/ask/week`), then the questions. Since 2026-12-13 the coach also speaks first: at most once a day a **moment**
  (moments.py, coach_moments.yaml) sits at the top of the drawer, with a dot on the Coach button and, on a wide screen,
  its first line above it. A moment is one warm line, one small step and **Why I say this** (its source and when it was
  checked). They cover the work-search week (start of week, claim day, midweek and Friday only when behind, worded as
  asking how it's going, covered, RESEA and other dated steps a few days and one day ahead) and the search itself (a
  no, hard weeks, an interview, quiet days, the first reply, week 8, 12 and 16, a plan met). Nothing shows while the
  coach is paused, and only moments Harun approved show at all. With Coach checks in on, the Wednesday and Friday
  morning push leads with the work-search count when behind (counts only). Under Your week, Coach also shows up to two
  tips **From your record** (the insight cards' rules, without the headline count) and a **Tip for today**: one sourced
  tip from coach_moments.yaml, the same all day, matched to where you are (interview, claim day, a quiet week, a long
  search, no interviews yet, early on), each with Why I say this. **Chat with your coach** (Settings > Daily run, off by
  default, never on the public demo): Talk it over with your coach switches the box to a chat on the person's first AI
  source (coachchat.py), inside the monthly budget. It sees this week's numbers, the plan, the work-search week, dated
  steps, interviews and the strategy; never check-ins, notes or emails. Each reply says which model wrote it; crisis words
  get the fixed 988 card and no model; Clear chat empties it.
- **Interview practice** (`/practice`, practice.py; since 2026-12-13; **Practise for interviews** in Coach): ten minutes,
  three questions, one at a time. One is a common question (practice_questions.yaml, from CareerOneStop and the DOL
  Interview Skills guide) and two come from the skills in the postings you applied to ("Tell me about a time you used
  SQL", naming the companies; learn.py's patterns, no AI). Answer **out loud** (a two-minute timer, nothing recorded) or
  **typed**; a four-box self-check that is never saved; **Keep as one of my stories** (**My stories**,
  `/practice/stories`, edit or delete). Questions rest for two weeks. A finished session adds its minutes (at most 60) to
  the day's Interview prep goal on your plan, never to the work-search log. The coach invites it (moments, approved:
  false until Harun approves): **practice-weekly** after three applications in a week with no practice in seven days,
  and an interview invite's button becomes **Practise for it** (`/practice?for=<job>`: questions from that posting). With
  **Chat with your coach** on, a typed answer has **Get feedback**: two or three notes and one follow-up question from
  the person's own AI (practice.feedback, the chat's source chain and budget), labelled with the model, not stored;
  crisis words get the 988 card and no model. In the Coach's **Chat** tab, with chat on, **Practise here, with notes** runs the
  same three questions as a conversation: the coach asks, you type, your AI gives notes (labelled), and the minutes go to
  your plan. Interview prep packs start from **My stories** (`autoapply stories`, read only). Ask about your search in
  plain words (who to follow up with, how your claim week stands, who you know at a company, what to apply to) and get
  the answer from your own record, with where it came from. No AI answers it. Each answer offers the other
  questions underneath; clearing the box (or Escape with it empty) brings the suggestions back. Paste a job link (Greenhouse, Lever,
  Ashby, Workday) and Ask shows the role, your fit, whether you applied there, who you know there and the plan, with
  each step marked free or uses AI. **Get it ready** saves it and runs the same one-role run as a role's page (it uses
  credits and never submits; Workday and other account sites get your kit to apply by hand), and Ask follows it until
  it is ready to review. **Just save it to Roles** spends nothing.
- **Applied elsewhere** (sidebar on every page, and the Dashboard and Leads headers): a short popup to log an
  application you sent on LinkedIn, a company site or by email. Each lead and each Ready or Shortlist role also has an
  **Applied** button that marks that exact role as applied today.
- **Your applications** (Applied) are the tracker, kept in the local database: no spreadsheet or
  Google account needed. **Log one you sent elsewhere** adds an application you made on LinkedIn, a company site or
  by email, so it counts toward your week and is never offered again. **Bring in your old tracker** imports a CSV
  (Google Sheets: File, Download, CSV; Excel: Save As CSV), finding columns by name. **Download CSV** gives you the
  whole list back, and it imports cleanly again. The same role is only ever kept once, however it arrives.
- **Roles > Board:** the roles you starred, in four columns (Shortlist, Research, Reach out, Ready to apply). Each card
  has five steps to tick, a next step with a day, and notes; **I applied** logs it and the card leaves for Applied.
  The board uses no AI and never changes your work-search count. **Find it on their site** has the next run search
  the web for a role the free lookup couldn't place (that uses credits; a star alone doesn't).
- **Roles > Inbox:** every role from your job-alert emails and the ones you paste, plus *Where your jobs come from* (see
  [Where jobs come from](how-it-works.md#where-jobs-come-from)). Each lead has its own page: the post and pay, then **Prep only** or **Auto apply**. Once a run has made
  something, the lead's page is the job's page below.
- **Prep only** (a lead's page, a job's page, or the dashboard shortlist): just the AI help. It tailors the resume and
  cover letter and writes answers to the form's questions (or the usual ones, for sites that need an account), then
  stops. The job's page becomes your kit: download the files, copy each answer, open the company's application page,
  and press **I applied by hand** so it counts toward your week. Workday and other account-based sites always get
  this. When Auto apply can't find a pasted role on the company's own site, it preps from the post you pasted.
- **Review page:** the filled answers, your tailored documents and a screenshot of the form. Pre-submit checks
  (documents present and current, required answers filled, consents confirmed) keep Submit locked until they pass.
  **Rewrite this letter** on the Cover letter tab takes a note ("warmer and shorter"), rewrites only that letter
  in the background, and fills the form again; it uses AI credit and never submits. Tick *Keep this for every letter*
  to add the note to how all your letters sound. The **Notes** tab shows the application's notes (fit/gap table, pay
  ask, form answers, screen prep) as a formatted document; **Open as a page** gives it a page of its own with
  **Print or save as PDF**.
- **Finish it here:** when a site shows a captcha or asks for a code, and Finish it here is on (Setup, "Finish
  applications in the browser"), the job page's first step is **Finish it here**. The form opens, filled in and with
  your files attached, in a browser on your server, and the page shows it live: click and type in it, use **Paste
  text** for a code you copied, and press Submit on the site. It marks the job sent when the site's confirmation page
  shows, the same way the command does. One application at a time; it closes when you press **Done**, after 20
  minutes without you touching it, or 3 minutes after it's sent, and nothing is kept. It never presses Submit. If the
  server's browser isn't answering, the page says so and shows the Mac command instead. Settings shows whether it's
  running and when it needs an update.
- **Finish with the command:** when a site shows a captcha, the review page gives you `autoapply-finish <job>` to
  run on your laptop (**Copy command** works on the plain http address too). Each run is counted, and the job shows
  *Filled with the command*. While Chrome is open the command watches for the site's confirmation page and marks the
  job sent the moment it shows (it never clicks anything), with a picture of that page saved as proof for the
  work-search record (Open it ready to send saves one the same way). If you close Chrome without one, nothing is marked: press
  **I sent it with the command** if you did send it. A job marked either way has **Not sent? Undo**, which puts it
  back as it was. **I applied by hand** stays under More.
- **Stats:** response and interview rates, median time to reply, funnels, results by application
  platform, reply-time buckets, weeks at your work-search minimum, and pipeline trends. *Beyond applications*
  counts the weeks you wrote a plan, the people you got in touch with (and interviews at their companies), and
  your reflections. *Your planned weeks* shows what you did against each weekly plan you set. *How applications
  went out* splits them into sent by the app, with the command, by hand, and logged from elsewhere, and says how
  many times `autoapply-finish` ran.
- **Skills:** what the roles you matched keep asking for that you don't show yet, most asked first, with the
  roles that ask and a link to each skill's own docs or free course. With Skill matching on, it uses the model's
  must-have and nice-to-have list for each role it read (nothing is read twice); otherwise a fixed list of about 80
  skills matched against the descriptions, at no cost. Gaps in the tailoring notes' fit/gap tables count double.
  Mark a skill **I have this** (it joins your skills list), **Learning**, or **Hide**. It also points to free WIOA
  training through your state's career center.
- **Emails:** see [Email sorting](how-it-works.md#email-sorting).
- **Settings:** Setup, Email sorting, Daily run, and Costs & limits tabs (see [Settings page](#settings-page)).
- **Work search:** see [Unemployment help](unemployment.md). It also holds *People you've been in touch with*.
- **Reflection** (`/reflect`): the fifteen-minute values reflection, and what you wrote before.

Light and dark mode, and it works on a phone. It looks like the other palStack apps: the Figtree typeface (served by the
app itself from `/static/fonts`, no font service), a light sidebar, and a sunrise scene on the dashboard and the sign-in page.
Motion is finite and plays once; with Reduce Motion the finished picture shows.

## Coach checks in (Today page and the evening check-in)

Off until you turn it on: **Settings > Daily run > Coach checks in** (evening time, and whether to ask how your day
was). Then the dashboard becomes **Today**: today's plan at the top (items tick themselves when the app sees them
done: an application sent, a note logged, a work-search activity, a claim step; tap the rest), your work-search week
(how many of the minimum, claim day, the next claim step, benefit weeks left), then roles and people as before.

Each evening (a phone push through ntfy if it's set up, and on Today from that hour) the coach asks what you'll do
tomorrow. The page says what you did today, counting up, asks **How was today?** (Rough, OK or Good; optional, only
you see it), and offers tomorrow's list filled in for you: up to three roles that fit your resume to apply to (picked
by the same score the Roles page shows; a role not prepared yet is tailored the next morning, inside your usual
picks), anything with a date, your weekly plan's share of reaching out, prep and learning, and a line for something
that isn't the search. If there's no plan by morning, the morning push asks for today's. After a rough day the next
list is smaller; after three rough days out of five a **A rough few days** card lists free and low-cost help.

None of this uses AI: the only AI is the morning coach, which now starts from your plan. If something you type reads
like thoughts of suicide or self-harm, a fixed card (written by a person) gives the 988 Suicide and Crisis Lifeline
(call or text 988) and 911, and offers to **pause the coach** for a week. A pause stops every push and question; the
daily run keeps finding and preparing roles. Pushes carry counts only, never your plan, names or how you felt.

The desktop rail and the phone bar show the same five places: Today, Roles, Applied, Progress and Inbox (redesign, 2026-12-09). Settings, Resume check, your letters, Applied elsewhere, Sync email, the theme and Sign out are in the account menu (the avatar on a phone). The work-search log and People are under Progress. Welcome and the check-in pages open as focused screens with one way back to Today. The old addresses (/leads, /stats, /skills, /emails) still work and forward to the new ones.

## Resume check (account menu > Resume check)

Every time you upload a resume, the app checks **your own file** (the one you send by hand, not the tailoring copy) the
way applicant tracking software and recruiters see it. No AI: it looks for what the ATS vendors document as breaking a
resume (a scanned PDF, tables, two columns, contact details only in the page header or a text box, letter-spaced
headings, pictures, files over 2.5 MB), possible typos (mark one fine and it won't come back), unusual section names,
missing dates, and words that show up in most of your saved roles but nowhere in your resume. Findings are grouped
**Fix first**, **Worth a look** and **Already right**; there is no score. Gaps, short jobs, length and missing figures are
never called faults. Today shows one card after a new upload until you open the page.

**Advanced review** (optional, on the button): four reviewers, one AI call each, run side by side on your own Claude or
Codex subscription (not on an OpenRouter key, which would bill per token): a recruiter skimming, a hiring manager for the
roles you saved, an editor on every bullet, and a career coach on how your story reads. Before it runs you see the token
estimate (tens of thousands of tokens, a few minutes); tick **Don't ask again** to skip that. Code keeps only findings that
quote a real line of your resume, drops any suggestion with a number your resume doesn't have, removes repeats, and
works out gaps itself. Each suggestion has **Copy**, **Use in tailoring** (the line goes into
`materials/context/resume-wording.md`, which tailoring reads, so tailored resumes use your approved wording; **Stop
using** takes it out) and **Not for me**. Nothing here edits your resume file. **What ATS and recruiters look for** is a
fixed guide written from the research.

## People you know (Work search > People, job pages)

**People you know on LinkedIn** on the People tab takes the `Connections.csv` from LinkedIn's own data export (Settings,
Data privacy, Get a copy of your data, Connections; LinkedIn emails a link). Upload it and jobsearchPal says when a role
is at a company where you know someone: "You know Dana Whitfield there" on Today and on tomorrow's role choices, the
names with their links on the job page, "Ask Dana about Harbor AI" in the evening plan (up to two), and the morning
coach can suggest a note. A newer file replaces the set; **Remove all** clears it. Connections are not work-search
activity: a note you send and log is.

A job page with no one known shows **Find someone there**: web searches for the hiring manager and a recruiter,
LinkedIn's people search for the company and their team page, all opened in your own browser, and a small form to add
someone you found (a link and a public email are optional). They are then known everywhere above.

**Look for people at your roles** (Settings > Daily run, off by default) adds a short step to the daily run for up to
two ready roles a day at companies where you know no one; each company waits three weeks before it's looked at again.
It searches public pages, saves each person with the page it saw them on ("found, not known yet"), never opens
LinkedIn, never guesses an email and never writes to anyone.

## The coach (on Today)

When the morning run's coach has run (Settings > Daily run > Coach), its part of **Today** (merged 2026-12-07; it was
the Your coach page; replies and follow-ups stay in To do): the coach's direction for the week in the greeting, **Where to aim** (today's picks with what each letter
leads with), **People who can help** (or an invitation to add people you know), **Getting ready** (interview prep
and things it put on a later day), then Worth checking, Skipped (undo) and Your plan for the week. People each have a
drafted note: **Send** opens it in Gmail, or your mail app through `mailto:`; **I sent it**, **Not now** (hidden for 3
days), **Dismiss** (never again), and **Edit** to change the note or add an address you found), prep for upcoming
screens, **Worth checking** (what it couldn't confirm) and the roles it skipped, each with **Undo**. A suggestion with an
address turns to sent on its own once your Sent mail shows a message to it. The To do list follows the coach's order.

## Settings page

Four tabs. The menu's Settings item opens **Setup** first, with a badge while a required step is missing.

| Tab | What you set |
|---|---|
| Setup | resume, contact details, job interests and job sites, notes about you, how your letters sound (the Letters page), agent sign-in, Gmail (see [Setup](setup.md)). |
| Email sorting | which sources are on, their order (↑ ↓), the model for each (OpenRouter's list comes with live prices), Jev's minimum confidence, the Ollama address. Each source has a **Test** button that sorts a sample email and shows the answer, time and cost, plus 30-day counts of emails sorted, cost and failures. |
| Email sorting: OpenRouter key | for Jev and OpenRouter. It's stored in `data/secrets.json` (owner-only) and never shown again. A key in `.env` wins. |
| Costs and limits | daily caps for tailoring, prep packs and drafts; the monthly budget for paid APIs; 30-day usage and cost by day. |
| Daily run | the agent (Claude Code or Codex CLI, with what's installed and signed in), what pays for its model (your subscription, or an OpenRouter key billed per token), and the model. Opus writes the best cover letters; Sonnet or Haiku go easier on usage limits. |

Choices are saved in `data/settings.json`. Nothing on the page needs a restart.

## The pal

A job search is hard work, and jobsearchPal talks like a friend who knows it. It is honest about the market
and on your side, and it never promises an outcome. The rules and the phrase bank are in [VOICE.md](../VOICE.md). They
draw on research about unemployment and job searching, kept in the palStack research library.

- **The morning.** The welcome fits how the search is going: someone wrote back, an interview, a quiet stretch, a
  Monday, the evening. Good news and roles ready to send come first. When it can, the welcome names what you
  actually did ("Yesterday you sent 3, and that counts").
- **Rejections.** When one comes in, the pal says so once and kindly ("one stone in a very big ocean"), then
  points to what's ready. Lists say "closed", and the count stays exact. A rejection is never sent as a phone
  push; the brief lists them together with "the closed ones need nothing from you".
- **The weekly minimum.** A quiet tracker that speaks only when you're short: "One more by Saturday covers this week."
- **The look.** Warm paper colours rather than clinical grey, a little morning light on the sidebar, and red kept for
  what is urgent: a benefits step due within two days (or overdue), or an appeal. Other dates, claim day included
  (a routine weekly step), are sunrise amber.
- **Celebrations.** The logo's sunrise grows into a horizon across the top of the dashboard. Each celebration
  plays once, and with Reduce Motion on you see the finished picture with no movement:
  - covering the week's minimum: light across the water
  - a new interview: the sun lifts with a ring of light
  - an offer: the full sunrise
  - your first application, then 10, 25, 50 and so on: a small note on what that took. Counted up, never a target
    or a streak, and only when the one that reached it went out this week.
- **The market, honestly.** On a quiet stretch, after a rejection, on a long search and once a month in the brief,
  one dated line about the market with its source. There are no figures in the copy. It comes from
  `autoapply/market.yaml`, which maintainers refresh after each monthly jobs report, and it hides itself after
  45 days.

## What helps a search

Beyond the tone, the pal offers a few things that research on job searching supports. Each one is optional, can
be put away for good, and sends no reminders. Nothing here counts visits or opens; the Progress page shows only counts
of what you did.

- **Your plan for the week.** A short card on the dashboard: which kinds of roles, which days, and one person to
  get in touch with. You write it; the dashboard and the morning brief show it back. "Not this week" is a fine answer.
- **Weekly goals.** On Sunday, set a few totals for the week (applications, and hours for reaching out, interview
  prep and learning) and pick your days; they're spread across those days, and you can change any day. Each day a
  *Today* card shows your share: applications and people you got in touch with count themselves, and the rest get a
  Done button. A short day is credit, never a red mark; what's left can move to your next day or simply go. Next
  Sunday the plan card shows one line about last week and a *Look back* button; the look-back itself (what you did
  next to what you planned, the days, and an optional note) opens in a pop-up you can close. After you plan the new
  week, a *Last week* button next to Edit keeps it one click away until the week ends. No streaks and no reminders; the plan never changes the daily run or your work-search count.
- **People you know.** Every ready role has an *Anyone you know there?* link. People you get in touch with go on
  the Work search page and are listed in your log as networking contacts. They count toward your weekly number
  only if you turn that on, because not every state accepts networking.
- **Fit first.** The daily run ranks roles on fit, never on reaching the weekly number. Fewer, better
  applications go further, and contacts and workshops can cover the week.
- **Titles close to yours.** Skills lists job titles that keep showing up in the roles found for you and share
  words with your search. After eight weeks on three titles or fewer, the dashboard offers them too. One click adds
  a title to the search.
- **Before the hard days.** In the first weeks of a search, and again around week eight, a card says honestly what
  a long search looks like and what helps on a bad day. You can write your own "When a hard day comes, I will…",
  and the pal shows it back the next time a rejection arrives.
- **Fifteen minutes on what matters to you.** Early in a search and before a first interview, the pal offers a
  short private reflection: pick up to three values and write a few lines about one. Prep packs link to it too.
- **A gentle return.** After a week or more with nothing done, the dashboard says "Welcome back" and shows what's
  ready and one to-do. The rest stays folded away until you want it.

The dashboard shows at most one of these cards at a time, so the page never piles up.
