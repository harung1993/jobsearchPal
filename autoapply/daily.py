"""The morning run (`autoapply daily`), in Python since 2026-12-02 so it runs the same on Mac, Windows and Linux.

A step-for-step port of scripts/daily.sh, which is now a two-line wrapper around this. tests/test_daily_port.py runs
both against the same fake `autoapply`, `claude` and `codex` and compares every call, the day's notes and the log.

Each `autoapply` step still runs as its own process (this same program: `python -m autoapply.cli`, or the app's own
executable), so a crash in one step never takes the run down, exactly as before. Agents get argument lists, never a
shell. Environment it reads, as daily.sh did: AUTOAPPLY_TRIGGER (cron or manual), AUTOAPPLY_JOB, AUTOAPPLY_LEAD,
AUTOAPPLY_LETTER, AUTOAPPLY_PEOPLE, AUTOAPPLY_PREP_ONLY, AUTOAPPLY_PICKS, NTFY_TOPIC, REVIEW_URL.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import runlock

TURNS = {"rank": 40, "alerts": 30, "apply": 60, "prep": 40, "people": 60}  # people: 5 companies x searches + saves
OPENROUTER_CODEX = ["-c", "model_provider=openrouter",
                    "-c", 'model_providers.openrouter={name="OpenRouter",base_url="https://openrouter.ai/api/v1",'
                          'wire_api="responses",env_key="OPENROUTER_API_KEY"}']


def self_command() -> list[str]:
    """How to run one `autoapply` step: the app's own executable when frozen, else this Python. On Windows the app
    ships two programs from one build: jobsearchPal.exe (the tray, no console, so no stdout) and autoapply.exe (a
    console program) for the steps and the agents' shim."""
    if not getattr(sys, "frozen", False):
        return [sys.executable, "-m", "autoapply.cli"]
    console = Path(sys.executable).with_name("autoapply.exe")
    return [str(console)] if sys.platform.startswith("win") and console.is_file() else [sys.executable]


def _stamp(now: datetime) -> str:
    return now.astimezone().isoformat(timespec="seconds")  # date -Is


def _words(text: str) -> list[str]:
    return text.split()


class Run:
    def __init__(self, root: Path, env: dict | None = None, me: list[str] | None = None, now=datetime.now,
                 out=None, post=None):
        self.root = Path(root)
        self.env = dict(os.environ if env is None else env)
        self.me = me or self_command()
        self.now = now
        self.out = out or (lambda s: print(s, flush=True))
        self.post = post or _ntfy
        home = Path(self.env.get("HOME") or self.env.get("USERPROFILE") or Path.home())
        # The agent CLIs usually install to ~/.local/bin, which cron and `ssh host cmd` leave off PATH.
        # The agents call `autoapply` too: the folder this program runs from goes on PATH (daily.sh got it from the venv).
        here = [] if not self.me or self.me[0] != sys.executable else [str(Path(sys.executable).parent)]
        # The desktop app's work folder has its own bin/ (the `autoapply` shim, and a quiet `git` on a Mac): first.
        shims = [str(self.root / "bin")] if any((self.root / "bin" / n).exists() for n in ("autoapply", "autoapply.cmd")) else []
        self.env["PATH"] = os.pathsep.join([*shims, *here, str(home / ".local" / "bin"), str(home / ".npm-global" / "bin"),
                                            self.env.get("PATH", "")])
        self.daily = self.root / "data" / "daily"
        self.cron = self.root / "data" / "cron.log"
        self.trigger = self.env.get("AUTOAPPLY_TRIGGER") or "cron"
        self.ok, self.picked, self.blocked, self.looked, self.line = True, "", "", "", ""
        self.started = ""
        self.today: Path | None = None

    # ---- plumbing ----
    def aa(self, *args: str, err: str = "pass", stdin: str | None = None, show: bool = False) -> tuple[int, str]:
        """One `autoapply` step: (exit code, stdout). err: pass (the run's stderr), null, or cron (append to cron.log).
        show: its output also goes to the run's own output (where daily.sh let it through to cron.log)."""
        target = {"pass": None, "null": subprocess.DEVNULL}.get(err)
        f = open(self.cron, "a") if err == "cron" else None
        try:
            r = subprocess.run(self.me + list(args), cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                               stderr=f or target, input=stdin, text=True,
                               stdin=None if stdin is not None else subprocess.DEVNULL)
        except OSError as e:
            return 127, f"{e}"
        finally:
            if f:
                f.close()
        if show and r.stdout:
            sys.stdout.write(r.stdout)
            sys.stdout.flush()
        return r.returncode, r.stdout

    def aa_err(self, *args: str) -> str:
        """Only the step's stderr (daily.sh: `cmd 2>&1 >/dev/null`)."""
        r = subprocess.run(self.me + list(args), cwd=self.root, env=self.env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
        return r.stderr

    def progress(self, step: str):
        (self.daily / ".running").write_text(f"{self.started}\t{self.trigger}\t{step}\n")

    def note(self, text: str):
        with open(self.today, "a") as f:
            f.write(text + "\n")

    def which(self, name: str) -> str | None:
        return shutil.which(name, path=self.env.get("PATH"))

    # ---- one stage ----
    def stage(self, stage: str, job: str = "") -> bool:
        """daily.sh's run_stage: sets self.line to the stage's summary; False when it was blocked or failed early."""
        self.line = ""
        self.progress(f"{stage} {job}" if job else stage)
        if stage == "apply" and job:
            rc, line = self.aa("apply-once", job, err="cron")
            self.line = line.rstrip("\n")
            if rc == 0:
                self.note(f"- {stage} {job} (one call): {self.line}")
                return True
            if rc == 1:
                self.note(f"- {stage} {job} (one call failed, the agent takes it)")
            self.line = ""
        rc, text = self.aa("daily-agent", "--stage", stage, err="null")
        if rc:
            text += "claude\n"
        first = (text.splitlines() or [""])[0].split(None, 2)
        agent, model, via = (first + ["", "", ""])[:3]
        agent, via = agent or "claude", via.strip() or "subscription"
        model = "" if model == "-" else model
        if via == "blocked":
            err = self.aa_err("daily-agent", "--stage", stage).rstrip("\n").splitlines()
            self.blocked = err[-1] if err else ""
            return False
        exe = self.which(agent)
        if not exe:
            self.blocked = f"{agent} isn't installed or isn't on PATH (looked in ~/.local/bin too)"
            self.ok = False
            return False
        turns = TURNS.get(stage, 20)
        if via == "openrouter":  # daily.sh eval'd these into its own environment: later steps keep them too
            _, exports = self.aa("daily-env")
            self.env.update(_parse_exports(exports))
        env = self.env
        last = Path("data/daily/.last-message")
        (self.root / last).unlink(missing_ok=True)
        _, prompt = self.aa("daily-prompt", stage, *([job] if job else []))
        if agent == "codex":
            # Writes stay inside this folder; network is on so the CLI can reach job boards and ATS pages.
            cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "workspace-write",
                   "-c", "sandbox_workspace_write.network_access=true", "-c", "approval_policy=never",
                   *(OPENROUTER_CODEX if via == "openrouter" else []), *(["-m", model] if model else []),
                   "-o", str(last), "-"]
            if subprocess.run(cmd, cwd=self.root, env=env, input=prompt, text=True).returncode:
                self.ok = False
            msg = self.root / last
            if msg.exists() and msg.stat().st_size:
                _, line = self.aa("log-daily", "codex", model, via, "--stage", stage, stdin=msg.read_text())
                self.line = line.rstrip("\n")
            else:
                self.line = ""
        else:
            # --strict-mcp-config: no MCP servers (the account's connectors otherwise ride along on every turn, 11/10).
            # --settings: claude -p ignores .claude/settings.json's allow list in a folder nobody trusted (12/02).
            cmd = [exe, "-p", prompt.rstrip("\n"), *(["--model", model] if model else []),
                   "--settings", str(self.root / ".claude" / "settings.json"),
                   "--permission-mode", "acceptEdits", "--max-turns", str(turns), "--strict-mcp-config",
                   "--output-format", "json"]
            r = subprocess.run(cmd, cwd=self.root, env=env, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True)
            rc, line = self.aa("log-daily", "claude", model, via, "--stage", stage, stdin=r.stdout)
            self.line = line.rstrip("\n")
            if r.returncode or rc:
                self.ok = False
        self.note(f"- {stage}{' ' + job if job else ''}: {self.line}")
        return True

    # ---- the run ----
    def main(self) -> int:
        self.daily.mkdir(parents=True, exist_ok=True)
        with runlock.hold(self.daily / ".lock") as got:
            if not got:
                self.out(f"{_stamp(self.now())} another run is going; not starting a second")
                return 0
            self.started = _stamp(self.now())
            self.progress("starting")
            try:
                return self._steps()
            finally:
                (self.daily / ".running").unlink(missing_ok=True)

    def _steps(self) -> int:
        e = self.env.get
        rc, check = self.aa_both("setup-check")
        if rc:
            self.out(f"{_stamp(self.now())} {check.rstrip(chr(10))}")
            self.aa("log-run", "daily", "fail", check.rstrip("\n"), err="null", show=True)
            return 0
        if not e("AUTOAPPLY_LETTER") and not e("AUTOAPPLY_PEOPLE"):
            self.progress("syncing email and searching job boards")
            if self.aa("sync-email", "--days", "3", err="null")[0]:
                self.aa("log-run", "sync-email", "fail", "sync failed; see data/cron.log", show=True)
            self.aa("find", err="null")
            self.aa("skills", "tag", err="null")  # optional AI skill matching; does nothing unless turned on

        now = self.now()
        self.today = self.daily / f"{now:%Y-%m-%d}.md"
        if self.trigger == "manual":
            with open(self.today, "a") as f:
                f.write(f"\n# Run now {now:%Y-%m-%d %H:%M}\n")
        else:
            self.today.write_text(f"# Daily run {now:%Y-%m-%d %H:%M}\n")

        if e("AUTOAPPLY_PEOPLE"):  # Find people for me on one job page (2026-12-15): only the people search, that job
            self.stage("people", e("AUTOAPPLY_PEOPLE"))
            self.picked = self.line or "People search finished"
            return self._finish()
        one = (e("AUTOAPPLY_LEAD") or "") + (e("AUTOAPPLY_JOB") or "")
        if not e("AUTOAPPLY_JOB"):
            rc, n = self.aa("leads", "lookup", err="null")
            if _gt0(n if rc == 0 else n + "0"):
                self.stage("alerts")
                self.note(f"- starred leads: {self.line}")
                self.looked = self.line
        if e("AUTOAPPLY_LEAD"):
            self._lead(e("AUTOAPPLY_LEAD"))
        if e("AUTOAPPLY_JOB") and e("AUTOAPPLY_LETTER"):
            job = e("AUTOAPPLY_JOB")
            self.stage("letter", job)
            self.picked = self.line
            self.progress(f"refilling {job}")
            if self.aa("refill", job, err="cron")[0]:
                self.ok = False
                self.picked = f"{self.picked} (the form refill failed: press Save and refill)"
            self.note(f"- letter: {self.picked}")
        elif e("AUTOAPPLY_JOB"):
            self.stage("apply", e("AUTOAPPLY_JOB"))
            self.picked = self.line
            self.note(f"- {'prep only' if e('AUTOAPPLY_PREP_ONLY') == '1' else 'prepare'}: {self.picked}")
        # A resume that waited for the AI is put in the format tailoring uses before anything is tailored from it.
        _, line = self.aa("resume-rebuild", err="cron")
        self.line = line.rstrip("\n")
        if self.line:
            self.note(f"- resume: {self.line}")
        stages = [] if one else _words(self.aa("daily-stages", err="null")[1])
        for stage in stages:
            if stage == "rank" and self._rank():
                continue
            if stage == "people" and not _gt0(self.aa("people", "targets", err="null")[1]):
                continue  # every company today already has someone, or was searched lately
            self.stage(stage)
            if stage == "rank":
                self.picked = self.line
        # Follow-up and outreach drafts in one call after the coach (2: off or nothing due; 1: failed, the agent drafts).
        if not one and e("AUTOAPPLY_TRIGGER") != "manual":
            rc, line = self.aa("drafts-once", err="cron")
            self.line = line.rstrip("\n")
            if rc == 0:
                self.note(f"- drafts (one call): {self.line}")
            elif rc == 1:
                self.note("- drafts (one call failed, the agent takes it)")
                self.stage("drafts")
        if not self.blocked and not one:
            for job in _words(self.aa("daily-picks", err="null")[1]):
                self.stage("apply", job)
        return self._finish()

    def aa_both(self, *args: str) -> tuple[int, str]:
        """stdout and stderr together (daily.sh: `check=$(cmd 2>&1)`)."""
        r = subprocess.run(self.me + list(args), cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout

    def _lead(self, lead: str):
        """Auto apply on one starred lead: found on the company's own site and filled, or prepped from its paste."""
        e = self.env.get
        _, job = self.aa("leads", "job", lead, err="null")
        job = job.rstrip("\n")
        if job:
            self.stage("apply", job)
            self.picked = self.line
            if e("AUTOAPPLY_PREP_ONLY") == "1":
                done = f"Prepped: your resume, cover letter and answers are on this page. {self.line}"
            else:
                done = f"Found on the company's site and filled in. {self.line}"
            self.aa("leads", "note", lead, done, err="null", show=True)
        else:
            rc, job = self.aa("leads", "from-paste", lead, err="null")
            job = job.rstrip("\n")
            if rc == 0 and job:
                # Not on the company's own site, but the person pasted the post: prep from that; they apply by hand.
                self.env["AUTOAPPLY_PREP_ONLY"] = "1"
                self.stage("apply", job)
                self.picked = self.line
                self.aa("leads", "note", lead, "Not on the company's own site, so it was prepped from the post you "
                        f"pasted: apply by hand. {self.line}", err="null", show=True)
            else:
                self.picked = ("Auto apply: couldn't find that role on the company's own site (it may be closed, or "
                               "only on LinkedIn/Indeed)")
                self.ok = False
                why = ("Not found on the company's own site. It may be closed, or only on LinkedIn/Indeed. Paste the "
                       "post on this lead's page to prep from it.")
                self.aa("leads", "note", lead, self.looked or self.blocked or why, err="null", show=True)
        self.note(f"- {'prep only' if e('AUTOAPPLY_PREP_ONLY') == '1' else 'auto apply'}: {self.picked}")

    def _rank(self) -> bool:
        """The coach first, then quick pick; True when either picked (the rank agent is skipped)."""
        rc, line = self.aa("coach", err="cron")
        self.line = line.rstrip("\n")
        if rc == 0:
            self.picked = self.line
            self.note(f"- rank (coach): {self.picked}")
            return True
        if rc == 1:
            self.note("- rank (coach failed, trying quick pick)")
        rc, n = self.aa("quick-pick", "--alerts", err="cron")
        if rc == 0:
            if _gt0(n):
                self.stage("alerts")
            rc, line = self.aa("quick-pick", err="cron")
            self.line = line.rstrip("\n")
        if rc == 0:
            self.picked = self.line
            self.note(f"- rank (quick pick): {self.line}")
            return True
        if rc == 1:
            self.note("- rank (quick pick failed, using the agent)")
        return False

    def _finish(self) -> int:
        summary = self.picked or "No picks today"
        if self.blocked:
            self.aa("log-run", "daily", "fail", f"skipped: {self.blocked} (Settings > Daily run)", show=True)
            summary = f"Daily run skipped: {self.blocked}"
        elif self.ok:
            self.aa("log-run", "daily", "ok", summary, show=True)
        else:
            self.aa("log-run", "daily", "fail", f"a stage exited with an error; see data/cron.log and {self.today.relative_to(self.root).as_posix()}", show=True)
        self.out(f"{_stamp(self.now())} {summary}")
        # Morning brief email; a "Run now" from the dashboard skips it: you're already looking.
        if self.trigger != "manual" and self.aa("brief", "--send", show=True)[0]:
            self.aa("log-run", "brief", "fail", "brief email failed; see data/cron.log", show=True)
        # Optional phone push via ntfy (NTFY_TOPIC in .env). A paused coach sends none.
        topic = self.env.get("NTFY_TOPIC")
        if topic and self.aa("coach-paused", show=True)[0]:
            todo = self.aa("todo-line", err="null")[1].rstrip("\n")
            pal = self.aa("pal-line", err="null")[1].rstrip("\n")
            msg = summary
            if pal:
                msg = f"{pal}\n{summary}"
            if todo:
                msg = f"{msg}\n{todo}"
            self.post(topic, msg, self.env.get("REVIEW_URL") or "")
        return 0


def _gt0(text: str) -> bool:
    try:
        return int(text.strip()) > 0
    except ValueError:
        return False


def _parse_exports(text: str) -> dict:
    """`autoapply daily-env`'s `export K=V` lines (shlex-quoted values) as a dict; no shell evaluates them."""
    env = {}
    for line in text.splitlines():
        parts = shlex.split(line)
        if len(parts) == 2 and parts[0] == "export" and "=" in parts[1]:
            k, v = parts[1].split("=", 1)
            env[k] = v
    return env


def _ntfy(topic: str, msg: str, click: str):
    import httpx
    try:
        httpx.post(f"https://ntfy.sh/{topic}", content=msg.encode(), timeout=20,
                   headers={"Title": "jobsearchPal", "Click": click})
    except httpx.HTTPError:
        pass


def run(root: Path, env: dict | None = None) -> int:
    """`autoapply daily`: the .env and the Claude token saved on the Setup page go into the run's environment, as
    daily.sh's `agent-exec` did (only that one saved secret; the token is never printed)."""
    from .config import FROM_SECRETS, apply_dotenv, apply_secrets
    env = dict(os.environ if env is None else env)
    saved = dict(os.environ)
    try:
        apply_dotenv(root)
        for k, v in os.environ.items():
            env.setdefault(k, v)
        key = "CLAUDE_CODE_OAUTH_TOKEN"
        apply_secrets(root / "data")
        if key in FROM_SECRETS and os.environ.get(key):
            env[key] = os.environ[key]
    except Exception:  # a fresh or broken install: setup-check reports what's missing
        pass
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return Run(root, env).main()
