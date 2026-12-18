"""The two shell scripts, run for real against stub commands."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture
def box(tmp_path):
    """A throwaway project whose uv, osascript, curl and open only record their calls."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "data").mkdir()
    for name in ("arb", "refresh.sh"):
        shutil.copy(SCRIPTS / name, tmp_path / "scripts" / name)
    bin_ = tmp_path / ".local/bin"
    bin_.mkdir(parents=True)
    calls = tmp_path / "calls"

    def stub(name, body="exit 0"):
        f = bin_ / name
        f.write_text(f'#!/bin/sh\necho "{name} $*" >> "{calls}"\n{body}\n')
        f.chmod(0o755)

    def run(*cmd):
        calls.write_text("")
        env = {"HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}"}
        r = subprocess.run(["/bin/zsh", *cmd], cwd=tmp_path, env=env, capture_output=True, text=True)
        return r, calls.read_text()

    for name in ("uv", "osascript", "curl", "open"):
        stub(name)
    box = type("Box", (), {})()
    box.stub, box.run = stub, run
    return box


def fail_on(word):
    return f'case "$*" in *{word}*) exit 1;; esac'


def test_quiet_when_the_refresh_works(box):
    r, calls = box.run("scripts/refresh.sh")
    assert r.returncode == 0 and "osascript" not in calls
    assert calls.index("auto-backup") < calls.index("ingest.py")
    assert calls.index("brews.py --quiet") < calls.index("ingest.py")


def test_failure_notifies_then_recovery_notifies_once(box):
    box.stub("uv", fail_on("ingest.py"))
    r, calls = box.run("scripts/refresh.sh")
    assert r.returncode == 1 and "Refresh failed" in calls
    box.stub("uv")
    r, calls = box.run("scripts/refresh.sh")
    assert r.returncode == 0 and "working again" in calls
    _, calls = box.run("scripts/refresh.sh")
    assert "osascript" not in calls


def test_backup_failure_notifies_and_the_refresh_still_runs(box):
    box.stub("uv", fail_on("auto-backup"))
    r, calls = box.run("scripts/refresh.sh")
    assert r.returncode == 0 and "Backup failed" in calls and "ingest.py" in calls


@pytest.mark.parametrize("args,page", [((), ""), (("desk",), "desk"), (("leads",), "opportunities"), (("sample",), "sample")])
def test_arb_opens_the_page_when_the_server_answers(box, args, page):
    r, calls = box.run("scripts/arb", *args)
    assert r.returncode == 0 and f"open http://localhost:8788/{page}\n" in calls


@pytest.mark.parametrize("args", [(), ("desk",), ("leads",), ("sample",)])
def test_arb_does_not_open_a_dead_tab(box, args):
    box.stub("curl", "exit 7")
    r, calls = box.run("scripts/arb", *args)
    assert r.returncode == 1 and "arb restart" in r.stderr and "open " not in calls


def test_rerate_goes_through_the_refresh(box):
    r, calls = box.run("scripts/arb", "rerate")
    assert r.returncode == 0 and "auto-backup" in calls and "ingest.py --rerate" in calls


def test_quiet_news_day_is_not_a_failure(box):
    box.stub("uv", fail_on("ingest.py"))
    box.run("scripts/refresh.sh")  # a real failure first, so the marker exists
    box.stub("uv", 'case "$*" in *ingest.py*) exit 3;; esac')
    r, calls = box.run("scripts/refresh.sh")
    assert r.returncode == 0 and "Refresh failed" not in calls and "working again" in calls
