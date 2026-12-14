<p align="center">
  <img src="packaging/icon-512.png" width="96" alt="The jobsearchPal sunrise mark">
</p>

<h1 align="center">jobsearchPal</h1>

<p align="center">
  <strong>Your job search, and the unemployment paperwork if you have it.</strong><br>
  An assistant on your own computer that prepares your applications. You press Submit.
</p>

<p align="center">
  <a href="https://github.com/palStack-io/jobsearchPal/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/palStack-io/jobsearchPal?label=release&color=3fb3a5"></a>
  <a href="LICENSE"><img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-3fb3a5"></a>
  <img alt="Mac, Windows and Docker" src="https://img.shields.io/badge/runs%20on-Mac%20%C2%B7%20Windows%20%C2%B7%20Docker-555">
  <a href="https://discord.gg/mcgcp7RdYs"><img alt="Discord" src="https://img.shields.io/badge/chat-Discord-555"></a>
</p>

<p align="center">
  <a href="https://github.com/palStack-io/jobsearchPal/releases/latest/download/jobsearchPal-mac-apple-silicon.dmg"><img alt="Download for Mac" src="https://img.shields.io/badge/Download%20for%20Mac-Apple%20silicon-3fb3a5?style=for-the-badge"></a>
  &nbsp;
  <a href="https://github.com/palStack-io/jobsearchPal/releases/latest/download/jobsearchPal-windows-setup.exe"><img alt="Download for Windows" src="https://img.shields.io/badge/Download%20for%20Windows-10%20and%2011-3fb3a5?style=for-the-badge"></a>
</p>

<p align="center">
  <a href="#get-it">Get it</a> &middot;
  <a href="#the-desktop-app">Desktop app</a> &middot;
  <a href="#send-to-pal-the-browser-extension">Browser extension</a> &middot;
  <a href="#documentation">Docs</a> &middot;
  <a href="https://palstack.io/labs/jobsearchpal">palStack.io</a>
</p>

<p align="center">
  <img src="docs/images/app-today.png" alt="Today in the jobsearchPal app: the next move first, then today's three roles" width="920">
</p>

## What it does

Every weekday morning, an AI agent on your own subscription ([Claude Code](https://claude.com/claude-code) or OpenAI's
[Codex CLI](https://github.com/openai/codex)) gets the day ready:

- **Finds and prepares roles.** It picks the best few fits, tailors your resume and cover letter, and fills in the real
  application form. **It never presses Submit:** you review each one and send it yourself.
- **Coaches you.** Today opens with your next move, then the coach's three steps in order: who wrote back, what's ready
  to send and who could help, with notes drafted for you to send.
- **Keeps the paperwork, if you're claiming.** Your state's work-search log fills in as you go, with the emails and
  screenshots as proof, plus reminders for claim day and RESEA meetings. All 50 states, DC, Puerto Rico and the US
  Virgin Islands.
- **Reads your job email** (read-only), files every reply and writes an interview prep pack when one comes in.

It runs on your own computer: no tracking, no ads, nothing sold. Your resume and email go only to the AI you connect.
jobsearchPal is part of
[palStack.io](https://palstack.io) Labs. [Every feature, in full](docs/features.md).

## What it will not do

- **Submit for you.** There is no submit command; the only Submit is yours, on the review page.
- **Answer consents or self-ID questions for you.** Only answers you saved yourself are filled in, highlighted for you to check.
- **Get past bot checks.** No captchas, no verification codes, no logins, no new accounts.
- **Apply on Workday and other account sites.** Those get everything prepared and are marked "apply by hand".

More: [Privacy and permissions](docs/privacy-and-permissions.md).

## Get it

| | For | How |
|---|---|---|
| **[The desktop app](#the-desktop-app)** | Most people | Download for Mac or Windows and open it. No terminal, no Docker. |
| **[Send to Pal](#send-to-pal-the-browser-extension)** | Adding any job you find | An optional browser extension (Chrome, Edge, Safari, Firefox) that works with the desktop app or a server. |
| **[A server](docs/setup.md)** | An always-on machine | One line with Docker: `curl -fsSL https://raw.githubusercontent.com/palStack-io/jobsearchPal/main/scripts/get.sh \| bash` |

You need a Claude (Pro or Max) or ChatGPT (Plus or Pro) subscription. The welcome steps take you through the rest:
your resume, the roles you want, your AI and, if you like, your email. Every step has Skip and **Show me how**.

Good to know:

- **It runs while your computer is on.** On a laptop that sleeps through 6:30am, press **Run now** when you sit down.
- **Email** is Gmail, iCloud or Yahoo (read-only, with an app password). Outlook and Hotmail need forwarding.
- **Forms are filled in Chrome or Edge,** so one of them needs to be installed.
- **It's young.** It's used every day by its author, but expect rough edges. All the limits: [Every feature](docs/features.md#status-and-limits).

## The desktop app

<p align="center"><img src="docs/images/app-ask.png" alt="Ask, open over Today: ask about your search or paste a job link" width="820"></p>

| | Mac | Windows |
|---|---|---|
| **Download** | [jobsearchPal for Mac](https://github.com/palStack-io/jobsearchPal/releases/latest/download/jobsearchPal-mac-apple-silicon.dmg) | [jobsearchPal for Windows](https://github.com/palStack-io/jobsearchPal/releases/latest/download/jobsearchPal-windows-setup.exe) |
| **For** | Apple silicon (M1 and later) | Windows 10 and 11, 64-bit |
| **Install** | Open the `.dmg`, drag jobsearchPal to Applications | Run the installer (just for you, no admin rights) |
| **Signed** | Yes, and notarized by Apple | Not yet: on "Windows protected your PC", choose **More info**, then **Run anyway** |

- **Lives in the menu bar** (by the clock on Windows), opens in its own window, and runs the morning run while your
  computer is on. Closing the window leaves the run going.
- **Sets up your AI from the app.** The Setup page downloads Claude Code and signs you in with your Claude
  subscription. Codex (ChatGPT) works too.
- **Your files are easy to find** in `Documents/jobsearchPal`. Forms are filled in your own Chrome or Edge.
- **Coach** (<kbd>⌘K</kbd> or <kbd>Ctrl K</kbd>) is a mentor that speaks first, with no AI: once a day at most, a kind
  word and one small step when something happens (a no, a quiet stretch, an interview, your work-search week midweek), each
  with the study or agency page behind it. It opens on your week, tips from your own record and a tip for today, and answers
  questions from your record: who to follow up with, what to apply to, how your claim week stands. Paste a job link and it
  gets the application ready. Optional: chat with your coach on your own AI (Claude, OpenAI, OpenRouter or Ollama).

Checksums are on each [release](https://github.com/palStack-io/jobsearchPal/releases/latest). More:
[The desktop app](docs/desktop-app.md).

## Send to Pal: the browser extension

<p align="center"><img src="docs/images/extension.png" alt="Send to Pal open over a job posting, with the role, company and location read from the page" width="820"></p>

Found a job on LinkedIn, Indeed, Glassdoor or a company's careers page? Press **Send to Pal** (or <kbd>Alt Shift P</kbd>)
and it lands in your Roles, starred. On a search page, tick the ones you want and send them all.

- **It reads only the page you press it on**, in your own signed-in browser. It never browses, scrolls or signs in to a
  job site for you.
- **Only a browser with your code can send.** The code can add roles, nothing else; wrong codes are limited, and a new
  code locks the old one out.
- **Set it up** from **Roles > + Add job > Send from your browser**: download it, add it to Chrome, Edge, Safari or Firefox, then give it your
  jobsearchPal's address and the connection code. On another computer, use the address that computer reaches it at.

| Browser | How to add it |
|---|---|
| **Chrome, Edge** (and other Chrome-based browsers) | Download it from the setup page and load it in `chrome://extensions` (`edge://extensions`) with Developer mode on. It isn't in the Chrome Web Store yet. |
| **Safari** on a Mac | Download [Send to Pal for Safari](https://github.com/palStack-io/jobsearchPal/releases/latest/download/send-to-pal-safari.zip), open it once, then tick it in Safari > Settings > Extensions. Apple has checked it. |
| **Firefox** | Get [Send to Pal on Firefox Add-ons](https://addons.mozilla.org/firefox/addon/send-to-pal/) and press Add to Firefox. Mozilla has checked it. |

Step by step: [Send to Pal](docs/browser-extension.md).

## A look around

| | |
|---|---|
| <img src="docs/images/app-progress.png" alt="Progress: where your applications went, as a flow from sent to offers"> | <img src="docs/images/app-work-search.png" alt="The work-search log, with this week's count and the next deadline"> |
| **Progress.** Where your applications went, from sent to heard back, interviews and offers. | **The work-search log.** This week's count against your state's rule, and the proof to download. |
| <img src="docs/images/app-dark.png" alt="Roles in dark mode"> | <p align="center"><img src="docs/images/phone-today.png" width="200" alt="Today on a phone"> <img src="docs/images/phone-dark.png" width="200" alt="Progress on a phone, dark"></p> |
| **Roles,** best fit first, in light or dark. | **In your phone's browser** (with a server install), with the same five places. |

The pictures use fictional demo data; `python3 scripts/screenshots.py` makes them again.

## Documentation

| Guide | What's in it |
|---|---|
| [Every feature](docs/features.md) | everything it does, and its limits today |
| [The desktop app](docs/desktop-app.md) | the Mac and Windows app: the menu, the window, where things live, building it |
| [Send to Pal](docs/browser-extension.md) | the browser extension: setting it up in Chrome, Edge, Safari or Firefox, what it reads, its code |
| [Setup](docs/setup.md) | the server install (Docker or plain), the welcome steps, updating |
| [How it works](docs/how-it-works.md) | the morning run step by step, where jobs come from, email sorting, interview prep |
| [The dashboard](docs/dashboard.md) | every page, the Settings tabs, the pal's voice |
| [Unemployment help](docs/unemployment.md) | the work-search log, your state's rules, claim and RESEA reminders |
| [Costs and limits](docs/costs-and-limits.md) | daily caps, the monthly budget, what a morning costs in tokens |
| [Privacy and permissions](docs/privacy-and-permissions.md) | what it will not do, and what each piece you turn on can reach |
| [FAQ](docs/faq.md) | common questions |
| [Development](docs/development.md) | running it from a checkout, commands, code layout |

Just lost your job, or thinking about leaving? **[Your next step](https://palstack.io/next-step)** shows what to do and
by when, with nothing to install.

## Contributing

Code contributions are paused while we work out how to review AI-assisted changes well. Issues are very welcome,
especially corrections to a state's rules (with the agency link), forms that fail to fill, and reply-sorting mistakes
(share the subject and sender, never the body). Please keep personal data out of issues; use `scripts/demo-data.py`.
Questions: [Discord](https://discord.gg/mcgcp7RdYs). Security problems: report privately, see
[SECURITY.md](https://github.com/palStack-io/.github/blob/main/SECURITY.md).

## License

**AGPL-3.0** (version 3 or later). Use it, change it, run it for yourself. If you run a changed version as a service
for other people, share your changes under the same license. For commercial use without the AGPL's obligations,
contact support@palstack.io. Releases before 1.0 were published under the MIT license and stay available under it.

Copyright (C) 2026 Harun Gunasekaran.
