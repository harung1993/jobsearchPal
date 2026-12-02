# FAQ

**Does it apply to jobs for me?** It finds roles, tailors your resume and cover letter, and works out every answer
on the real form. When you open an application (**Open it ready to send**), the form fills in a browser on your
server while you watch; you answer any captcha, put in the code the site emails you (it shows up beside the form when
your email is connected), and press Submit yourself. `autoapply-finish` on your laptop does the same in Chrome.

**Does my computer, or Claude desktop, need to be on?** On a server, no: the daily run is started by cron (or
the Docker scheduler) there and runs the agent CLI headless. On your own Mac or Windows PC, it needs to be awake at
6:30 on weekdays, or press **Run now** whenever you sit down. Claude desktop never needs to be open.

**Can I run it on a Mac or Windows PC?** Yes, with Docker Desktop: see [Setup](setup.md#on-a-mac-or-windows-pc-about-15-minutes).

**My resume is a PDF, or a Word file in my own layout.** Upload it as it is. Your AI rebuilds it once in the plain
format tailoring uses, keeps your original, adds nothing that isn't in it, and you check it first. See
[Your resume](setup.md#your-resume).

**I'm not on unemployment.** Answer no in the welcome steps. jobsearchPal then stays a job-search helper: no Work
search page, no weekly count, no claim-day reminders.

**Does it watch LinkedIn?** Through your LinkedIn job-alert emails only (see
[Where jobs come from](how-it-works.md#where-jobs-come-from)). Add more alerts with tight filters to widen it.

**Can it use my LinkedIn connections?** Yes, from a file you give it: LinkedIn's data export has a `Connections.csv`
(Settings, Data privacy, Get a copy of your data). Upload it on Work search > People. jobsearchPal never logs in to
LinkedIn or reads it; the file holds your connections' names, companies, titles and, for some, an email. It stays on
your computer. Only people at a company the coach is looking at, three at most, go to your AI.

**Which AI does it use, and what does it cost?** Whatever you turn on in Settings: your Claude or ChatGPT
subscription covers the daily run and email sorting at no extra cost (it does count toward your plan's
usage limits). Jev, OpenRouter models and a monthly budget cap are optional.

**How do I make the cover letters sound more like me?** Settings, then **How your letters sound**: pick a
tone, an opening and a length (each shows an example), list words to never use, and paste a letter you liked.
**Show these with my resume** writes the examples once from your own resume, for your latest application (one
small AI call, saved; only facts from your resume), so you see each style with your own work.
To fix one letter, open the application and use **Rewrite this letter** on its Cover letter tab.

**Submit is greyed out.** Something in *Fix before you submit* needs you: usually a required question, a
consent, or a document check. Answer it and press **Save and refill**. Optional questions can stay blank.

**Will it apply to the same job twice?** No. A role you applied to, or filled a form for, is never offered again,
whether the run found it, you logged it by hand, or it came in from your old tracker. The same role is matched by
company and title (so "Sigma Computing, Inc." and a job board's "sigmacomputing" are one company) or by the posting
link. Other roles at a company you applied to come back after 90 days (`reapply_after_days` in `data/settings.json`;
0 keeps the whole company off for good).

**Do I still need my Google Sheet?** No. Import it once with **Bring in your old tracker** on the Dashboard, then log
anything you send outside the tool with **Log one you sent elsewhere**. **Download CSV** gives you a spreadsheet
copy whenever you want one.

**A reply was filed wrong.** Change it on the Emails page. Your choice is kept through later syncs and
`sync-email --rebuild`.

**What does "Coach checks in" send, and who sees how I felt?** One push an evening (and a morning one only if there's
no plan yet), with counts only. Your plan and your Rough/OK/Good answers stay in this install's database; the morning
coach sees only whether yesterday was rough, never the words. The crisis card uses a word list: it can miss things and
can show by mistake. Either way, 988 is there by call or text, any time.

**What does the resume check's advanced review send, and what does it cost?** Your resume's text, the titles of
roles you saved, and up to five of those postings (trimmed), to your own Claude (Sonnet) or Codex, four calls run side
by side, only when you press the button. It counts against your subscription's limit: the page shows the estimate
first. It isn't offered on an OpenRouter key, and the demo never runs it. The free check uses no AI at all.

**How do I see a page's tour again, or stop the tours?** Press **?** beside the page's heading. A tour plays once per page
on its own; **Skip the tour** (or Esc) ends it and it won't come back unless you press **?**. Deleting `data/guide.json`
shows every tour and the Getting started list again.

**How do I update?** `git pull`, then restart the dashboard (see [Setup](setup.md)). Your
`config.yaml`, `profile.yaml`, `.env`, `CLAUDE.local.md`, `materials/` and `data/` are gitignored, so an update
never touches them.
