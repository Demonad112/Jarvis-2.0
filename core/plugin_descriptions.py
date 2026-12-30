"""What the bundled plugins say about themselves, kept from one start to the next.

A plugin's PLUGIN and PLUGIN_SETTINGS are only known once its file has run, and
running all of them is a good part of the start. They are kept here, so that the
loader can offer the same tools and settings and run a file when it is first used.

An entry counts for exactly the file it was made from. All of them are thrown away
when something else changes that a declaration may be built from: a shared file of
the plugins, the program itself, an installed package or Python.

Never kept: plugins that failed (they are tried, and reported, at every start),
those that run in a process of their own, and those of the user, whose files are
only read and never run by the loader. The start-up work of a plugin cannot wait,
so of such a plugin only that fact is kept.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from core.user_data import atomic_write_text
from core.user_dirs import folder as user_folder

_FORMAT = 1
# All that core/plugin_loader reads of PLUGIN.
_KEYS = (
    "name",
    "description",
    "parameters",
    "behavior",
    "scheduling",
    "tier",
    "brief",
    "label",
    "summary",
)
_OWN_CODE = ("core", "memory")  # a declaration may be built from these
_BUTTON = ("action", "run")  # the one place in the settings that holds a function


def wants_process(plugin: dict) -> bool:
    return str(plugin.get("isolation") or "").strip().lower() in ("process", "isolated")


def starts_by_itself(module: Any) -> bool:
    """Does it work from the start on, without being asked?"""
    return (
        callable(getattr(module, "on_app_start", None))
        or module.PLUGIN.get("load_at_start") is True
    )


def _stamp(path: str | Path) -> list:
    try:
        info = os.stat(path)
    except OSError:
        return [str(path), None]
    return [str(path), info.st_size, info.st_mtime_ns]


def surroundings(plugins_dir: Path) -> str:
    """A fingerprint of all but the plugin files themselves."""
    root = plugins_dir.resolve()
    files = sorted(str(path) for path in root.glob("_*.py"))
    for name in _OWN_CODE:
        for folder, _folders, names in os.walk(root.parent / name):
            files += [os.path.join(folder, n) for n in names if n.endswith(".py")]
    # A package that comes or goes changes the time of its folder.
    packages = [p for p in sys.path if Path(p).name in ("site-packages", "dist-packages")]
    seen = [
        _FORMAT,
        str(root),
        sys.version,
        os.environ.get("QT_API", ""),
        str(user_folder("desktop")),
        *map(_stamp, [sys.executable, root.parent / "pyproject.toml", *packages]),
        *map(_stamp, sorted(files)),
    ]
    return hashlib.sha256(json.dumps(seen).encode("utf-8")).hexdigest()


def _plain(value: Any) -> Any:
    """`value` when a file can hold it without changing anything, else ValueError."""
    try:
        same = json.loads(json.dumps(value))
    except (TypeError, RecursionError) as exc:
        raise ValueError(str(exc)) from exc
    if repr(same) != repr(value):  # a tuple would come back as a list
        raise ValueError("does not survive being written down")
    return same


class Descriptions:
    def __init__(
        self, path: Path, plugins_dir: Path, logger: Callable[[str], None] = print
    ) -> None:
        self._path, self._logger = Path(path), logger
        self._around = surroundings(plugins_dir)
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}
        self._changed = False
        try:
            kept = json.loads(self._path.read_text(encoding="utf-8"))
            if kept["around"] == self._around:
                self._entries = {
                    str(name): entry
                    for name, entry in kept["plugins"].items()
                    if isinstance(entry, dict)
                }
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger(f"Plugin descriptions are read anew: {type(exc).__name__}")

    def of(self, file: Path) -> dict | None:
        """The entry made from this very file, or None."""
        entry = self._entries.get(file.name)
        if entry is None or entry.get("made_from") != _digest(file):
            return None
        return entry

    def keep(self, file: Path, module: Any) -> None:
        """Remember what a plugin that has just been run declares."""
        self.forget(file.name)
        if wants_process(module.PLUGIN):
            return
        entry: dict[str, Any] = {"made_from": _digest(file)}
        if starts_by_itself(module):
            entry["at_start"] = True
        else:
            try:
                entry.update(_declared(module))
            except ValueError as exc:
                self._logger(f"Plugin {file.name} is loaded at every start: {exc}")
                return
        with self._lock:
            self._entries[file.name] = entry
            self._changed = True

    def still_true(self, file_name: str, module: Any) -> bool:
        entry = self._entries.get(file_name, {})
        try:
            return _declared(module) == {
                key: value for key, value in entry.items() if key != "made_from"
            }
        except ValueError:
            return False

    def forget(self, file_name: str) -> None:
        with self._lock:
            if self._entries.pop(file_name, None) is not None:
                self._changed = True

    def only(self, file_names: set[str]) -> None:
        """Drop the entries of files that are gone."""
        for name in set(self._entries) - file_names:
            self.forget(name)

    def save(self) -> None:
        with self._lock:
            if not self._changed:
                return
            kept = {"around": self._around, "plugins": self._entries}
            try:
                atomic_write_text(self._path, json.dumps(kept, ensure_ascii=False))
                self._changed = False
            except OSError as exc:  # the next start is as slow as this one
                self._logger(f"Plugin descriptions not kept: {type(exc).__name__}")


def _digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def _declared(module: Any) -> dict:
    plugin = {key: module.PLUGIN[key] for key in _KEYS if key in module.PLUGIN}
    entry = {"PLUGIN": _plain(plugin)}
    settings = getattr(module, "PLUGIN_SETTINGS", None)
    if isinstance(settings, dict):
        settings = dict(settings)
        outer, inner = _BUTTON
        button = settings.get(outer)
        if isinstance(button, dict) and callable(button.get(inner)):
            settings[outer] = {k: v for k, v in button.items() if k != inner}
            entry["button"] = True
        entry["PLUGIN_SETTINGS"] = _plain(settings)
    return entry


def as_module(entry: dict, press: Callable[..., Any]) -> SimpleNamespace:
    """The entry in the shape of the module it was made from. `press` stands for
    the function behind the button of its settings."""
    plugin, settings = entry["PLUGIN"], entry.get("PLUGIN_SETTINGS")
    if entry.get("button"):
        outer, inner = _BUTTON
        settings = {**settings, outer: {**settings[outer], inner: press}}
    return SimpleNamespace(PLUGIN=plugin, PLUGIN_SETTINGS=settings, run=press)
