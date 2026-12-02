# Setup

Two ways in: a plain Linux install with systemd and cron, or Docker (one image with everything, the simplest). Either
way, most of the setup happens afterwards on the dashboard's **Setup** page.

## On a Mac or Windows PC (about 15 minutes)

No server needed: your own computer works, as long as it's awake when the morning run starts (6:30 on weekdays, or
press **Run now** on the dashboard whenever you like).

1. Install **Docker Desktop** from [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop/)
   and **open it**. Wait until the whale icon in the menu bar (Mac) or system tray (Windows) stops animating:
   if Docker Desktop isn't running, the commands below just wait with no message.
2. **Mac, Linux, or Windows in its Ubuntu (WSL) terminal:** open Terminal and paste one line:
   ```
   curl -fsSL https://raw.githubusercontent.com/palStack-io/jobsearchPal/main/scripts/get.sh | bash
   ```
   It checks Docker is running, downloads jobsearchPal into `~/jobsearchPal`, starts it and opens the dashboard
   (`JSP_DIR` changes the folder, `PORT` the port). Running it again updates it and leaves your files alone.

   **Windows in PowerShell**, or if you'd rather do it by hand:
   ```
   git clone https://github.com/palStack-io/jobsearchPal.git jobsearchPal
   cd jobsearchPal
   docker compose up -d
   ```
   No `git`? Download the ZIP from the GitHub page (Code, then Download ZIP), unzip it, and run the last two lines
   inside that folder.
3. Open [http://localhost:8787](http://localhost:8787), create your account, and the welcome steps take it from
   there: your resume (Word or PDF), a few details, the roles you want, your AI (ChatGPT Plus or Claude Pro), and
   optionally your email.
4. Keep it running in the morning. **Mac:** System Settings, Battery (or Energy), "Prevent automatic sleeping when the
   display is off" while plugged in. **Windows:** Settings, System, Power, set Sleep to Never when plugged in. Or skip
   this and press Run now when you sit down.

Stopping it: `docker compose down` in the same folder. Updating: the one-line command again, or `git pull` and
`docker compose up -d`.

## On a Linux server (about 30 minutes)

You need an always-on Linux box (Ubuntu 24.04 tested), **either** a Claude subscription (Pro or Max,
for Claude Code) **or** a ChatGPT subscription (Plus or Pro, for the Codex CLI), and ideally
[Tailscale](https://tailscale.com) so the dashboard is reachable only from your devices. Email sorting
can also use an OpenRouter key or a local Ollama model.

| You have | Daily run | Email sorting |
|---|---|---|
| Claude subscription | Claude Code | Claude (Haiku) |
| ChatGPT subscription | Codex CLI | Codex |
| Either, plus an OpenRouter key | as above | Jev or any OpenRouter model first, the subscription as backup |
| Either, plus a GPU or spare CPU | as above | a local Ollama model, nothing leaves the server |
| Only an OpenRouter key | Claude Code (Anthropic models) or Codex CLI (most models) on the key | Jev or any OpenRouter model |

The OpenRouter route for the daily run follows OpenRouter's own guides: Claude Code talks to its
Anthropic-compatible endpoint, and Codex uses it as a custom provider. Each run's real cost is read from
the key's usage before and after, and the run is skipped once the month's budget is reached.

1. Clone this repo to `~/auto-apply` on the server and run `bash scripts/install.sh`
   (`AGENT=codex bash scripts/install.sh` for Codex).
2. Start the dashboard (`autoapply serve`) and use its **Setup** page (see Docker below for the steps), or
   copy the examples and fill them in:
   - `config.example.yaml` → `config.yaml` (boards to watch, title keywords, dashboard host,
     work-search label and weekly minimum)
   - `profile.example.yaml` → `profile.yaml` (your contact details and standard answers)
   - `.env.example` → `.env` (`REVIEW_URL`, Gmail app password)
3. Put your files in `materials/` (see `materials/README.md`), and write `CLAUDE.local.md` with
   personal facts the agent should use (the same file works for Codex): work authorization, titles and dates, pay asks, location
   preferences, how to name files. Both are gitignored.
4. Sign in once: `claude` in the folder (sign in and trust it), or `codex login`.
5. `pytest` to check the form filler, then `bash scripts/daily.sh` for a first run.
6. Start the dashboard as a service and schedule the daily run:
   ```
   cp scripts/autoapply-review.service ~/.config/systemd/user/
   systemctl --user enable --now autoapply-review
   sudo loginctl enable-linger $USER
   crontab -e   # add the line from the top of scripts/daily.sh
   # If you turn on Settings > Daily run > Coach checks in, add an evening line too (your evening time):
   # 0 20 * * * cd ~/unemploymentPal && .venv/bin/autoapply evening --push >> data/cron.log 2>&1
   ```
7. Open `REVIEW_URL`, create your account (email and password), and sign in on each device. On the **Settings**
   page, pick the daily-run agent and model and the email-sorting order.
8. Optional, on your laptop: `bash scripts/mac-setup.sh <ssh-host>` installs `autoapply-finish`.
9. Optional, **Finish it here** (needs Docker on the server): `docker compose -f docker-compose.finish.yml up -d` in
   `~/auto-apply`, then on the Setup page press **Check and turn it on** under "Finish applications in the browser".
   It starts two small containers: a browser on a virtual screen, and the proxy that is its only way out (web ports
   80 and 443, never a home, tailnet or Docker address). Their ports listen on this machine only (9222 and 5900;
   change them with `FINISH_CDP_PORT` and `FINISH_VNC_PORT` in `.env`). If Docker says the address pools are used
   up, or the ranges clash with a network you have, set `FINISH_INNER_SUBNET` and `FINISH_EGRESS_SUBNET` in `.env`.
   Update it with the app: `docker compose -f docker-compose.finish.yml pull && docker compose -f
   docker-compose.finish.yml up -d`. Turn it off: `docker compose -f docker-compose.finish.yml down` and set
   `finish: {on_server: false}` in `config.yaml`.

Updating later: `git pull && .venv/bin/pip install -e . && systemctl --user restart autoapply-review`.

Resume PDFs set in a wider, plainer font than your Word file? Most resumes use Calibri or Cambria, which Linux
doesn't have. Installs from before December 2026 need their free stand-ins (same letter widths, so lines and page breaks match):
`sudo apt-get install -y fonts-crosextra-carlito fonts-crosextra-caladea`. The Docker image has them.

Pick how your tailored resumes look (Navy, Teal band, Slate or your own layout, plus your own colour if you like) on
the Setup page under **Base resume**; **Preview with my resume** shows your resume in that look before you save it.
Only **Save look** keeps it (the page says "Not saved yet" until you do), and it applies to resumes made from then on.
To bring the applications you haven't sent yet into the new look, press **Remake the waiting resumes and letters**:
it lays out the text already written for each one again (no rewriting, a few seconds each); sent ones stay as they
went out, and a remade letter carries today's date. It uses your current base resume, so anything you changed there
since (outside the tailored parts) shows up too; one that no longer fits its page limit is left as it was and named.

If a posting is taken down before you send it, filling or submitting stops with "This posting is closed. The company
took it down; nothing was sent." (a 404, or the board's own "job not found" / "no longer open" page).

## Docker (alternative to steps 1, 4 and 6)

One image has Python, Playwright's Chromium, LibreOffice and both agent CLIs, so nothing else gets
installed on the host. Your files stay in the repo folder, which is mounted into the containers.

```
git clone https://github.com/palStack-io/jobsearchPal.git ~/auto-apply && cd ~/auto-apply
docker compose up -d                        # dashboard + the daily scheduler (pulls the published image)
# then sign in to Claude or ChatGPT on the dashboard's Setup page (or: docker compose run --rm web claude)
docker compose --profile finish up -d       # optional: Finish it here; then Setup, "Finish applications in the browser"
```

If `docker compose up` says "all predefined address pools have been fully subnetted" (a host with many Docker
networks), give the networks small ranges of their own in a `docker-compose.override.yml` next to
`docker-compose.yml`, for example:

```
networks:
  default: {ipam: {config: [{subnet: "10.251.19.48/28"}]}}
  finish-inner: {ipam: {config: [{subnet: "10.251.19.32/28"}]}}
```

Then open `http://localhost:8787/` (or `http://<server>:8787/` with `BIND` set, below). A fresh install opens
**Create your account** (email and password; sign-in is required from then on), then **six welcome steps**, one
short screen each, every one with **Skip**:

1. **Your situation**: **I was laid off** (or told I will be), **I'm thinking about a change**, or **Just looking**.
   The first two ask a few questions (your last day, state, when your health cover ends, age band, employer size, and
   what you have: severance, a 401(k), stock options...) and put dated steps on your to-do list, each with the rule
   behind it: file the claim, the 60-day health window (COBRA is backdated), severance review time, 401(k) rollover.
   A plan made at [palstack.io/next-step](https://palstack.io/next-step) can be brought in as its file or code; it
   fills in the questions. Just looking adds no steps. Later, **Settings > Something changed?** reopens these choices,
   plus **I'm working again**, and shows every change on a confirm screen before saving anything. The dashboard offers
   it once, quietly, when it sees a sign: an email from your state's unemployment agency while you aren't claiming, or
   three weeks with no applications. **Not now** puts that line away. Stats shows your plan's progress (steps done of
   steps, and the next three); it is counted on your computer and never sent anywhere.
2. **Your resume**, as a Word file or a PDF (see [Your resume](#your-resume) below).
3. **About you**: name, email, city, and **"Are you claiming unemployment benefits?"** No: jobsearchPal stays a
   job-search helper, with no Work search page and no weekly count. Yes: pick your state, and its weekly rule is used
   (see [Unemployment help](unemployment.md)). Both come pre-filled when step 1 already knows them.
4. **What you're looking for**: job titles, and US roles only.
5. **Connect your AI**: sign in with ChatGPT (open a link, enter a code) or paste a Claude token (the step shows the
   one command to install Claude Code). **Show me how: ChatGPT** and **Show me how: Claude** open numbered steps with a
   picture of each screen. Not ready? **Skip for now**; nothing is prepared until an AI is connected.
6. **Your email** (optional): Gmail, iCloud or Yahoo with an app password. **Show me how, step by step** walks through
   turning on Google's 2-Step Verification and making the password, with links to both pages.

The last screen says what's still missing, if anything, and offers **Run it now**. On the dashboard, a **Getting started**
list ticks itself as each part is done (resume, details, job titles, AI, email, your first application sent) and goes
once everything needed is done, or when you hide it. The first visit to Today, a job's page, Work search, People and the
resume check plays a short tour; **?** beside the page's heading plays it again. The first time an application is ready
to send, a card on Today walks through opening it, checking it and pressing Submit yourself. An install that was
already set up before these arrived (2026-12-02) starts with every tour marked as seen. What you've been shown is kept
in `data/guide.json`; deleting it shows everything again. Everything the welcome steps set,
and much more, lives on **Settings > Setup**, which keeps the full version of each step:

1. **Base resume**: upload your resume (Word or PDF). Tailored resumes are built from it.
2. **Contact details and standard answers** (prefilled from the resume), saved to `profile.yaml`.
3. **Job interests**: titles to look for and skip, US-only, the levels you want (entry, mid, senior, lead,
   manager: read from the title, so "Data Engineer" is mid-level), companies to watch (paste careers-page URLs from
   Greenhouse, Lever, Ashby, Workable or SmartRecruiters) and job sites, saved to `config.yaml`.
4. **About you** (optional, recommended): roles and level, pay ask, where you'll work, work authorization,
   what to emphasize and avoid, saved to `materials/context/setup.md`.
5. **Agent sign-in**: right on the page (paste a Claude token, or sign in with ChatGPT through a link and code); see
   [Signing in to your AI subscription](#signing-in-to-your-ai-subscription) below.
6. **Email** (optional): Gmail, iCloud or Yahoo with an app password, tested before it's saved, for job alerts, replies
   and the brief. Best is one address for the whole search. Other addresses you apply from: list them under
   **Other addresses** and forward them to the main inbox (steps shown per provider), or connect up to three as extra
   inboxes. Outlook.com and Hotmail can only be forwarded: Microsoft turned off app passwords for them in September 2024.

![Setup](setup.png)

### Your resume

Tailoring edits your base resume in place, so it needs one plain shape: an upper-case headline and section headings,
skills as "Label: list", and roles as "Title | Employer" with the dates on the same line and bullets under them. That
shape is also what screening software (applicant tracking systems) reads best.

If yours isn't in that shape, or you only have a PDF, your own AI rebuilds it once:

- It uses only what's in your resume: **every number in the rebuild must already be in your original**, or nothing
  changes and you're told why.
- Your original is kept beside it as `<Name> Resume - Original.docx` (or `.pdf`) in `materials/`.
- The Setup page shows **We rebuilt your resume…** with both files. Read it, then press **It looks right**.
- Not connected to an AI yet? It waits, and runs as soon as you connect one (the AI step, **Do it now** on Setup, or
  the next daily run).

A scanned PDF (a picture of a resume) has no text to read: upload the Word version instead.

Until steps 2 and 3 are done, the daily run does nothing. The Setup page writes the same files you could edit
by hand, so either way works; keys it saves go to `data/secrets.json` (owner-only), and `.env` wins over them.

- **Dashboard:** port 8787 on `127.0.0.1` by default. Add `BIND=<your Tailscale IP>` to `.env` to
  reach it from your phone.
- **Schedule:** `DAILY_AT=06:30`, `DAILY_DAYS=1-5` and `TZ=America/New_York` in `.env` (these are
  the defaults). Output goes to `data/cron.log` as before.
  With **Coach checks in** on (Settings > Daily run), the same scheduler also runs the evening check-in at the time
  set there; no restart needed.
- **Your user id:** the containers run as uid 1000 so files in the folder stay yours. If `id -u`
  says otherwise, add `APP_UID` and `APP_GID` to `.env`.
- **Updating:** `git pull && docker compose pull && docker compose up -d`. The image is published for amd64 and
  arm64 (Raspberry Pi 5, Apple silicon and ARM cloud machines) at `ghcr.io/palstack-io/jobsearchpal`; set
  `JSP_VERSION=1.1.0` in `.env` to stay on one release, or build your own with `docker compose up -d --build`.
- **Logins** live in the `agent-home` volume, so a rebuild keeps them.

### Signing in to your AI subscription

The daily run uses the Claude or ChatGPT plan you already pay for, through Claude Code or Codex inside the
container. You sign in once; the dashboard and the morning scheduler share the login. Your server does not need a
screen or a browser: every way below gives you a link to open on your laptop or phone.

**Easiest: on the dashboard.** The Setup page (step 5) and **Settings > Daily run** have a sign-in card:

- **Claude:** on any computer with Claude Code (your laptop is fine), run `claude setup-token`, sign in, and paste
  the token into the card. It's checked with one tiny call, saved in `data/secrets.json` (owner-only) and used by
  every run, the scheduler included.
- **ChatGPT:** press **Sign in with ChatGPT**. The card shows a link and a code; open the link on any device and enter
  the code. Codex keeps the login in the `agent-home` volume.

Or from a terminal on the server:

**Claude (Pro or Max), either way:**

- **Sign in inside the container.** `docker compose run --rm web claude`, type `/login`, open the link it prints,
  sign in, paste the code back, then trust the `/app` folder and quit. The login is kept in the `agent-home` volume.
- **Or a long-lived token in `.env` (good for servers).** Run `docker compose run --rm web claude setup-token`,
  open the link, sign in, and copy the token it prints into `.env` as `CLAUDE_CODE_OAUTH_TOKEN=...`. Then
  `docker compose up -d` so both containers pick it up. Nothing depends on the volume, and the Setup page counts it
  as signed in. Treat the token like a password.

**ChatGPT (Codex):** `docker compose run --rm web codex login --device-auth`, open the link it prints on any device
and enter the code. (Plain `codex login` waits for a browser on the server itself, which a container doesn't have.)
Copying `~/.codex/auth.json` from a machine where you're signed in also works.

**Pay-per-use or local instead:** an OpenRouter key on the Settings page, or a local Ollama model, needs no
sign-in at all.
- **Updating:** `git pull && docker compose restart`. Code runs from the mounted folder; rebuild
  (`docker compose up -d --build`) only when dependencies change.
- Codex sign-in on a headless box: sign in on a laptop and copy `~/.codex/auth.json` in with
  `docker compose cp ~/.codex/auth.json web:/home/app/.codex/auth.json`.
