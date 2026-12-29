"""A run that hangs on GitHub ends early and shows where, also outside a test."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

HANGS = {
    "a thread left behind": """
import threading, time
def test_one():
    threading.Thread(target=left_behind).start()
def left_behind():
    time.sleep(60)
""",
    "Python's lock is held": """
import re
def left_behind():
    re.match("(a+)+$", "a" * 60 + "b")
def test_one():
    left_behind()
""",
    "before the tests": """
import time
def left_behind():
    time.sleep(60)
left_behind()
""",
}


@pytest.mark.parametrize("code", HANGS.values(), ids=HANGS)
def test_a_run_that_hangs_ends_and_says_where(tmp_path, code):
    (tmp_path / "test_hangs.py").write_text(code, encoding="utf-8")
    env = os.environ | {
        "GITHUB_ACTIONS": "true",
        "JARVIS_TEST_STUCK": "4",
        "PYTHONPATH": os.pathsep.join(map(str, Path(__file__).parents[:2])),
    }
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "conftest", "test_hangs.py"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=50,
    )
    assert done.returncode == 1
    assert "left_behind" in done.stderr
