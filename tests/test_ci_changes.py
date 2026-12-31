"""A pull request must run the tests that its files can break."""

import re
from pathlib import Path

import pytest

from tools.ci_changes import RULES, jobs

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("file", "needed"),
    [
        ("core/trust.py", "python"),
        ("locales/ui/ru.json", "python"),
        ("docs/plugins.md", "python"),
        ("gui/stage.py", "python qt"),
        ("core/ipc/messages.py", "python rust"),
        ("config/jarvis.ico", "python rust"),
        (".github/workflows/tests.yml", "python qt rust"),
        ("tools/ci_changes.py", "python qt rust"),
        ("android/app/build.gradle.kts", ""),
        (".github/workflows/android.yml", ""),
        ("desktop/crates/app/src/tour.rs", "rust promises"),
        ("docs/ARCHITECTURE.md", "promises"),
        ("README.md", "promises"),
        ("HANDOFF.md", ""),
    ],
)
def test_a_change_runs_what_it_can_break(file, needed):
    assert {name for name, runs in jobs([file]).items() if runs} == set(needed.split())


def test_the_unit_tests_already_hold_the_promises():
    assert not jobs(["README.md", "main.py"])["promises"]


def test_without_a_pull_request_everything_runs():
    assert {name for name, runs in jobs(None).items() if runs} == {
        "python",
        "qt",
        "rust",
    }


def test_the_workflow_uses_every_answer():
    for name in RULES:
        assert f"steps.find.outputs.{name} }}}}" in WORKFLOW
        assert f"needs.changes.outputs.{name} == 'true'" in WORKFLOW


def test_every_test_that_reads_the_documents_or_the_window_is_in_that_job():
    """Else a change to those shows green and breaks the next release."""
    reads = re.compile(r'desktop/crates|/ "(desktop|docs)"|core\.ipc\.rust')
    readers = {
        f"tests/{file.name}"
        for file in (ROOT / "tests").glob("test_*.py")
        if file.name != Path(__file__).name
        and reads.search(file.read_text(encoding="utf-8"))
    }
    job = WORKFLOW.split("\n  promises:\n", 1)[1].split("\n  pyside6", 1)[0]
    assert readers == set(re.findall(r"tests/test_\w+\.py", job))
