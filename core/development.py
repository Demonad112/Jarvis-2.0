"""Development: the preset that `jarvis dev` switches on, and its project.

The folder of the terminal only says what is being worked on. It picks one of the
projects that the person has named, and the model is told both as data. It does
not make a folder readable and answers no question: which folder the tools use is
decided in core/projects.folder as ever, and what they may do in the gateway.

It stays on until the person leaves it, also over a restart.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from memory import config_manager as c
from memory import preset


class Now(NamedTuple):
    project: str  # its name, or "" for none
    folder: str  # of the terminal, or "" when it is not known
    asks: bool  # the folder belongs to no project, and none was chosen yet


def now() -> Now | None:
    """None while the preset is off."""
    found = c.get_development()
    if found is None:
        return None
    return Now(
        str(found.get("project") or ""),
        str(found.get("folder") or ""),
        found.get("asks") is True,
    )


def _usable(folder: str) -> str:
    """A folder that is there, by its whole name; else ""."""
    try:
        path = Path(folder)
        return str(path) if path.is_absolute() and path.is_dir() else ""
    except (OSError, ValueError):
        return ""


def enter(folder: str) -> None:
    """Switches the preset on, or tells it of another folder."""
    from core import projects

    folder = _usable(folder)
    found = projects.for_folder(folder)
    names = {one.name for one in projects.listed()}

    def update(data: dict) -> None:
        kept = preset.begin(data)
        chosen = kept.get("project")
        answered = kept.get("asks") is False and kept.get("folder") == folder
        if found is None and answered and (not chosen or chosen in names):
            return  # the person has said it for this folder
        kept["folder"] = folder
        kept["project"] = found.name if found else ""
        kept["asks"] = found is None

    c.change_development(update)


def choose(name: str) -> None:
    """One of the person's projects, or "" to work without one. KeyError when
    there is no such project."""
    from core import projects

    if name and all(one.name != name for one in projects.listed()):
        raise KeyError(name)

    def update(data: dict) -> None:
        if (kept := preset.record(data)) is not None:
            kept["project"], kept["asks"] = name, False

    c.change_development(update)


def leave() -> None:
    """Every setting as it was before, except those the person changed."""
    if c.get_development() is not None:
        c.change_development(preset.end)
