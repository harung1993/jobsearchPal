"""Weekly facts check, part 5: the host steps n8n calls through one locked SSH key (2026-12-04)."""
import base64
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from tools.facts_weekly import cli

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "tools" / "facts_weekly" / "run.sh"


def _run(env_cmd=None, args=()):
    env = {**os.environ, "JSP_FACTS_ROOT": str(ROOT), "JSP_FACTS_STATE": "/nonexistent-state",
           "JSP_FACTS_PYTHON": sys.executable, "JSP_FACTS_ENV": "/nonexistent-env"}
    env.pop("SSH_ORIGINAL_COMMAND", None)
    if env_cmd is not None:
        env["SSH_ORIGINAL_COMMAND"] = env_cmd
    return subprocess.run(["bash", str(RUN), *args], capture_output=True, text=True, env=env)


def test_unknown_verb_is_refused():
    assert _run(args=["rm", "-rf", "/"]).returncode == 2
    assert _run(env_cmd="bash -i").returncode == 2


def test_shell_tricks_are_refused():
    for cmd in ("scan; rm -rf ~", "scan && id", "scan | sh", "scan $(id)", "scan `id`", "scan > /etc/x"):
        r = _run(env_cmd=cmd)
        assert r.returncode == 2, cmd
        assert json.loads(r.stdout)["ok"] is False


def _b64(obj):
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode()


def test_decide_round_trip_through_the_dispatcher():
    payload = {"pending": {"last_run": "2026-12-07T07:00:00"}, "reactions": {}, "pr": None, "live": {},
               "now": "2026-12-08T07:00:00"}
    r = _run(env_cmd="decide " + _b64(payload))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"ok": True, "action": "wait"}


def test_render_through_the_dispatcher():
    payload = {"items": [], "rows": [{"outcome": "fix", "what": "AR mini-COBRA: 120 days", "urgent": True}],
               "pr_url": "https://github.com/palStack-io/jobsearchPal/pull/1", "week_of": "2026-12-07"}
    out = json.loads(_run(env_cmd="render " + _b64(payload)).stdout)
    assert out["text"].startswith("Planner facts, week of Dec 7: 1 change, 1 urgent")


def test_stamp_fills_both_placeholders(tmp_path):
    f = tmp_path / "next_steps.yaml"
    f.write_text("# Facts 2026-12-07.1: weekly check of 2026-12-07; approved by Harun, APPROVAL_DATE, APPROVAL_LINK\n"
                 "version: 2026-12-07.1\n")
    assert cli.stamp_text(f.read_text(), "2026-12-08", "https://discord.com/channels/1/2/3") == (
        "# Facts 2026-12-07.1: weekly check of 2026-12-07; approved by Harun, 2026-12-08, "
        "https://discord.com/channels/1/2/3\nversion: 2026-12-07.1\n")


def test_cache_token_moves_on():
    assert cli.next_token("20261204a", date(2026, 12, 4)) == "20261204b"
    assert cli.next_token("20261204a", date(2026, 12, 11)) == "20261211a"
    html = 'href="/assets/planner/planner.css?v=20261204a" src="/assets/planner/ui.js?v=20261204a"'
    assert cli.bump_tokens(html, "20261211a") == html.replace("20261204a", "20261211a")


def test_palbuild_status_line():
    out = ("clubpal        main: success 345f6db        demo: 345f6db  prod: 345f6db \n"
           "homepage       main: success c199dcd        demo: -        prod: c199dcd \n")
    assert cli.palbuild_line(out, "homepage") == {"main": "c199dcd", "result": "success", "prod": "c199dcd"}


def test_only_facts_files_are_committed():
    assert cli.facts_paths(["autoapply/next_steps.yaml", "tests/test_next_steps.py", "autoapply/web.py",
                            "tests/fixtures/next_steps/a.json", "README.md"]) == [
        "autoapply/next_steps.yaml", "tests/test_next_steps.py", "tests/fixtures/next_steps/a.json"]


def test_claude_gets_no_shell_and_only_the_facts_files():
    tools = cli.draft_tools(Path("/state/review-x.json"))
    assert not [t for t in tools if t.startswith("Bash")]
    assert "Edit(./autoapply/next_steps.yaml)" in tools and "Edit(./autoapply/work_search_states.yaml)" in tools
    assert "Write(//state/review-x.json)" in tools
    assert not [t for t in tools if t in ("Read", "Edit", "Write", "Glob", "Grep")]   # never unscoped
    assert "WebFetch" in tools and "WebSearch" in tools
    review = cli.review_tools(Path("/state/review-x.json"))
    assert not [t for t in review if t.startswith(("Bash", "Write(./"))] and "WebFetch" in review


def test_next_steps_is_rewritten_the_house_way(tmp_path):
    f = tmp_path / "next_steps.yaml"
    f.write_text("# header\n# more\nversion: 2026-12-07.1\nchecked: '2026-12-07'\nsteps:\n- id: a\n  body:   x\n")
    cli.normalize_steps(f)
    assert f.read_text() == "# header\n# more\nversion: 2026-12-07.1\nchecked: '2026-12-07'\nsteps:\n- id: a\n  body: x\n"


def test_tests_run_sealed():
    cmd = cli.sealed_test_cmd(Path("/clone"))
    assert cmd[:3] == ["docker", "run", "--rm"] and "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
    assert "/clone:/w:ro" in cmd


def test_normalizing_the_real_file_changes_nothing(tmp_path):
    f = tmp_path / "next_steps.yaml"
    f.write_text((ROOT / "autoapply/next_steps.yaml").read_text())
    cli.normalize_steps(f)
    assert f.read_text() == (ROOT / "autoapply/next_steps.yaml").read_text()


def test_pr_zero_means_no_pr(capsys):
    assert cli.v_pr("0") == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "head": None, "state": None, "merged": False, "branch": None}
