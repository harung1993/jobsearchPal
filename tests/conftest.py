import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def _no_leaked_finish_key():
    """Creating an account makes the `autoapply finish` key in os.environ; keep it from leaking between tests."""
    from autoapply import config
    before = os.environ.pop("AUTOAPPLY_TOKEN", None)
    yield
    os.environ.pop("AUTOAPPLY_TOKEN", None)
    config.FROM_SECRETS.discard("AUTOAPPLY_TOKEN")
    if before is not None:
        os.environ["AUTOAPPLY_TOKEN"] = before


@pytest.fixture(autouse=True)
def _no_real_claude_login(monkeypatch):
    """The brief reads this machine's Claude sign-in; on a server whose login ran out every brief test would change."""
    from autoapply import agentlogin
    monkeypatch.setattr(agentlogin, "login_warning", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _fast_fill_pace(monkeypatch):
    """The filler types at a person's pace in production (fillers/pace.py); tests run it fast unless they ask."""
    monkeypatch.setenv("AUTOAPPLY_FILL_PACE", "fast")


@pytest.fixture(autouse=True)
def _no_real_ai(request, monkeypatch):
    """No test may call the real Claude or Codex: on a machine that is signed in, an upload test once ran a real
    resume rebuild. A test that needs a reply patches these itself; any call that reaches the guard fails the test.
    Tests of the call functions themselves fake the command line and opt out with @pytest.mark.ai_call."""
    if request.node.get_closest_marker("ai_call"):
        yield
        return
    from autoapply import classify, oneshot
    called = []

    def guard(name):
        def refuse(*a, **k):
            called.append(name)
            raise RuntimeError(f"a test called the real {name}")
        return refuse
    monkeypatch.setattr(oneshot, "ask_claude", guard("oneshot.ask_claude"))
    monkeypatch.setattr(classify, "_ask_claude", guard("classify._ask_claude"))
    monkeypatch.setattr(classify, "_ask_codex", guard("classify._ask_codex"))
    yield
    if called:
        pytest.fail(f"this test called a real AI: {', '.join(called)}; patch it in the test")


def pytest_configure(config):
    config.addinivalue_line("markers", "ai_call: the test calls an AI call function with its command line faked")
