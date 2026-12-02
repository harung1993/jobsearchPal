import json
import os
import stat
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from autoapply import agentlogin, classify, config
from test_setup import fresh  # noqa: F401  (the fixture)

TOKEN = "sk-ant-oat01-" + "a" * 60
REAL_WARNING = agentlogin.login_warning  # conftest swaps it out for every other test


def test_clean_token():
    assert agentlogin.clean_token(f"  {TOKEN[:30]}\n{TOKEN[30:]} ") == (TOKEN, None)
    assert agentlogin.clean_token("")[0] is None
    assert agentlogin.clean_token("hello world")[0] is None
    assert agentlogin.clean_token("sk-ant-<script>alert(1)</script>")[0] is None


def test_claude_token_saved_only_when_it_works(fresh, monkeypatch):  # noqa: F811
    s, c = fresh
    monkeypatch.delenv(agentlogin.TOKEN_KEY, raising=False)
    config.FROM_SECRETS.discard(agentlogin.TOKEN_KEY)
    monkeypatch.setattr(classify, "test_source", lambda name, pr: {"ok": False, "error": "401 invalid token"})
    r = c.post("/setup/claude-token", data={"token": TOKEN})
    assert "Not saved" in r.text and "401 invalid token" in r.text
    assert not os.environ.get(agentlogin.TOKEN_KEY)
    seen = {}
    monkeypatch.setattr(classify, "test_source",
                        lambda name, pr: seen.update(tok=os.environ.get(agentlogin.TOKEN_KEY)) or {"ok": True, "kind": "interview"})
    r = c.post("/setup/claude-token", data={"token": TOKEN})
    assert "Claude is signed in" in r.text and seen["tok"] == TOKEN
    assert TOKEN not in c.get("/setup").text and TOKEN not in c.get("/settings?tab=daily").text  # never shown again
    assert stat.S_IMODE((s.data_dir / "secrets.json").stat().st_mode) == 0o600
    # The daily run picks it up through `autoapply agent-exec`: in the child's environment, never printed,
    # and the other saved secrets (here a Gmail app password) are not passed on.
    secrets = json.loads((s.data_dir / "secrets.json").read_text())
    (s.data_dir / "secrets.json").write_text(json.dumps({**secrets, "GMAIL_APP_PASSWORD": "app-pass-1"}))
    env = {k: v for k, v in os.environ.items() if k not in (agentlogin.TOKEN_KEY, "GMAIL_APP_PASSWORD")}
    (s.root / "config.yaml").write_text((s.root / "config.example.yaml").read_text())
    env["PYTHONPATH"] = str(Path(agentlogin.__file__).resolve().parents[1])  # this checkout, not an installed copy
    child = ("import os; print(os.environ.get('" + agentlogin.TOKEN_KEY + "') == '" + TOKEN + "',"
             " 'GMAIL_APP_PASSWORD' in os.environ, os.environ.get('AUTOAPPLY_AGENT_ENV'))")
    out = subprocess.run([sys.executable, "-m", "autoapply.cli", "--config", str(s.root / "config.yaml"), "agent-exec",
                          "--", sys.executable, "-c", child], capture_output=True, text=True, env=env, cwd=s.root)
    assert out.stdout.strip() == "True False 1", out.stderr[-800:]
    assert TOKEN not in out.stdout + out.stderr
    r = c.post("/setup/claude-token", data={"action": "forget", "back": "settings"}, follow_redirects=False)
    assert r.headers["location"].startswith("/settings?tab=daily") and not os.environ.get(agentlogin.TOKEN_KEY)


def test_codex_device_login_shows_link_and_code(tmp_path, monkeypatch):
    fake = tmp_path / "codex"
    fake.write_text("#!/bin/sh\necho 'Open \033[1mhttps://auth.openai.com/codex/device\033[0m and enter'\n"
                    "echo 'ABCD-12345'\nsleep 30\n")
    fake.chmod(0o755)
    monkeypatch.setattr(agentlogin, "find_cli", lambda name: str(fake))
    monkeypatch.setenv("HOME", str(tmp_path))
    agentlogin.start_codex()
    for _ in range(50):
        st = agentlogin.codex_state()
        if st["code"]:
            break
        time.sleep(0.1)
    assert st["running"] and st["url"] == "https://auth.openai.com/codex/device" and st["code"] == "ABCD-12345"
    assert agentlogin.start_codex()["code"] == "ABCD-12345"  # a second click reuses the waiting login
    agentlogin.cancel_codex()
    time.sleep(0.3)
    assert not agentlogin.codex_state()["running"] and not agentlogin.codex_state()["signed_in"]


# ---- a browser sign-in runs out about 30 days in (ubuntu server, 2026-11-28) ---------------------------

def _login_file(home: Path, ends: datetime | None, **extra):
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    oauth = {"accessToken": "x", "refreshToken": "y", "expiresAt": 0, **extra}
    if ends is not None:
        oauth["refreshTokenExpiresAt"] = int(ends.timestamp() * 1000)
    (home / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": oauth}))


def test_claude_login_states(tmp_path, monkeypatch):
    monkeypatch.delenv(agentlogin.TOKEN_KEY, raising=False)
    now = datetime(2026, 11, 30, 6, 30)
    assert agentlogin.claude_login(tmp_path, now)["state"] == "none"
    _login_file(tmp_path, datetime(2026, 11, 28, 21, 35))
    assert agentlogin.claude_login(tmp_path, now)["state"] == "expired"
    _login_file(tmp_path, now + timedelta(days=3))
    assert agentlogin.claude_login(tmp_path, now)["state"] == "expiring"
    _login_file(tmp_path, now + timedelta(days=20))
    assert agentlogin.claude_login(tmp_path, now)["state"] == "ok"
    _login_file(tmp_path, None)  # an older Claude Code that doesn't write the end date
    assert agentlogin.claude_login(tmp_path, now)["state"] == "ok"
    monkeypatch.setenv(agentlogin.TOKEN_KEY, TOKEN)  # a setup-token token wins over the stale file
    _login_file(tmp_path, datetime(2026, 11, 28))
    assert agentlogin.claude_login(tmp_path, now)["state"] == "token"


def test_login_warning_names_the_fix(tmp_path, monkeypatch):
    monkeypatch.delenv(agentlogin.TOKEN_KEY, raising=False)
    now = datetime(2026, 11, 30, 6, 30)
    _login_file(tmp_path, datetime(2026, 11, 28, 21, 35))
    w = REAL_WARNING(tmp_path, now)
    assert "ran out on Nov 28" in w and "email sorting" in w and "claude setup-token" in w
    _login_file(tmp_path, now + timedelta(days=2))
    assert "runs out on Dec 2" in REAL_WARNING(tmp_path, now)
    _login_file(tmp_path, now + timedelta(days=20))
    assert REAL_WARNING(tmp_path, now) is None


@pytest.mark.ai_call
def test_expired_sign_in_error_says_what_to_do(monkeypatch):
    out = json.dumps({"is_error": True, "result": "Failed to authenticate: OAuth session expired and could not be refreshed"})
    monkeypatch.setattr(classify, "find_cli", lambda name: "/usr/bin/claude")
    monkeypatch.setattr(classify.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout=out, stderr=""))
    try:
        classify._ask_claude("sort these", "haiku")
    except RuntimeError as e:
        assert "sign-in ran out" in str(e) and "claude setup-token" in str(e)
    else:
        raise AssertionError("expected a RuntimeError")
