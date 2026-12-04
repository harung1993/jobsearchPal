"""Weekly facts check, part 7: ubuntu pulls an approved facts batch, and nothing else (2026-12-04)."""
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "facts_weekly" / "pull_facts.sh"


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _setup(tmp_path):
    origin, work, live = tmp_path / "origin.git", tmp_path / "work", tmp_path / "live"
    git("init", "-q", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    git("clone", "-q", str(origin), str(work), cwd=tmp_path)
    for d in ("autoapply", "tools/facts_weekly", "data"):
        (work / d).mkdir(parents=True, exist_ok=True)
    (work / "autoapply/next_steps.yaml").write_text("version: 1\n")
    (work / "autoapply/web.py").write_text("x = 1\n")
    shutil.copy(ROOT / "tools/facts_weekly/allowed_paths.txt", work / "tools/facts_weekly/allowed_paths.txt")
    for a in (("config", "user.email", "t@example.com"), ("config", "user.name", "t")):
        git(*a, cwd=work)
    git("add", "-A", cwd=work)
    git("commit", "-qm", "base", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    git("clone", "-q", str(origin), str(live), cwd=tmp_path)
    (live / "data").mkdir()
    (live / "data/app.db").write_text("people's data")
    return work, live


def _run(live):
    env = {**os.environ, "NO_RESTART": "1", "NO_INSTALL": "1"}
    return subprocess.run(["bash", str(SCRIPT), str(live)], capture_output=True, text=True, env=env)


def _change(work, path, text):
    (work / path).write_text(text)
    git("commit", "-qam", f"change {path}", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)


def test_nothing_new_is_silent(tmp_path):
    _, live = _setup(tmp_path)
    r = _run(live)
    assert r.returncode == 0 and r.stdout.strip() == ""


def test_facts_only_change_is_pulled_and_data_backed_up(tmp_path):
    work, live = _setup(tmp_path)
    _change(work, "autoapply/next_steps.yaml", "version: 2\n")
    r = _run(live)
    assert r.returncode == 0 and r.stdout.startswith("pulled "), r.stdout + r.stderr
    assert (live / "autoapply/next_steps.yaml").read_text() == "version: 2\n"
    assert list((tmp_path / "facts-backups").glob("live-data-*.tgz"))
    assert not [p for p in live.iterdir() if p.name.endswith(".tgz")]
    assert (live / "data/app.db").read_text() == "people's data"


def test_any_other_change_is_refused(tmp_path):
    work, live = _setup(tmp_path)
    before = git("rev-parse", "HEAD", cwd=live)
    _change(work, "autoapply/next_steps.yaml", "version: 2\n")
    _change(work, "autoapply/web.py", "x = 2\n")
    r = _run(live)
    assert r.returncode == 0 and r.stdout.startswith("refused: ") and "autoapply/web.py" in r.stdout
    assert git("rev-parse", "HEAD", cwd=live) == before


def test_a_rename_into_an_allowed_folder_is_refused(tmp_path):
    work, live = _setup(tmp_path)
    before = git("rev-parse", "HEAD", cwd=live)
    (work / "tests/fixtures/next_steps").mkdir(parents=True)
    git("mv", "autoapply/web.py", "tests/fixtures/next_steps/web.py", cwd=work)
    git("commit", "-qm", "move", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    r = _run(live)
    assert r.stdout.startswith("refused: ") and "autoapply/web.py" in r.stdout, r.stdout
    assert git("rev-parse", "HEAD", cwd=live) == before
