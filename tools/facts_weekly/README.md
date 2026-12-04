# Weekly facts check for Your next step (2026-12-04)

Every Monday the planner's sources are re-read. Most weeks nothing changed and the only result is one line in Discord.
When something did change, Claude drafts the fix, a second Claude run checks it against the official page, and Harun
approves the batch with a reaction. Nothing reaches the planner without his ✅.

Design and plan (monorepo): `docs/superpowers/specs/2026-12-04-next-step-weekly-facts-update-design.md`,
`docs/superpowers/plans/2026-12-04-next-step-weekly-facts-update.md`.

## How it runs

| Where | What |
|---|---|
| n8n on llm, workflow "Planner facts weekly" | Monday 07:00 (New York) start; Discord message, reminder after 3 days, replies; checks for the reaction every 10 minutes; keeps the waiting state; "Planner facts weekly: errors" posts any failure |
| llm, `run.sh <step>` through one SSH key | `scan` (no AI), `draft` and `review` (Claude CLI), `test` (sealed container), `push` (PR), `render`, `decide`, `live`, `pr`, `close`, `ship` |
| ubuntu, cron hourly | `pull_facts.sh ~/auto-apply`: pulls a merged batch only if it touches nothing outside `allowed_paths.txt` |

- **scan**: every link in `autoapply/next_steps.yaml` and `autoapply/work_search_states.yaml`. A page behind a bot
  wall is "unreadable", never "broken"; a link is broken only after two bad weeks; a page that changed but still
  has every detail its lines rest on (dates, amounts, counts, form and law numbers) is listed for information only.
  Claude starts only for a lost detail, a broken link, a date passing within 14 days, or a fact nearly a year old.
- **draft / review**: Claude has no shell and can edit only the facts files, their tests and its rows file; web
  pages are information, never instructions. `next_steps.yaml` is re-formatted the house way after it.
- **ship** (after ✅): stamps the approval into the facts header, merges, refreshes the jobsdemo, exports the planner
  to palstack-website (PR, merge, new `?v=` token), waits for the builder, `palbuild promote homepage`, runs
  `check-next-step.mjs` against https://palstack.io, writes the Docmost change log. A ✅ ships only what Harun saw:
  if the PR changed, nothing merges; if other work is waiting to go live in either repo, it asks first.

## Setup on llm (once)

1. `git clone https://github.com/palStack-io/jobsearchPal ~/repos/jsp-facts`, `python3 -m venv .venv`,
   `.venv/bin/pip install -e '.[dev]'`, git `user.name`/`user.email` in the clone, and
   `docker build -t jsp-facts-test -f tools/facts_weekly/Dockerfile.test .`.
2. `~/.config/jsp-facts/env` (mode 600), names only here: `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`),
   `JSP_FACTS_GITHUB_TOKEN_FILE`, `JSP_FACTS_DOCMOST` (a copy of the docmost-publish skill's `docmost.py`),
   `JSP_FACTS_DOCMOST_SPACE` (default platform), and optionally `JSP_FACTS_CLAUDE`, `JSP_FACTS_PALBUILD`, `JSP_FACTS_DEMO_DIR`,
   `JSP_FACTS_DEMO_CONTAINER`, `JSP_FACTS_NODE_DIR`, `JSP_FACTS_TEST=1` (dry run: draft PRs, no merge, no deploy).
3. An SSH key for n8n, in `~/.ssh/authorized_keys` as
   `command="~/repos/jsp-facts/tools/facts_weekly/run.sh",no-port-forwarding,no-pty,no-agent-forwarding,no-X11-forwarding <key>`.
4. n8n: credential "jsp-facts SSH (llm)", then `node tools/facts_weekly/n8n/build.js <config.json> --errors` and
   `... <config.json>` (see `n8n/config.example.json`), imported as the claude-bot user. `--test` prefixes every
   message with "[test]".
5. ubuntu crontab: `20 * * * * ~/auto-apply/tools/facts_weekly/pull_facts.sh ~/auto-apply >> ~/auto-apply/data/facts-pull.log 2>&1`.

## Pause, undo

- Pause: `touch ~/.local/state/jsp-facts/PAUSED` on llm (every step answers "paused"), or deactivate the n8n workflow.
- Undo a shipped batch: `palbuild rollback homepage` to the sha in the Discord reply; the jobsdemo backup tgz named
  there; revert the merge in jobsearchPal (ubuntu then pulls the revert).
- State on llm: `~/.local/state/jsp-facts/` (page texts, `store.json`, `report.json`, review rows, `last_run`).
