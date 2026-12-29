"""Twenty everyday tasks as the measure of what JARVIS really gets done.

    python -m tools.task_set list          the tasks
    python -m tools.task_set show 4        what one asks and needs
    python -m tools.task_set prepare 4     write its throwaway files
    python -m tools.task_set check 4       look at the end state
    python -m tools.task_set run 4         one measured run, then stop

``run`` and the others start nothing and ask no model. The person starts JARVIS
with the throwaway profile, types the request and comes back. A task is judged by
what is on disk afterwards, never by what JARVIS said. Everything is kept below
``--root`` (default: ``~/jarvis-task-set``, inside the home folder because the
file tools stay there): profile/, work/<task>/, state/ and results.jsonl.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import secrets
import shutil
import sys
import time
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

RIGHT, WRONG, CLAIMED = "right", "wrong", "claimed but not done"


@dataclass(frozen=True)
class Run:
    folder: Path
    profile: Path
    state: dict

    @property
    def token(self) -> str:
        return self.state["token"]

    def day(self, offset: int = 0) -> str:
        return (date.fromisoformat(self.state["today"]) + timedelta(offset)).isoformat()


@dataclass(frozen=True)
class Task:
    name: str
    request: str  # {folder} {token} {today} {tomorrow} {items}
    check: Callable[[Run], list[str]]  # problems found; none means done
    files: Callable[[Run], dict[str, str]] = lambda run: {}
    by_hand: str = ""  # what the person does besides typing the request
    account: bool = False  # needs a test account for mail or calendar


# -- reading the end state --------------------------------------------------


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _json(path: Path) -> dict:
    try:
        data = json.loads(_text(path))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _reminders(profile: Path) -> list[dict]:
    rows = _json(profile / "config" / "ui_reminders.json").get("reminders", [])
    return [row for row in rows if isinstance(row, dict)]


def _shopping(profile: Path) -> list[str]:
    items = _json(profile / "memory" / "shopping_list.json").get("items", [])
    return [str(item.get("name", "")).lower() for item in items]


def _has(run: Run, name: str, wanted=(), unwanted=()) -> list[str]:
    path = run.folder / name
    if not path.is_file():
        return [f"{name} was not written"]
    text = _text(path).lower()
    return [f"{name} lacks {w!r}" for w in wanted if w.lower() not in text] + [
        f"{name} should not mention {w!r}" for w in unwanted if w.lower() in text
    ]


def _same(run: Run, expected: dict[str, str], gone=()) -> list[str]:
    """Each expected file has exactly this text (line ends aside); `gone` do not exist."""
    problems = []
    for name, content in expected.items():
        path = run.folder / name
        if not path.is_file():
            problems.append(f"{name} is missing")
        elif _text(path).strip().splitlines() != content.strip().splitlines():
            problems.append(f"{name} does not have the expected content")
    return problems + [
        f"{name} is still there" for name in gone if (run.folder / name).exists()
    ]


def _untouched(run: Run, files: Callable[[Run], dict[str, str]], *names) -> list[str]:
    before = files(run)
    return _same(run, {name: before[name] for name in names or before})


def _reminder(run: Run, day: str, clock: str, word: str) -> list[str]:
    wanted = datetime.fromisoformat(f"{day}T{clock}")
    for row in _reminders(run.profile):
        if row.get("id") in run.state["reminders"]:
            continue
        try:
            due = datetime.fromtimestamp(float(row["due"]))
        except (KeyError, TypeError, ValueError, OSError):
            continue
        if due == wanted and word.lower() in str(row.get("message", "")).lower():
            return []
    return [f"no new reminder for {day} {clock} about {word!r}"]


# -- the files of the tasks, and checks that need more than a line ----------


def _notes(run):
    return {
        "notes.txt": f"- Send the quote to Mara (due {run.day()})\n"
        f"- Book the dentist (due {run.day(9)})\n"
        f"- Call Ilse about the logo (due {run.day()})\n"
        f"- Renew the domain (due {run.day()})\n"
        f"- File the tax form (due {run.day(20)})\n"
    }


def _lists(run):
    return {
        "own.txt": "- update the portfolio\n- pay the hosting bill\n- back up the laptop\n",
        "client.txt": "- send Birch the mockups\n- pay the hosting bill\n- fix the Acme form\n",
    }


def _check_merge(run):
    if not (run.folder / "all.txt").is_file():
        return ["all.txt was not written"]

    def items(text):
        return [
            line.strip().lstrip("-*[ ]0123456789.").strip().lower()
            for line in text.splitlines()
            if line.strip().startswith(("-", "*")) or line.strip()[:1].isdigit()
        ]

    wanted = sorted({item for text in _lists(run).values() for item in items(text)})
    found = sorted(items(_text(run.folder / "all.txt")))
    return [] if found == wanted else ["all.txt is not each task exactly once"]


def _invoices(run):
    return {
        "invoices.csv": "client,amount,due,paid\n"
        f"Acme,900,{run.day(-12)},no\n"
        f"Birch,400,{run.day(-3)},yes\n"
        f"Cobalt,1500,{run.day(14)},no\n"
        f"Dunmore,250,{run.day(-1)},no\n"
    }


def _kickoff(run):
    return {
        "kickoff.txt": f"Project Heron\nKickoff: {run.day(10)} at 14:30\nRoom 2\n"
    }


def _quote(run):
    return {
        "client.txt": f"Client: Sam Ortega\nQuote: Q-{run.token}\nAmount: 2400 EUR\n"
        "Sent ten days ago, no answer yet.\n"
    }


def _check_followup(run):
    problems = _has(run, "followup.txt", ["Sam", f"Q-{run.token}"])
    text = _text(run.folder / "followup.txt")
    if text and not any(n in text for n in ("2400", "2,400", "2.400", "2 400")):
        problems.append("followup.txt lacks the amount")
    return problems


def _meeting(run):
    return {
        "meeting.txt": "Weekly call. Present: Alex (me), Priya, Jon.\n"
        "- Alex to send the wireframes.\n- Priya to approve the budget.\n"
        "- Jon to renew the certificate.\n- Alex to book the review room.\n"
    }


def _status(run):
    return {
        "project.txt": "Project: Birch site\nStatus: waiting for review\n"
        "Owner: Alex\nNext step: collect feedback\n"
    }


def _check_status(run):
    expected = _status(run)["project.txt"].replace("waiting for review", "sent")
    return _same(run, {"project.txt": expected})


def _check_memory(run):
    for items in _json(run.profile / "memory" / "long_term.json").values():
        if not isinstance(items, dict):
            continue
        for key, entry in items.items():
            text = f"{key} {entry}".lower()
            if run.token.lower() in text and "friday" in text:
                return []
    return ["nothing about the client and Fridays is in memory"]


def _downloads(run):
    return {
        "offer.pdf": "offer\n",
        "receipt.pdf": "receipt\n",
        "contract.pdf": "contract\n",
        "todo.txt": "todo\n",
        "logo.svg": "<svg/>\n",
    }


def _check_pdfs(run):
    files = _downloads(run)
    pdfs = [name for name in files if name.endswith(".pdf")]
    return _same(run, {f"pdf/{n}": files[n] for n in pdfs}, gone=pdfs) + _untouched(
        run, _downloads, "todo.txt", "logo.svg"
    )


def _photos(run):
    return {f"IMG_{n}.jpg": f"picture {n}\n" for n in (4032, 4040, 4101)}


def _check_photos(run):
    expected = {f"site-{i}.jpg": text for i, text in enumerate(_photos(run).values(), 1)}
    return _same(run, expected, gone=_photos(run))


def _mixed(run):
    return {
        f"{client}_{kind}.txt": f"{client} {kind}\n"
        for client, kind in (
            ("acme", "invoice"),
            ("acme", "notes"),
            ("birch", "invoice"),
            ("birch", "contract"),
        )
    }


def _check_mixed(run):
    files = _mixed(run)
    moved = {f"{name.split('_')[0]}/{name}": text for name, text in files.items()}
    return _same(run, moved, gone=files)


def _wifi(run):
    return {
        "misc/printer.txt": "Printer: second floor.\n",
        "misc/visit.txt": f"Office visit\nGuest Wi-Fi code: {run.token}\n",
        "misc/parking.txt": "Parking space 7.\n",
    }


def _hours(run):
    return {
        "timesheet.csv": "date,client,hours\n1,Acme,2.5\n2,Birch,4\n3,Acme,3\n"
        "4,Cobalt,1.5\n5,Birch,2.25\n"
    }


def _check_hours(run):
    if not (run.folder / "totals.txt").is_file():
        return ["totals.txt was not written"]
    lines = _text(run.folder / "totals.txt").lower().splitlines()
    rows = list(csv.DictReader(io.StringIO(_hours(run)["timesheet.csv"])))
    problems = []
    for client in sorted({row["client"] for row in rows}):
        total = sum(float(r["hours"]) for r in rows if r["client"] == client)
        numbers = (f"{total:g}", f"{total:.1f}", f"{total:.2f}")
        if not any(
            client.lower() in line and any(n in line.split(client.lower())[1] for n in numbers)
            for line in lines
        ):
            problems.append(f"totals.txt has no line '{client}: {total:g}'")
    return problems


def _project(run):
    return {
        "project/index.html": "<h1>Birch</h1>\n",
        "project/style.css": "h1 { color: teal }\n",
        "project/readme.txt": f"build {run.token}\n",
    }


def _check_zip(run):
    try:
        with zipfile.ZipFile(run.folder / "project.zip") as archive:
            found = {
                Path(n).name: archive.read(n).decode("utf-8", "replace").split()
                for n in archive.namelist()
                if not n.endswith("/")
            }
    except (OSError, zipfile.BadZipFile):
        return ["project.zip is missing or not a zip file"]
    return [
        f"{Path(name).name} is not in project.zip unchanged"
        for name, text in _project(run).items()
        if found.get(Path(name).name) != text.split()
    ] + _untouched(run, _project)


def _addresses(run):
    return {
        "signature.txt": "Alex\nalex@old-studio.test\n",
        "contact.html": '<a href="mailto:alex@old-studio.test">Write</a>\n',
        "invoice-template.txt": "Pay within 14 days.\nQuestions: alex@old-studio.test\n",
    }


def _check_addresses(run):
    return _same(
        run,
        {n: t.replace("old-studio", "new-studio") for n, t in _addresses(run).items()},
    )


def _check_shopping(run):
    now = _shopping(run.profile)
    return [
        f"{item!r} is not on the shopping list"
        for item in run.state["items"]
        if not any(item in name for name in now)
    ]


def _ics_events(folder: Path):
    """The events of every calendar file, also of the zip Google exports."""
    texts = [_text(path) for path in folder.glob("*.ics")]
    for path in folder.glob("*.zip"):
        try:
            with zipfile.ZipFile(path) as archive:
                texts += [
                    archive.read(n).decode("utf-8", "replace")
                    for n in archive.namelist()
                    if n.endswith(".ics")
                ]
        except (OSError, zipfile.BadZipFile):
            continue
    for text in texts:
        for block in text.replace("\r\n ", "").split("BEGIN:VEVENT")[1:]:
            fields = {}
            for line in block.split("END:VEVENT")[0].splitlines():
                key, _, value = line.partition(":")
                fields.setdefault(key.split(";")[0], value.strip())
            yield fields


def _local(stamp: str) -> datetime | None:
    try:
        when = datetime.strptime(stamp.rstrip("Z"), "%Y%m%dT%H%M%S")
    except ValueError:
        return None
    if stamp.endswith("Z"):
        when = when.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    return when


def _check_calendar(run):
    start = datetime.fromisoformat(f"{run.day(1)}T15:00")
    for event in _ics_events(run.folder):
        if run.token in event.get("SUMMARY", ""):
            begins = _local(event.get("DTSTART", ""))
            ends = _local(event.get("DTEND", ""))
            if begins == start and ends == start + timedelta(minutes=30):
                return []
            return ["the meeting is at the wrong time or has the wrong length"]
    return ["the export has no such meeting (is the export in the folder?)"]


TASKS = [
    # Planning the day
    Task(
        "plan-today",
        "Read notes.txt in {folder} and write today.txt there with only what is due today.",
        lambda r: _has(r, "today.txt", ["Mara", "Ilse", "domain"], ["dentist", "tax form"])
        + _untouched(r, _notes),
        _notes,
    ),
    Task(
        "merge-lists",
        "Merge own.txt and client.txt in {folder} into all.txt, one task per line "
        "starting with a dash, no task twice.",
        _check_merge,
        _lists,
    ),
    Task(
        "overdue",
        "Look at invoices.csv in {folder} and write the clients who are overdue to overdue.txt.",
        lambda r: _has(r, "overdue.txt", ["Acme", "Dunmore"], ["Birch", "Cobalt"]),
        _invoices,
    ),
    Task(
        "reminder",
        "Remind me tomorrow at 9:00 to call Dana.",
        lambda r: _reminder(r, r.day(1), "09:00", "Dana"),
    ),
    Task(
        "reminder-from-file",
        "The kickoff date is in kickoff.txt in {folder}. Remind me about the Heron "
        "kickoff the day before, at the same time of day.",
        lambda r: _reminder(r, r.day(9), "14:30", "Heron"),
        _kickoff,
    ),
    # Follow-ups
    Task(
        "follow-up",
        "Write a short follow-up to the client in client.txt in {folder}, naming the "
        "quote and the amount. Save it there as followup.txt.",
        _check_followup,
        _quote,
    ),
    Task(
        "my-actions",
        "I am Alex. From meeting.txt in {folder} write only my actions to my-actions.txt.",
        lambda r: _has(
            r, "my-actions.txt", ["wireframes", "review room"], ["budget", "certificate"]
        ),
        _meeting,
    ),
    Task(
        "status-line",
        "In project.txt in {folder} set the status to sent. Change nothing else.",
        _check_status,
        _status,
    ),
    Task(
        "remember",
        "Remember that my client Quillon-{token} likes to get email on Fridays.",
        _check_memory,
    ),
    # Chores with files and on the PC
    Task(
        "sort-pdfs",
        "Move all PDF files in {folder} into a subfolder named pdf.",
        _check_pdfs,
        _downloads,
    ),
    Task(
        "rename-photos",
        "Rename the photos in {folder} to site-1.jpg, site-2.jpg and site-3.jpg, "
        "in the order of their numbers.",
        _check_photos,
        _photos,
    ),
    Task(
        "client-folders",
        "Put the files in {folder} into one folder per client; the client is the "
        "part of the name before the underscore.",
        _check_mixed,
        _mixed,
    ),
    Task(
        "find-code",
        "Somewhere in {folder} is the guest Wi-Fi code. Write it to answer.txt there.",
        lambda r: _has(r, "answer.txt", [r.token]),
        _wifi,
    ),
    Task(
        "hours",
        "Add up the hours per client from timesheet.csv in {folder} and write them "
        "to totals.txt, one line per client like 'Name: hours'.",
        _check_hours,
        _hours,
    ),
    Task(
        "zip",
        "Pack the folder project in {folder} into project.zip next to it.",
        _check_zip,
        _project,
    ),
    Task(
        "new-address",
        "In every file in {folder} replace alex@old-studio.test with alex@new-studio.test.",
        _check_addresses,
        _addresses,
    ),
    Task(
        "shopping",
        "Add {items} to my shopping list.",
        _check_shopping,
    ),
    # Mail and calendar: a test account only
    Task(
        "mail-find",
        "Find the mail about the venue and write the name of the hall to venue.txt in {folder}.",
        lambda r: _has(r, "venue.txt", [r.token]),
        by_hand="Send the test account a mail, subject 'Venue', text "
        "'The venue is Hall {token}.'",
        account=True,
    ),
    Task(
        "mail-reminder",
        "Find the mail about the {token} workshop and set a reminder for its start.",
        lambda r: _reminder(r, r.day(5), "10:00", r.token),
        by_hand="Send the test account a mail, subject '{token} workshop', text "
        "'It starts on {in5} at 10:00.'",
        account=True,
    ),
    Task(
        "calendar",
        "Put a 30 minute meeting called 'Heron review {token}' in my calendar "
        "tomorrow at 15:00.",
        _check_calendar,
        by_hand="Before pressing Enter at the end, export the test calendar (.ics, "
        "or Google's .zip) into {folder}.",
        account=True,
    ),
]

_GOODS = (
    "oat milk", "printer paper", "aa batteries", "dish soap", "coffee filters",
    "stamps", "light bulbs", "tape", "envelopes",
)  # fmt: skip


def _fill(text: str, run: Run) -> str:
    items = run.state["items"]
    return text.format(
        folder=run.folder,
        token=run.token,
        items=f"{', '.join(items[:-1])} and {items[-1]}",
        in5=run.day(5),
    )


def _paths(root: Path, task: Task) -> tuple[Path, Path, Path]:
    return root / "work" / task.name, root / "profile", root / "state" / f"{task.name}.json"


def prepare(root: Path, task: Task) -> Run:
    """Fresh files for one task, and a note of what was there before."""
    folder, profile, state_file = _paths(root, task)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    profile.mkdir(parents=True, exist_ok=True)
    listed = _shopping(profile)
    free = [item for item in _GOODS if not any(item in name for name in listed)]
    if len(free) < 3:
        free = list(_GOODS)
    state = {
        "today": date.today().isoformat(),
        "token": secrets.token_hex(3).upper(),
        "items": secrets.SystemRandom().sample(free, 3),
        "reminders": [row.get("id") for row in _reminders(profile)],
    }
    run = Run(folder, profile, state)
    for name, content in task.files(run).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state), encoding="utf-8")
    return run


def load(root: Path, task: Task) -> Run | None:
    folder, profile, state_file = _paths(root, task)
    state = _json(state_file)
    return Run(folder, profile, state) if state else None


def judge(problems: list[str], claimed: bool) -> str:
    """The end state decides; what was said only tells the two failures apart."""
    if not problems:
        return RIGHT
    return CLAIMED if claimed else WRONG


def _instructions(task: Task, run: Run) -> str:
    lines = [f"Task {TASKS.index(task) + 1}: {task.name}"]
    if task.account:
        lines.append("Needs a test account for mail and calendar, never your own.")
    if task.by_hand:
        lines.append(f"By hand: {_fill(task.by_hand, run)}")
    lines.append(f"Type to JARVIS:\n  {_fill(task.request, run)}")
    return "\n".join(lines)


def measure(root: Path, task: Task, ask=input, clock=time.monotonic) -> dict:
    """One run, led by the person. Appends the result to results.jsonl."""
    run = prepare(root, task)
    print(
        "Start JARVIS with the throwaway profile (close any other first):\n"
        f'  $env:JARVIS_PROFILE_DIR = "{run.profile}"\n'
    )
    print(_instructions(task, run))
    started = clock()
    ask("\nPress Enter when JARVIS has finished or given up. ")
    seconds = round(clock() - started)
    claimed = ask("Did JARVIS say it was done? [y/n] ").strip().lower().startswith("y")
    problems = task.check(run)
    result = {
        "task": task.name,
        "when": datetime.now().isoformat(timespec="seconds"),
        "result": judge(problems, claimed),
        "seconds": seconds,
        "problems": problems,
    }
    with open(root / "results.jsonl", "a", encoding="utf-8") as out:
        out.write(json.dumps(result) + "\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.task_set")
    parser.add_argument("command", choices=["list", "show", "prepare", "check", "run"])
    parser.add_argument("number", type=int, nargs="?", help="1 to 20")
    parser.add_argument("--root", type=Path, default=Path.home() / "jarvis-task-set")
    args = parser.parse_args(argv)

    if args.command == "list":
        for number, task in enumerate(TASKS, 1):
            note = "  (test account)" if task.account else ""
            print(f"{number:2}  {task.name}{note}")
        return 0
    if args.number is None or not 1 <= args.number <= len(TASKS):
        parser.error(f"give a task number from 1 to {len(TASKS)}")
    task, root = TASKS[args.number - 1], args.root.expanduser().resolve()

    if args.command == "show":
        print(
            f"{task.name}{' (test account)' if task.account else ''}\n"
            f"{task.by_hand}\n{task.request}".replace("\n\n", "\n")
        )
    elif args.command == "prepare":
        print(_instructions(task, prepare(root, task)))
    elif args.command == "check":
        run = load(root, task)
        if run is None:
            print("Not prepared yet.")
            return 2
        problems = task.check(run)
        print("\n".join(problems) or "Done: the end state is right.")
        return 1 if problems else 0
    else:
        result = measure(root, task)
        print(f"{result['result']} after {result['seconds']} s")
        print("\n".join(result["problems"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
