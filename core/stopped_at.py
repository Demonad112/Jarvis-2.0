"""Where the person stopped: the last thing they asked about, the last file and
project JARVIS worked on. Written at each change, so a crash loses nothing, and
kept until something newer replaces it. Built by code; no model is asked.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from core.runtime_paths import PATHS
from core.user_data import atomic_write_text

_LONGEST = 160
_lock = threading.Lock()
# "back", "yes" or "where was I" say nothing about what was being done.
_NOT_A_TOPIC = ("where was i", "где я остановил", "qayerda to")


def _path() -> Path:
    return PATHS.config_dir / "stopped_at.json"


def _read() -> dict[str, Any]:
    try:
        value = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def note(
    topic: str = "", file: str = "", project: str = "", now: datetime | None = None
) -> None:
    topic = " ".join(str(topic).split())
    if len(topic.split()) < 3 or any(w in topic.casefold() for w in _NOT_A_TOPIC):
        topic = ""
    file = str(file).strip()
    if not topic and not file:
        return
    new = {"time": (now or datetime.now()).isoformat(timespec="minutes")}
    if topic:
        new["topic"] = topic[:_LONGEST]
    if file:
        new["file"] = file[-_LONGEST:]
    with _lock:
        data = _read()
        projects = data.get("projects")
        projects = dict(projects) if isinstance(projects, dict) else {}
        if project:
            projects[project] = {**(projects.get(project) or {}), **new}
        # A file of another project does not belong to this note.
        kept = {
            k: v
            for k, v in data.items()
            if k in ("topic", "file") and data.get("project", "") == project
        }
        data = {**kept, **new, "project": project, "projects": projects}
        try:
            atomic_write_text(_path(), json.dumps(data, ensure_ascii=False))
        except OSError as exc:
            print(f"[StoppedAt] not saved: {type(exc).__name__}")


def exists() -> bool:
    return _path().exists()


def stopped_at(project: str = "") -> dict[str, str] | None:
    """time, and topic, file and project where known. With `project`, its own."""
    data = _read()
    if project:
        data = (data.get("projects") or {}).get(project) or {}
        data = {**data, "project": project} if data else {}
    found = {k: str(data[k]) for k in ("time", "topic", "file", "project") if data.get(k)}
    return found if "time" in found else None


def describe(found: dict[str, str]) -> str:
    """For the model, on one line."""
    parts = [f"at {found['time'].replace('T', ' ')}"]
    for key, label in (("project", "project"), ("topic", "they asked"), ("file", "file")):
        if found.get(key):
            parts.append(f"{label}: {json.dumps(found[key], ensure_ascii=False)}")
    return ", ".join(parts)


def forget() -> None:
    with _lock:
        _path().unlink(missing_ok=True)
