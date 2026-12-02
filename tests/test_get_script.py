"""The one-command install (scripts/get.sh): run with stand-in docker, git, curl and id that log what they were asked."""
import os
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "get.sh"

STUBS = {
    "docker": 'echo "docker $*" >> "$LOG"; [ "${NO_DAEMON:-}" = 1 ] && [ "$1" = info ] && exit 1; '
              '[ "${UP_FAILS:-}" = 1 ] && [ "$2" = up ] && exit 1; '
              '[ "${FAIL_FINISH:-}" = 1 ] && [ "$2" = --profile ] && [ "$4" = up ] && exit 1; exit 0',
    "git": 'echo "git $*" >> "$LOG"; if [ "$1" = clone ]; then mkdir -p "${@: -1}/.git"; touch "${@: -1}/docker-compose.yml"; fi',
    "curl": 'echo "curl $*" >> "$LOG"; case "$*" in *%{http_code}*) printf 200;; esac',
    "id": 'case "$1" in -u) echo "${FAKE_UID:-1000}";; -g) echo "${FAKE_GID:-1000}";; esac',
    "uname": "echo Linux",
}


@pytest.fixture
def env(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, body in STUBS.items():
        p = bin_ / name
        p.write_text("#!/bin/bash\n" + body + "\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "log"
    log.touch()
    e = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(home), "LOG": str(log), "JSP_NO_OPEN": "1", "JSP_WAIT": "2"}
    return e, home, log


def run(e, **extra):
    return subprocess.run(["bash", str(SCRIPT)], env={**e, **extra}, capture_output=True, text=True, timeout=30)


def test_fresh_install_clones_starts_and_prints_the_address(env):
    e, home, log = env
    r = run(e)
    assert r.returncode == 0, r.stderr
    calls = log.read_text()
    assert "git clone --depth 1 https://github.com/palStack-io/jobsearchPal.git " + str(home / "jobsearchPal") in calls
    assert "docker compose up -d" in calls
    assert calls.index("git clone") < calls.index("docker compose up -d")
    assert "http://localhost:8787/" in r.stdout


def test_another_user_id_is_written_to_env_once(env):
    e, home, log = env
    assert run(e, FAKE_UID="501", FAKE_GID="20").returncode == 0
    assert run(e, FAKE_UID="501", FAKE_GID="20").returncode == 0
    text = (home / "jobsearchPal" / ".env").read_text()
    assert text.count("APP_UID=501") == 1 and text.count("APP_GID=20") == 1


def test_uid_1000_needs_no_env_lines(env):
    e, home, log = env
    assert run(e).returncode == 0
    env_file = home / "jobsearchPal" / ".env"
    assert not env_file.exists() or "APP_UID" not in env_file.read_text()


def test_no_docker_running_stops_before_downloading(env):
    e, home, log = env
    r = run(e, NO_DAEMON="1")
    assert r.returncode != 0
    assert "Docker" in r.stderr + r.stdout
    assert "git clone" not in log.read_text() and not (home / "jobsearchPal").exists()


def test_running_it_again_updates_instead_of_cloning(env):
    e, home, log = env
    assert run(e).returncode == 0
    log.write_text("")
    assert run(e).returncode == 0
    calls = log.read_text()
    assert "git clone" not in calls and "pull --ff-only" in calls and "docker compose up -d" in calls


def test_a_folder_that_is_not_jobsearchpal_is_left_alone(env):
    e, home, log = env
    (home / "jobsearchPal").mkdir()
    (home / "jobsearchPal" / "notes.txt").write_text("mine")
    r = run(e)
    assert r.returncode != 0 and "JSP_DIR" in r.stderr + r.stdout
    assert "docker compose up" not in log.read_text()


def test_web_starts_alone_first_so_the_shared_volume_is_made_once(env):
    # On a fresh install web and scheduler racing to fill the new agent-home volume failed with "file exists" (llm, 2026-12-02).
    e, home, log = env
    assert run(e).returncode == 0
    ups = [l for l in log.read_text().splitlines() if l.startswith("docker compose") and " up " in f"{l} "]
    # Open it ready to send (2026-12-02): the browser on this computer starts with the rest, as its own step.
    assert ups == ["docker compose up -d web", "docker compose up -d", "docker compose --profile finish up -d finish finish-proxy"]


def test_a_failed_start_says_where_to_look(env):
    e, home, log = env
    r = run(e, UP_FAILS="1")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "docs/setup.md" in out and "docker compose logs" in out


def test_compose_starts_the_scheduler_after_web():
    # The same volume race for anyone running plain `docker compose up -d` on a fresh install.
    import yaml
    compose = yaml.safe_load((SCRIPT.parent.parent / "docker-compose.yml").read_text())
    assert "web" in compose["services"]["scheduler"].get("depends_on", [])


def test_an_earlier_install_in_auto_apply_is_updated_not_duplicated(env):
    # The README before 2026-12-02 cloned into ~/auto-apply; a second copy would fight it for port 8787.
    e, home, log = env
    old = home / "auto-apply"
    (old / ".git").mkdir(parents=True)
    (old / "docker-compose.yml").touch()
    r = run(e)
    assert r.returncode == 0, r.stderr
    calls = log.read_text()
    assert "git clone" not in calls and f"git -C {old} pull --ff-only" in calls
    assert not (home / "jobsearchPal").exists()


def test_jsp_dir_wins_over_an_earlier_install(env):
    e, home, log = env
    (home / "auto-apply" / ".git").mkdir(parents=True)
    assert run(e, JSP_DIR=str(home / "fresh")).returncode == 0
    assert "git clone --depth 1 https://github.com/palStack-io/jobsearchPal.git " + str(home / "fresh") in log.read_text()


def test_new_installs_have_the_server_browser_on():
    import yaml
    cfg = yaml.safe_load((SCRIPT.parent.parent / "config.example.yaml").read_text())
    assert cfg["finish"]["on_server"] is True and cfg["finish"]["host"] == "finish"


def test_a_browser_box_that_fails_to_start_only_warns(env):
    e, home, log = env
    r = run(e, FAIL_FINISH="1")
    assert r.returncode == 0, r.stderr
    assert "browser" in (r.stdout + r.stderr).lower() and "jobsearchPal is running" in r.stdout


def test_an_update_leaves_the_browser_box_off_when_it_was_never_turned_on(env):
    e, home, log = env
    d = home / "jobsearchPal"
    (d / ".git").mkdir(parents=True)
    (d / "docker-compose.yml").write_text("services: {}\n")
    (d / "config.yaml").write_text("search:\n  title_keywords: [analyst]\n")
    r = run(e)
    assert r.returncode == 0, r.stderr
    assert "--profile finish" not in log.read_text()
