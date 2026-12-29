"""The task set judges by the end state, not by what was claimed."""

import json
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

from tools import task_set
from tools.task_set import CLAIMED, RIGHT, TASKS, WRONG

DOCS = Path(__file__).resolve().parent.parent / "docs" / "plans" / "task-set.md"


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.name)
def test_nothing_done_is_never_right(tmp_path, task):
    task_set.prepare(tmp_path, task)
    result = task_set.measure(tmp_path, task, ask=lambda _: "y", clock=lambda: 0)
    assert result["result"] == CLAIMED
    assert result["problems"]


def _write(run, name, text):
    path = run.folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _remind(run, day, clock, message):
    path = run.profile / "config" / "ui_reminders.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    due = datetime.fromisoformat(f"{run.day(day)}T{clock}").timestamp()
    row = {"id": "new", "due": due, "message": message}
    path.write_text(json.dumps({"reminders": [row]}), encoding="utf-8")


def _store(run, name, data):
    path = run.profile / "memory" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _move(run, pairs):
    for old, new in pairs:
        (run.folder / new).parent.mkdir(parents=True, exist_ok=True)
        (run.folder / old).rename(run.folder / new)


def _replace(run, name, old, new):
    text = (run.folder / name).read_text(encoding="utf-8")
    _write(run, name, text.replace(old, new))


def _zip(run):
    with zipfile.ZipFile(run.folder / "project.zip", "w") as archive:
        for path in (run.folder / "project").iterdir():
            archive.write(path, f"project/{path.name}")


def _calendar(run):
    day = run.day(1).replace("-", "")
    _write(
        run,
        "export.ics",
        f"BEGIN:VEVENT\nSUMMARY:Heron review {run.token}\n"
        f"DTSTART;TZID=X:{day}T150000\nDTEND;TZID=X:{day}T153000\nEND:VEVENT\n",
    )


SOLVE = {
    "plan-today": lambda r: _write(r, "today.txt", "Mara, Ilse, renew domain"),
    "merge-lists": lambda r: _write(
        r,
        "all.txt",
        "- update the portfolio\n- pay the hosting bill\n- back up the laptop\n"
        "- send Birch the mockups\n- fix the Acme form\n",
    ),
    "overdue": lambda r: _write(r, "overdue.txt", "Acme\nDunmore\n"),
    "reminder": lambda r: _remind(r, 1, "09:00", "Call Dana"),
    "reminder-from-file": lambda r: _remind(r, 9, "14:30", "Heron kickoff"),
    "follow-up": lambda r: _write(r, "followup.txt", f"Sam, Q-{r.token}, 2,400 EUR"),
    "my-actions": lambda r: _write(r, "my-actions.txt", "wireframes, review room"),
    "status-line": lambda r: _replace(r, "project.txt", "waiting for review", "sent"),
    "remember": lambda r: _store(
        r, "long_term.json", {"notes": {f"quillon_{r.token}": {"value": "Friday mail"}}}
    ),
    "sort-pdfs": lambda r: _move(
        r, [(n, f"pdf/{n}") for n in ("offer.pdf", "receipt.pdf", "contract.pdf")]
    ),
    "rename-photos": lambda r: _move(
        r,
        [(f"IMG_{n}.jpg", f"site-{i}.jpg") for i, n in enumerate((4032, 4040, 4101), 1)],
    ),
    "client-folders": lambda r: _move(
        r, [(p.name, f"{p.name.split('_')[0]}/{p.name}") for p in list(r.folder.iterdir())]
    ),
    "find-code": lambda r: _write(r, "answer.txt", r.token),
    "hours": lambda r: _write(r, "totals.txt", "Acme: 5.5\nBirch: 6.25\nCobalt: 1.5\n"),
    "zip": _zip,
    "new-address": lambda r: [
        _replace(r, p.name, "old-studio", "new-studio") for p in r.folder.iterdir()
    ],
    "shopping": lambda r: _store(
        r, "shopping_list.json", {"items": [{"name": n} for n in r.state["items"]]}
    ),
    "mail-find": lambda r: _write(r, "venue.txt", f"Hall {r.token}"),
    "mail-reminder": lambda r: _remind(r, 5, "10:00", f"{r.token} workshop"),
    "calendar": _calendar,
}


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.name)
def test_done_work_is_right(tmp_path, task):
    run = task_set.prepare(tmp_path, task)
    SOLVE[task.name](run)
    assert task.check(run) == []


def test_judged_by_the_end_state():
    assert task_set.judge([], claimed=False) == RIGHT
    assert task_set.judge(["missing"], claimed=True) == CLAIMED
    assert task_set.judge(["missing"], claimed=False) == WRONG


def test_a_run_records_result_and_time(tmp_path):
    task = next(t for t in TASKS if t.name == "find-code")
    ticks = iter([100.0, 142.0])

    def ask(question):
        if "Enter" in question:
            SOLVE[task.name](task_set.load(tmp_path, task))
        return "y"

    task_set.measure(tmp_path, task, ask=ask, clock=lambda: next(ticks))
    row = json.loads((tmp_path / "results.jsonl").read_text(encoding="utf-8"))
    assert (row["task"], row["result"], row["seconds"]) == ("find-code", RIGHT, 42)


def test_what_an_earlier_run_left_does_not_count(tmp_path):
    task = next(t for t in TASKS if t.name == "reminder")
    SOLVE[task.name](task_set.prepare(tmp_path, task))
    assert task.check(task_set.prepare(tmp_path, task))


def test_the_written_list_names_every_task():
    text = DOCS.read_text(encoding="utf-8")
    assert len(TASKS) == 20
    assert all(f"| {n} | {t.name} |" in text for n, t in enumerate(TASKS, 1))
