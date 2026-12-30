"""The names of the tools that run now, kept on disk. A core that is ended in
the middle of one can say afterwards that its outcome is unknown. Only names:
never arguments, and nothing here runs anything again."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from core.runtime_paths import PATHS

_lock = threading.Lock()
_running: list[str] = []


def _file() -> Path:
    return PATHS.config_dir / "running_tools.json"


def _write() -> None:
    path = _file()
    try:
        if not _running:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".tmp")
        part.write_text(json.dumps(_running), encoding="utf-8")
        part.replace(path)
    except OSError as exc:  # never in the way of the tool
        print(f"[Tools] running tools not noted: {type(exc).__name__}")


def started(name: str) -> None:
    with _lock:
        _running.append(str(name)[:64])
        _write()


def finished(name: str) -> None:
    with _lock:
        if str(name)[:64] in _running:
            _running.remove(str(name)[:64])
        _write()


def left_over() -> list[str]:
    """What an earlier core was running when it ended; it is forgotten."""
    with _lock:
        try:
            names = json.loads(_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            names = []
        _file().unlink(missing_ok=True)
    if not isinstance(names, list):
        return []
    return list(dict.fromkeys(str(name)[:64] for name in names))
