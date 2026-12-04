"""The steps n8n runs on the llm host, one verb at a time, through run.sh (2026-12-04). Each prints one JSON line.

    scan                     re-read every source (no AI); write report.json; say whether Claude is needed
    draft <branch>           Claude drafts fixes for the report on <branch> (reuses an open batch's branch)
    review <branch>          a second, separate Claude run re-checks each row against its source
    test                     the planner's tests
    push <branch>            commit the facts files only, push, open or update the PR
    render <b64 json>        the Discord text            decide <b64 json>   what Harun's reaction means now
    live                     what runs where (for "ship only this batch")
    pr <n>                   the PR's head and state     close <n>           close the PR, delete its branch
    ship <n> <head> <date> <link>   Harun said yes: stamp, merge, demo, palstack.io, promote, live check, Docmost

Settings (env, from ~/.config/jsp-facts/env): JSP_FACTS_GITHUB_TOKEN_FILE, JSP_FACTS_CLAUDE, JSP_FACTS_PALBUILD,
JSP_FACTS_DEMO_DIR, JSP_FACTS_DEMO_CONTAINER, JSP_FACTS_NODE_DIR (has node_modules/playwright), JSP_FACTS_DOCMOST
(docmost.py), JSP_FACTS_DOCMOST_SPACE, JSP_FACTS_TEST=1 (draft PRs, no merge, no deploy). No secret is ever printed.
"""
from __future__ import annotations

import base64
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

import yaml

REPO, SITE_REPO = "palStack-io/jobsearchPal", "palStack-io/palstack-website"
HERE = Path(__file__).resolve().parent
PLACEHOLDERS = ("APPROVAL_DATE", "APPROVAL_LINK")
DOCMOST_SPACE_DEFAULT = "platform"   # jobsearchPal has no Docmost space of its own
TOKEN_RE = re.compile(r"\?v=(\d{8}[a-z])")


def env(name: str, default: str = "") -> str:
    return os.path.expanduser(os.environ.get(name, default))


ROOT = Path(env("JSP_FACTS_ROOT", "~/repos/jsp-facts"))
STATE = Path(env("JSP_FACTS_STATE", "~/.local/state/jsp-facts"))
TEST = os.environ.get("JSP_FACTS_TEST") == "1"


# ---------- small pure helpers (tested) ----------

def stamp_text(text: str, day: str, link: str) -> str:
    return text.replace(PLACEHOLDERS[0], day).replace(PLACEHOLDERS[1], link)


def next_token(old: str, today: date) -> str:
    d = today.strftime("%Y%m%d")
    return d + chr(ord(old[-1]) + 1) if old.startswith(d) else d + "a"


def bump_tokens(text: str, new: str) -> str:
    return TOKEN_RE.sub(f"?v={new}", text)


def palbuild_line(out: str, pal: str) -> dict | None:
    m = re.search(rf"^{re.escape(pal)}\s+main: (\S+) (\S+)\s+demo: (\S+)\s+prod: (\S+)", out, re.M)
    return {"main": m.group(2), "result": m.group(1), "prod": m.group(4)} if m else None


def allowed() -> list[str]:
    lines = (HERE / "allowed_paths.txt").read_text().splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def facts_paths(paths: list[str]) -> list[str]:
    return [p for p in paths if any(fnmatch.fnmatch(p, g) for g in allowed())]


BRANCH_RE = re.compile(r"facts/weekly-\d{4}-\d{2}-\d{2}")
DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
LINK_RE = re.compile(r"https://discord\.com/channels/\d+/\d+/\d+")


def _check(rx: re.Pattern, value: str, what: str) -> str:
    if not isinstance(value, str) or not rx.fullmatch(value):
        raise ValueError(f"not a {what}: {value[:60]!r}")
    return value


def check_branch(b: str) -> str:
    """The SSH key may only ever touch a weekly facts branch (never main, never someone's feature branch)."""
    return _check(BRANCH_RE, b, "weekly facts branch")


def check_day(d: str) -> str:
    return _check(DAY_RE, d, "date")


def check_link(link: str) -> str:
    return _check(LINK_RE, link, "Discord message link")


def b64json(s: str):
    return json.loads(base64.urlsafe_b64decode(s.encode() + b"=" * (-len(s) % 4)))


def emit(**kw) -> int:
    print(json.dumps({"ok": True} | kw))
    return 0


# ---------- git, GitHub, shell ----------

def sh(*cmd, cwd=None, check=True, timeout=None, **kw) -> str:
    r = subprocess.run(list(cmd), cwd=cwd, capture_output=True, text=True, timeout=timeout, **kw)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd[:3]))} failed: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout.strip()


def _token() -> str:
    f = env("JSP_FACTS_GITHUB_TOKEN_FILE")
    if not f or not Path(f).exists():
        raise RuntimeError("GitHub token file not set (JSP_FACTS_GITHUB_TOKEN_FILE)")
    return Path(f).read_text().strip()


def git_env() -> dict:
    """Push with the token file through GIT_ASKPASS (the value never lands in git config or a URL)."""
    STATE.mkdir(parents=True, exist_ok=True)
    ask = STATE / "askpass.sh"
    ask.write_text('#!/bin/sh\ncase "$1" in Username*) echo x-access-token;; *) cat "$JSP_FACTS_GITHUB_TOKEN_FILE";; esac\n')
    ask.chmod(0o700)
    return {**os.environ, "GIT_ASKPASS": str(ask), "GIT_TERMINAL_PROMPT": "0"}


def gh(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(f"https://api.github.com{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "jsp-facts-weekly"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub {method} {path}: {e.code} {e.read()[:300]!r}") from None


def merge(repo: str, pr: int, head: str) -> str:
    return gh("PUT", f"/repos/{repo}/pulls/{pr}/merge", {"sha": head, "merge_method": "merge"})["sha"]


def open_or_update_pr(repo: str, branch: str, title: str, body: str) -> dict:
    owner = repo.split("/")[0]
    found = gh("GET", f"/repos/{repo}/pulls?state=open&head={owner}:{branch}")
    if found:
        return gh("PATCH", f"/repos/{repo}/pulls/{found[0]['number']}", {"body": body, "title": title})
    return gh("POST", f"/repos/{repo}/pulls", {"head": branch, "base": "main", "title": title, "body": body,
                                                 "draft": TEST})


def version(root: Path = ROOT) -> str:
    return str(yaml.safe_load((root / "autoapply/next_steps.yaml").read_text())["version"])


def rows_file(branch: str) -> Path:
    return STATE / f"review-{re.sub(r'[^A-Za-z0-9._-]', '_', branch)}.json"


def rows(branch: str) -> list[dict]:
    f = rows_file(branch)
    return json.loads(f.read_text()) if f.exists() else []


def checkout(branch: str) -> None:
    sh("git", "fetch", "-q", "origin", cwd=ROOT, env=git_env())
    remote = sh("git", "ls-remote", "--heads", "origin", branch, cwd=ROOT, env=git_env())
    sh("git", "checkout", "-q", "-B", branch, f"origin/{branch}" if remote else "origin/main", cwd=ROOT)


# Claude reads pages anyone can edit (a prompt injection on a state site is possible), so it gets no shell, no
# interpreter, and can only read the repo's facts and write the facts files and its rows file. It never sees a token.
READ = ["Read(./autoapply/**)", "Read(./tests/test_next_steps*.py)", "Read(./tests/fixtures/next_steps/**)",
        "Read(./tools/facts_weekly/**)", "Glob(./autoapply/**)", "Grep(./autoapply/**)", "Grep(./tests/**)"]
FACTS_EDIT = ["Edit(./autoapply/next_steps.yaml)", "Edit(./autoapply/work_search_states.yaml)",
              "Edit(./tests/test_next_steps.py)", "Edit(./tests/fixtures/next_steps/**)"]


def _abs(rule: str, path: Path) -> str:
    return f"{rule}(/{path})"   # Claude Code: //abs/path is an absolute path


def draft_tools(rows_path: Path) -> list[str]:
    return READ + FACTS_EDIT + [_abs(t, rows_path) for t in ("Read", "Edit", "Write")] + ["WebFetch", "WebSearch"]


def review_tools(rows_path: Path) -> list[str]:
    return READ + FACTS_EDIT + [_abs(t, rows_path) for t in ("Read", "Edit")] + ["WebFetch"]


def claude(prompt: str, tools: list[str], turns: int = 80) -> str:
    exe = env("JSP_FACTS_CLAUDE", "~/.npm-global/bin/claude")
    # No MCP servers and none of the host user's own settings: only the tools named here.
    return sh("timeout", "30m", exe, "-p", prompt, "--allowedTools", ",".join(tools),
              "--disallowedTools", "Bash,NotebookEdit,Task", "--strict-mcp-config", "--setting-sources", "local",
              "--max-turns", str(turns), cwd=ROOT, timeout=1900)


def clean_clone() -> None:
    """Drop whatever a failed or abandoned run left in the clone (the next run starts from a clean tree)."""
    sh("git", "reset", "-q", "--hard", cwd=ROOT)
    sh("git", "clean", "-fdq", "-e", ".venv", cwd=ROOT)


def normalize_steps(f: Path) -> None:
    """next_steps.yaml is always written the house way: the comment header, then yaml.safe_dump (Claude edits it by
    hand; this puts the formatting back so the diff shows only the facts)."""
    text = f.read_text()
    head = text[: text.index("\nversion:") + 1] if not text.startswith("version:") else ""
    f.write_text(head + yaml.safe_dump(yaml.safe_load(text), sort_keys=False, width=118, allow_unicode=True))


TEST_IMAGE = "jsp-facts-test"


def sealed_test_cmd(root: Path) -> list[str]:
    """The planner tests run in a throwaway container: no network, the clone mounted read-only, no tokens. Claude may
    have edited a test file, so its code never runs where the GitHub token or the SSH keys are."""
    return ["docker", "run", "--rm", "--network", "none", "-v", f"{root}:/w:ro", "-w", "/w",
            "-e", "PYTHONDONTWRITEBYTECODE=1", TEST_IMAGE, "python", "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "tests/test_next_steps.py", "tests/test_next_steps_status.py", "tests/test_next_steps_import.py"]


# ---------- verbs ----------

def v_scan() -> int:
    from tools.facts_weekly.scan import main as scan_main
    clean_clone()
    sh("git", "fetch", "-q", "origin", cwd=ROOT)
    sh("git", "checkout", "-q", "-B", "main", "origin/main", cwd=ROOT)
    sh(sys.executable, "-m", "pip", "install", "-q", "-e", ".", cwd=ROOT)
    report = STATE / "report.json"
    with open(os.devnull, "w") as quiet_out:
        old, sys.stdout = sys.stdout, quiet_out
        try:
            scan_main(["--root", str(ROOT), "--state", str(STATE), "--out", str(report)])
        finally:
            sys.stdout = old
    from tools.facts_weekly.message import quiet
    d = json.loads(report.read_text())
    changed_ok = sum(1 for i in d["items"] if i["kind"] == "changed_ok")
    now = datetime.now().isoformat(timespec="seconds")
    (STATE / "last_run").write_text(now)
    kinds = {}
    for i in d["items"]:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    return emit(needs_claude=d["needs_claude"], sources=d["sources"], kinds=kinds, last_run=now,
                base=sh("git", "rev-parse", "HEAD", cwd=ROOT)[:7],
                message="" if d["needs_claude"] else quiet(d["sources"], changed_ok))


def v_draft(branch: str) -> int:
    check_branch(branch)
    clean_clone()
    checkout(branch)
    f = rows_file(branch)
    if not f.exists():
        f.write_text("[]")
    prompt = (HERE / "prompts/draft.md").read_text().replace("{{REPORT}}", (STATE / "report.json").read_text()) \
        .replace("{{ROWS_FILE}}", str(f)).replace("{{TODAY}}", date.today().isoformat())
    claude(prompt, draft_tools(f))
    normalize_steps(ROOT / "autoapply/next_steps.yaml")
    return emit(rows=rows(branch))


def v_review(branch: str) -> int:
    check_branch(branch)
    diff = sh("git", "diff", "origin/main", "--", *allowed(), cwd=ROOT)
    prompt = (HERE / "prompts/review.md").read_text().replace("{{DIFF}}", diff[:60000]) \
        .replace("{{ROWS_FILE}}", str(rows_file(branch)))
    claude(prompt, review_tools(rows_file(branch)), turns=60)
    normalize_steps(ROOT / "autoapply/next_steps.yaml")
    r = rows(branch)
    return emit(rows=r, needs_you=[x for x in r if x.get("outcome") == "needs_harun"])


def v_test() -> int:
    r = subprocess.run(sealed_test_cmd(ROOT), capture_output=True, text=True, timeout=900)
    return emit(passed=r.returncode == 0, tail="\n".join(r.stdout.strip().splitlines()[-12:]))


def _pr_body(r: list[dict]) -> str:
    lines = ["Weekly planner facts check. Each change was drafted from an official page and re-checked by a second,",
             "separate review against that page. Nothing is public until Harun reacts in Discord.", "",
             "| Where | Outcome | Old | New | Source | Supporting sentence |", "|---|---|---|---|---|---|"]
    cell = lambda s: str(s or "").replace("|", "/").replace("\n", " ")[:300]   # noqa: E731
    for x in r:
        lines.append("| " + " | ".join(cell(x.get(k)) for k in ("where", "outcome", "old", "new", "source", "quote")) + " |")
    lines += ["", "How it was checked: the planner tests (test_next_steps, test_next_steps_status, test_next_steps_import)",
              "passed on this branch. Not verified: anything a person must read in a browser (listed as Needs you)."]
    return "\n".join(lines)


def v_push(branch: str) -> int:
    check_branch(branch)
    changed = [ln[3:] for ln in sh("git", "status", "--porcelain", cwd=ROOT).splitlines()]
    keep = facts_paths(changed)
    stray = [p for p in changed if p not in keep]
    if stray:   # anything outside the facts files is thrown away, never committed
        sh("git", "checkout", "--", *[p for p in stray if sh("git", "ls-files", p, cwd=ROOT)], cwd=ROOT, check=False)
    if keep:
        sh("git", "add", "--", *keep, cwd=ROOT)
        sh("git", "commit", "-q", "-m", f"fix(next-step): facts {version()} from the weekly check", cwd=ROOT)
    ahead = sh("git", "rev-list", "--count", "origin/main..HEAD", cwd=ROOT)
    if ahead == "0":
        return emit(pr=None, stray=stray)
    sh("git", "push", "-q", "origin", f"HEAD:refs/heads/{branch}", cwd=ROOT, env=git_env())
    pr = open_or_update_pr(REPO, branch, f"fix(next-step): planner facts {version()} (weekly check)", _pr_body(rows(branch)))
    return emit(pr=pr["number"], pr_url=pr["html_url"], head=sh("git", "rev-parse", "HEAD", cwd=ROOT),
                version=version(), base=sh("git", "merge-base", "origin/main", "HEAD", cwd=ROOT)[:7], stray=stray)


def v_render(b: str) -> int:
    from tools.facts_weekly.message import render
    d = b64json(b)
    return emit(text=render(d["items"], d["rows"], d["pr_url"], date.fromisoformat(d["week_of"])))


def v_decide(b: str) -> int:
    from tools.facts_weekly.decide import decide
    d = b64json(b)
    if (STATE / "shipping.lock").exists():   # a ship is running in another n8n execution
        return emit(action="wait")
    return emit(action=decide(d["pending"], d["reactions"], d["pr"], d["live"], datetime.fromisoformat(d["now"])))


def _palbuild(*args) -> str:
    return sh(env("JSP_FACTS_PALBUILD", "~/palstack-builder/app/bin/palbuild"), *args, timeout=1800)


def v_live() -> int:
    ls = lambda repo: sh("git", "ls-remote", f"https://github.com/{repo}.git", "refs/heads/main").split()[0][:7]  # noqa
    demo = Path(env("JSP_FACTS_DEMO_DIR", "~/repos/jobsearchpal-demo")) / ".deployed-sha"
    home = palbuild_line(_palbuild("status"), "homepage") or {}
    return emit(jsp_main=ls(REPO), jsp_demo=demo.read_text().strip()[:7] if demo.exists() else "unknown",
                site_main=ls(SITE_REPO), site_prod=home.get("prod", "unknown"))


def v_pr(n: str) -> int:
    if int(n) == 0:   # n8n asks even when only a missed-run check is due
        return emit(head=None, state=None, merged=False, branch=None)
    p = gh("GET", f"/repos/{REPO}/pulls/{int(n)}")
    return emit(head=p["head"]["sha"], state=p["state"], merged=p.get("merged", False), branch=p["head"]["ref"])


def v_close(n: str) -> int:
    p = gh("GET", f"/repos/{REPO}/pulls/{int(n)}")
    check_branch(p["head"]["ref"])   # only ever a weekly facts PR
    if p.get("state") == "open":
        gh("PATCH", f"/repos/{REPO}/pulls/{int(n)}", {"state": "closed"})
    try:
        gh("DELETE", f"/repos/{REPO}/git/refs/heads/{p['head']['ref']}")
    except RuntimeError:
        pass
    rows_file(p["head"]["ref"]).unlink(missing_ok=True)
    return emit(closed=int(n))


def v_ship(n: str, head: str, day: str, link: str) -> int:
    lock = STATE / "shipping.lock"
    STATE.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(n))
    try:
        return _ship(n, head, day, link)
    finally:
        lock.unlink(missing_ok=True)


def _ship(n: str, head: str, day: str, link: str) -> int:
    """Each step stops the run on failure; the JSON says which step failed and what is live, so n8n can tell Harun."""
    done, rollback = [], {}
    step = "start"
    try:
        check_day(day)
        check_link(link)
        step = "stamp"
        p = gh("GET", f"/repos/{REPO}/pulls/{int(n)}")
        branch = check_branch(p["head"]["ref"])
        if p["state"] != "open" or p["head"]["sha"] != head:
            raise RuntimeError("the PR changed since Harun saw it")
        files = [f["filename"] for f in gh("GET", f"/repos/{REPO}/pulls/{int(n)}/files?per_page=100")]
        outside = [f for f in files if f not in facts_paths(files)]
        if outside:
            raise RuntimeError(f"the PR changes files outside the facts: {', '.join(outside[:5])}")
        checkout(branch)
        f = ROOT / "autoapply/next_steps.yaml"
        f.write_text(stamp_text(f.read_text(), day, link))
        sh("git", "commit", "-q", "-am", f"docs(next-step): record Harun's approval of facts {version()}", cwd=ROOT)
        sh("git", "push", "-q", "origin", f"HEAD:refs/heads/{branch}", cwd=ROOT, env=git_env())
        head2, ver = sh("git", "rev-parse", "HEAD", cwd=ROOT), version()
        if TEST:
            return emit(test=True, would_merge=int(n), head=head2, version=ver)
        step = "merge"
        merged = merge(REPO, int(n), head2)
        done.append(f"jobsearchPal PR #{n} merged ({merged[:7]}); ubuntu pulls it within the hour")
        sh("git", "fetch", "-q", "origin", cwd=ROOT)
        sh("git", "checkout", "-q", "-B", "main", "origin/main", cwd=ROOT)

        step = "demo"
        demo = Path(env("JSP_FACTS_DEMO_DIR", "~/repos/jobsearchpal-demo"))
        bak = demo.parent / f"{demo.name}.bak-{date.today().isoformat()}-facts-{ver}.tgz"
        sh("tar", "czf", str(bak), "-C", str(demo.parent), demo.name)
        rollback["demo"] = str(bak)
        export = STATE / "demo-export"
        shutil.rmtree(export, ignore_errors=True)
        export.mkdir(parents=True)
        subprocess.run(f"git archive HEAD | tar -x -C {export}", shell=True, cwd=ROOT, check=True)
        sh("rsync", "-a", "--delete", "--exclude", ".deployed-sha", f"{export}/", f"{demo}/")
        (demo / ".deployed-sha").write_text(merged + "\n")
        sh("docker", "restart", env("JSP_FACTS_DEMO_CONTAINER", "jobsearchpal-llm-demo"))
        done.append("jobsdemo updated")

        step = "website"
        site = STATE / "site"
        shutil.rmtree(site, ignore_errors=True)
        sh("git", "clone", "-q", "--depth", "1", f"https://github.com/{SITE_REPO}.git", str(site), env=git_env())
        sh(sys.executable, "scripts/export_planner.py", str(site), cwd=ROOT)
        page, ui = site / "next-step.html", site / "assets/planner/ui.js"
        old = TOKEN_RE.search(page.read_text()).group(1)
        new = next_token(old, date.today())
        for x in (page, ui):
            x.write_text(bump_tokens(x.read_text(), new))
        sbranch = f"facts/{ver}"
        sh("git", "checkout", "-q", "-b", sbranch, cwd=site)
        sh("git", "add", "assets/planner/planner-facts.json", "assets/planner/planner.js", "next-step.html",
           "assets/planner/ui.js", cwd=site)
        sh("git", "-c", "user.name=palStack facts check", "-c", "user.email=noreply@palstack.io", "commit", "-q", "-m",
           f"fix(next-step): planner facts {ver}", cwd=site)
        sh("git", "push", "-q", "origin", sbranch, cwd=site, env=git_env())
        spr = gh("POST", f"/repos/{SITE_REPO}/pulls", {"head": sbranch, "base": "main",
                                                         "title": f"fix(next-step): planner facts {ver}",
                                                         "body": f"Facts {ver}, approved by Harun in Discord ({link})."})
        site_sha = merge(SITE_REPO, spr["number"], sh("git", "rev-parse", "HEAD", cwd=site))
        done.append(f"website PR #{spr['number']} merged ({site_sha[:7]})")

        step = "build"
        before = palbuild_line(_palbuild("status"), "homepage") or {}
        rollback["homepage"] = before.get("prod")
        for _ in range(60):
            line = palbuild_line(_palbuild("status"), "homepage") or {}
            if line.get("main") == site_sha[:7] and line.get("result") == "success":
                break
            if line.get("main") == site_sha[:7] and line.get("result") == "failed":
                raise RuntimeError("the builder's run for the website failed")
            time.sleep(30)
        else:
            raise RuntimeError("the website build did not finish in 30 minutes")

        step = "promote"
        _palbuild("promote", "homepage")
        done.append("palstack.io promoted")

        step = "live check"
        node_dir = Path(env("JSP_FACTS_NODE_DIR", "~/nightly-automation/flows"))
        shutil.copy(site / "scripts/check-next-step.mjs", node_dir / "_facts_check.mjs")
        r = subprocess.run(["node", "_facts_check.mjs", "https://palstack.io"], cwd=node_dir, capture_output=True,
                           text=True, timeout=600)
        req = urllib.request.Request("https://palstack.io/assets/planner/planner-facts.json?v=" + new,
                                     headers={"User-Agent": "jsp-facts-weekly"})
        live_ver = json.load(urllib.request.urlopen(req, timeout=30)).get("version")
        if r.returncode or str(live_ver) != ver:
            raise RuntimeError(f"live check: {r.stdout.count('FAIL')} failed, live facts {live_ver} (want {ver})")
        done.append(f"live check passed ({r.stdout.count('PASS')} checks), live facts {ver}")
    except Exception as e:
        return emit(ok=False, failed_step=step, error=str(e)[:500], live=done, rollback=rollback)

    step = "docmost"
    docmost = True
    try:
        sh(sys.executable, env("JSP_FACTS_DOCMOST", "~/.local/share/jsp-facts/docmost.py"), "changelog",
           env("JSP_FACTS_DOCMOST_SPACE", DOCMOST_SPACE_DEFAULT), f"Planner facts {ver} (weekly check)",
           f"Approved by Harun in Discord on {day}. jobsearchPal PR #{n}, website PR #{spr['number']}. "
           f"Checked: planner tests on the branch, check-next-step.mjs on https://palstack.io, live facts version {ver}. "
           f"Rollback: palbuild rollback homepage to {rollback.get('homepage')}; jobsdemo from {rollback.get('demo')}.",
           env={**os.environ, "DOCMOST_AUTH": "bot"})
    except Exception:
        docmost = False
        with open(STATE / "unpublished-docmost.md", "a") as fh:
            fh.write(f"- {day}: planner facts {ver}, jobsearchPal PR #{n}, website PR #{spr['number']}\n")
    return emit(live=done, rollback=rollback, docmost=docmost, version=ver)


VERBS = {"scan": v_scan, "draft": v_draft, "review": v_review, "test": v_test, "push": v_push, "render": v_render,
         "decide": v_decide, "live": v_live, "pr": v_pr, "close": v_close, "ship": v_ship}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in VERBS:
        print(json.dumps({"ok": False, "error": "unknown step"}))
        return 2
    return VERBS[argv[0]](*argv[1:])


if __name__ == "__main__":
    sys.exit(main())
