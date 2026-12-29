"""Tidy a folder: a plan that is shown first, moves that are journaled, one undo.

`make_plan` changes nothing. `apply` moves only what the plan names, after
checking that the folder is still as it was. Nothing is deleted or replaced.

The journal of one run is a file in the profile: a header line, then one line
per move, written and flushed before the move. So a run that was cut off, or one
from before a restart, can still be undone (core/undo reads them back).
"""

from __future__ import annotations

import errno
import json
import os
import secrets
import stat
import threading
import time
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from core import outcome, stop
from core.i18n import t
from core.runtime_paths import PATHS
from core.undo import push_undo, restore
from core.user_data import atomic_write_text
from memory.config_manager import load_api_keys, update_config

TYPE_FOLDERS = {
    "Images": ".jpg .jpeg .png .gif .bmp .webp .svg .ico .heic",
    "Documents": ".pdf .doc .docx .txt .xls .xlsx .ppt .pptx .csv .odt .ods .odp",
    "Videos": ".mp4 .avi .mkv .mov .wmv .flv .webm .m4v",
    "Music": ".mp3 .wav .flac .aac .ogg .wma .m4a",
    "Archives": ".zip .rar .7z .tar .gz .bz2 .xz",
    "Code": ".py .js .ts .html .css .json .xml .cpp .java .cs .go .rs .sh",
}
OTHER = "Others"

# Shortcuts point elsewhere; the rest is still being written or belongs to the
# system.
_LEFT_ALONE = frozenset(
    ".lnk .url .desktop .webloc .crdownload .part .partial .tmp .download".split()
)
_LEFT_NAMES = frozenset({"desktop.ini", "thumbs.db"})
_HIDDEN_ATTRIBUTES = 0x2 | 0x4  # Windows: hidden, system
_UF_HIDDEN = 0x8000  # macOS

# Everything in a plan is listed in the question, so a plan is no longer than
# what the question can carry (core/ipc: Text).
MAX_FILES = 2000
MAX_LIST_CHARS = 90_000
_KEPT_PLANS = 5
_KEPT_JOURNALS = 10

_plans: dict[str, "Plan"] = {}
_lock = threading.Lock()  # one run or one undo at a time
_stop = threading.Event()
stop.register("tidy", _stop.set)


@dataclass(frozen=True)
class Move:
    source: str  # relative to the folder, "/" between parts
    target: str
    size: int
    mtime: int  # nanoseconds


@dataclass(frozen=True)
class Plan:
    id: str
    root: Path
    moves: tuple[Move, ...]
    rules: tuple[tuple[str, tuple[str, ...]], ...]
    subfolders: bool
    only_rules: bool
    seen: frozenset[tuple[str, int, int]]  # every file a plan could have taken
    left_out: int = 0  # over MAX_FILES: for another run
    rules_text: str = ""


# ── rules ────────────────────────────────────────────────────────────────────


def _folder_name(name: str) -> str:
    name = name.strip().rstrip(". ")
    if not name or name.startswith(".") or any(c in name for c in '\\/:*?"<>|'):
        raise ValueError(f"'{name}' is not a usable folder name")
    if not name.isprintable():
        raise ValueError("a folder name holds a control character")
    return name


def parse_rules(text: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """``Finance=*invoice*, .xlsx; Photos=.jpg``. A leading dot is an extension,
    ``*`` or ``?`` a name pattern, anything else a part of the name."""
    rules = []
    for part in str(text or "").replace("\n", ";").split(";"):
        if not part.strip():
            continue
        folder, sep, patterns = part.partition("=")
        found = tuple(p.strip().casefold() for p in patterns.split(",") if p.strip())
        if not sep or not found:
            raise ValueError(f"'{part.strip()}' is not 'Folder=pattern, pattern'")
        rules.append((_folder_name(folder), found))
    return tuple(rules)


def saved_rules() -> str:
    return str(load_api_keys().get("tidy_rules") or "")


def save_rules(text: str) -> None:
    update_config(tidy_rules=str(text or "").strip())


def _matches(name: str, pattern: str) -> bool:
    if "*" in pattern or "?" in pattern:
        return fnmatchcase(name, pattern)
    if pattern.startswith("."):
        return name.endswith(pattern)
    return pattern in name


def _destination(name: str, rules, only_rules: bool) -> str:
    lower = name.casefold()
    for folder, patterns in rules:
        if any(_matches(lower, p) for p in patterns):
            return folder
    if only_rules:
        return ""
    suffix = Path(lower).suffix
    for folder, extensions in TYPE_FOLDERS.items():
        if suffix in extensions.split():
            return folder
    return OTHER


# ── looking ──────────────────────────────────────────────────────────────────


def _safe(path: Path) -> bool:
    from actions import file_controller

    return file_controller._is_safe_path(path)


def _hidden(name: str, info: os.stat_result) -> bool:
    return (
        name.startswith(".")
        or bool(getattr(info, "st_file_attributes", 0) & _HIDDEN_ATTRIBUTES)
        or bool(getattr(info, "st_flags", 0) & _UF_HIDDEN)
    )


def _scan(root: Path, subfolders: bool, targets: set[str]) -> dict[str, os.stat_result]:
    """The files that may be moved, by their path below `root`."""
    found: dict[str, os.stat_result] = {}
    waiting = [""]
    while waiting:
        below = waiting.pop()
        with os.scandir(root / below) as entries:
            for entry in entries:
                relative = f"{below}/{entry.name}" if below else entry.name
                try:
                    info = os.lstat(entry.path)
                except OSError:
                    continue
                if _hidden(entry.name, info):
                    continue
                if stat.S_ISDIR(info.st_mode):
                    # Not into a junction, and not into where this run puts files.
                    if (
                        subfolders
                        and not os.path.isjunction(entry.path)
                        and relative.casefold() not in targets
                    ):
                        waiting.append(relative)
                    continue
                lower = entry.name.casefold()
                if (
                    stat.S_ISREG(info.st_mode)
                    and Path(lower).suffix not in _LEFT_ALONE
                    and lower not in _LEFT_NAMES
                    and not lower.startswith("~$")
                ):
                    found[relative] = info
    return found


def _targets(rules) -> set[str]:
    return {f.casefold() for f in [*TYPE_FOLDERS, OTHER, *(r[0] for r in rules)]}


def _seen(files: dict[str, os.stat_result]) -> frozenset[tuple[str, int, int]]:
    return frozenset((n, i.st_size, i.st_mtime_ns) for n, i in files.items())


def _free(folder: Path, name: str, taken: set[str]) -> str:
    """`name`, or `name (2)` and so on, that nothing in `folder` has."""
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, number = name, 1
    while candidate.casefold() in taken or os.path.lexists(folder / candidate):
        number += 1
        candidate = f"{stem} ({number}){suffix}"
    return candidate


def shown(name: str) -> str:
    """A file name as a question may show it: it cannot add lines of its own."""
    return "".join(c if c.isprintable() else "?" for c in name)


def line(move: Move) -> str:
    return f"{shown(move.source)} → {shown(move.target)}"


def make_plan(
    root: Path, *, rules: str = "", subfolders: bool = False, only_rules: bool = False
) -> Plan:
    """What would move where. Raises ValueError with a reason; changes nothing."""
    parsed = parse_rules(rules)
    if not _safe(root):
        raise ValueError(f"Access denied: {root}")
    if not root.is_dir():
        raise ValueError(f"Not a folder: {root}")
    root = root.resolve()
    files = _scan(root, subfolders, _targets(parsed))
    moves: list[Move] = []
    taken: dict[str, set[str]] = {}
    length = left_out = 0
    for relative in sorted(files, key=str.casefold):
        name = relative.rsplit("/", 1)[-1]
        folder = _destination(name, parsed, only_rules)
        if not folder or relative.rpartition("/")[0].casefold() == folder.casefold():
            continue
        place = root / folder
        if os.path.lexists(place) and (not place.is_dir() or not _safe(place)):
            continue
        used = taken.setdefault(folder.casefold(), set())
        free = _free(place, name, used)
        info = files[relative]
        move = Move(relative, f"{folder}/{free}", info.st_size, info.st_mtime_ns)
        length += len(line(move)) + 1
        if len(moves) >= MAX_FILES or length > MAX_LIST_CHARS:
            left_out += 1
            continue
        used.add(free.casefold())
        moves.append(move)
    plan = Plan(
        secrets.token_hex(4),
        root,
        tuple(moves),
        parsed,
        subfolders,
        only_rules,
        _seen(files),
        left_out,
        rules.strip(),
    )
    _plans[plan.id] = plan
    while len(_plans) > _KEPT_PLANS:
        _plans.pop(next(iter(_plans)))
    return plan


def plan_problem(plan_id: str) -> str:
    """Why this plan cannot be applied now; "" when it can."""
    plan = _plans.get(str(plan_id or ""))
    if plan is None:
        return "there is no such plan; make a new preview."
    try:
        now = _scan(plan.root, plan.subfolders, _targets(plan.rules))
    except OSError:
        return "the folder cannot be read any more; nothing was moved."
    if _seen(now) != plan.seen:
        return (
            "the files in the folder changed since the preview, so nothing was "
            "moved. Make a new preview."
        )
    return ""


def plan_rules(plan_id: str) -> str:
    plan = _plans.get(str(plan_id or ""))
    return plan.rules_text if plan else ""


def question(plan_id: str, remember: bool = False) -> tuple[str, str]:
    """Title and the complete list, for the question before a plan is applied."""
    plan = _plans[plan_id]
    head = [t("Nothing is deleted or replaced. One undo puts everything back.")]
    if plan.left_out:
        head.append(
            t("Not in this list, left for another run: {count}", count=plan.left_out)
        )
    if remember and plan.rules_text:
        head.append(
            t("These rules are saved for next time: {rules}", rules=shown(plan.rules_text))
        )
    title = t(
        "Move {count} files in {folder}?",
        count=len(plan.moves),
        folder=shown(plan.root.name or str(plan.root)),
    )
    return title, "\n".join([*head, shown(str(plan.root)), *map(line, plan.moves)])


# ── the journal ──────────────────────────────────────────────────────────────


def journal_dir() -> Path:
    return PATHS.databases_dir / "tidy"


@dataclass
class Journal:
    path: Path
    root: Path
    moves: list[tuple[str, str]]
    made: list[str]  # folders that did not exist before

    @property
    def label(self) -> str:
        return f"tidied {self.root.name or self.root} ({len(self.moves)} files)"

    def _header(self) -> str:
        return json.dumps({"root": str(self.root)}) + "\n"

    def add(self, kind: str, value) -> None:
        with open(self.path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps({kind: value}) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def rewrite(self) -> None:
        lines = [json.dumps({"made": m}) for m in self.made]
        lines += [json.dumps({"move": list(m)}) for m in self.moves]
        atomic_write_text(self.path, self._header() + "".join(f"{x}\n" for x in lines))


def _below(value: object) -> str:
    """A path from a journal, refused when it could leave the folder."""
    text = str(value)
    if not text or Path(text).is_absolute() or ".." in text.split("/"):
        raise ValueError(text)
    return text


def read_journal(path: Path) -> Journal | None:
    """None when it is damaged beyond use; a damaged line is passed over."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        root = Path(json.loads(lines[0])["root"])
    except (OSError, ValueError, LookupError, TypeError):
        return None
    journal = Journal(path, root, [], [])
    for text in lines[1:]:
        try:
            entry = json.loads(text)
            if "made" in entry:
                journal.made.append(_below(entry["made"]))
            else:
                source, target = entry["move"]
                journal.moves.append((_below(source), _below(target)))
        except (ValueError, LookupError, TypeError):
            continue
    return journal


def _journals() -> list[Path]:
    try:
        return sorted(journal_dir().glob("*.jsonl"))  # oldest first, by name
    except OSError:
        return []


def saved_undos() -> list[tuple[str, object, str]]:
    """For core/undo after a restart: label, how to undo, key. Oldest first."""
    found = []
    for path in _journals()[-_KEPT_JOURNALS:]:
        journal = read_journal(path)
        if journal and journal.moves:
            found.append((journal.label, _undoer(path), path.name))
    return found


def _register(journal: Journal) -> None:
    push_undo(journal.label, _undoer(journal.path), key=journal.path.name)


def _undoer(path: Path):
    return lambda: undo_run(path)


def _rename(source: Path, target: Path) -> None:
    """Move without ever replacing what is there."""
    if os.path.lexists(target):
        raise FileExistsError(errno.EEXIST, "the name is taken", str(target))
    os.rename(source, target)


def undo_run(path: Path) -> str:
    """Put one run back. Raises, naming them, when files could not be put back."""
    with _lock:
        journal = read_journal(path)
        if journal is None:
            raise RuntimeError("the record of that run is damaged or gone")
        back, kept, problems = 0, [], []
        for source, target in reversed(journal.moves):
            was, now = journal.root / source, journal.root / target
            if not os.path.lexists(now):
                if not os.path.lexists(was):
                    problems.append(f"{source} (no longer there)")
                continue  # otherwise it never moved
            if not (_safe(was) and _safe(now)):
                problems.append(f"{source} (protected place)")
                continue
            try:
                was.parent.mkdir(parents=True, exist_ok=True)
                _rename(now, was)
                back += 1
            except FileExistsError:
                kept.append((source, target))
                problems.append(f"{source} (another file has that name now)")
            except OSError:
                kept.append((source, target))
                problems.append(f"{source} (in use or not accessible)")
        for folder in journal.made:
            try:
                (journal.root / folder).rmdir()  # only when empty
            except OSError:
                pass
        if kept:
            journal.moves = kept[::-1]
            journal.rewrite()
            if back:
                _register(journal)  # "undo" again tries the rest
        else:
            path.unlink(missing_ok=True)
    summary = f"{back} file(s) put back."
    if problems:
        raise RuntimeError(
            f"{summary} Could not put back {len(problems)}: {'; '.join(problems[:20])}"
            + (f" and {len(problems) - 20} more" if len(problems) > 20 else "")
        )
    return summary


# ── moving ───────────────────────────────────────────────────────────────────


def apply(plan_id: str) -> str:
    """Move what the plan names. The answer is in core/outcome's form."""
    action = "tidy_folder"
    restore()  # earlier runs go below this one in the undo list
    with _lock:
        problem = plan_problem(plan_id)
        if problem:
            return outcome.failed(action, problem)
        plan = _plans.pop(plan_id)
        if not plan.moves:
            return outcome.done(action, moved=0, note="nothing to move")
        _stop.clear()
        journal_dir().mkdir(parents=True, exist_ok=True)
        for old in _journals()[: -(_KEPT_JOURNALS - 1)]:
            old.unlink(missing_ok=True)
        journal = Journal(
            journal_dir() / f"{time.time_ns():020d}-{plan.id}.jsonl", plan.root, [], []
        )
        journal.rewrite()
        moved: list[Move] = []
        skipped: list[str] = []
        try:
            for move in plan.moves:
                if _stop.is_set():
                    skipped.append(f"{move.source} and the rest (stopped)")
                    break
                problem = _move(plan, move, journal)
                if problem:
                    skipped.append(f"{move.source} ({problem})")
                else:
                    moved.append(move)
        finally:
            # Also after a failure halfway: what did move can be put back.
            if journal.moves:
                _register(journal)
            else:
                journal.path.unlink(missing_ok=True)
        verified = sum(
            1
            for source, target in journal.moves
            if os.path.lexists(plan.root / target)
            and not os.path.lexists(plan.root / source)
        )
    facts = {
        "moved": verified,
        "planned": len(plan.moves),
        "skipped": "; ".join(map(shown, skipped[:20])) or None,
        "skipped_count": len(skipped) or None,
        "left_for_another_run": plan.left_out or None,
    }
    if verified != len(moved):
        return outcome.unverified(action, "the folder is not as expected", **facts)
    if not moved:
        return outcome.failed(action, "no file could be moved", **facts)
    return outcome.done(action, undo="one undo puts all of them back", **facts)


def _move(plan: Plan, move: Move, journal: Journal) -> str:
    """One file, checked again just before; the reason when it stays."""
    source = plan.root / move.source
    try:
        info = os.lstat(source)
    except OSError:
        return "no longer there"
    if not stat.S_ISREG(info.st_mode) or (info.st_size, info.st_mtime_ns) != (
        move.size,
        move.mtime,
    ):
        return "changed"
    folder = move.target.partition("/")[0]
    name = source.name  # numbered again if one appeared since the preview
    place = plan.root / folder
    if not (_safe(source) and _safe(place)):
        return "protected place"
    try:
        if not place.is_dir():
            journal.made.append(folder)
            journal.add("made", folder)
            place.mkdir()
        entry = (move.source, f"{folder}/{_free(place, name, set())}")
        journal.add("move", list(entry))
        journal.moves.append(entry)
        try:
            _rename(source, plan.root / entry[1])
        except OSError:
            journal.moves.pop()
            journal.rewrite()
            raise
    except OSError:
        return "in use or not accessible"
    return ""
