"""The Development preset in the settings file: what it changes, and the way back.

Everything is in the one file that also holds the settings, and is written with
them in one step. So a crash leaves either both or neither, and the way back is
still known after a restart. Nothing of the profile is copied.

Only what the preset really changed is noted, with the value from before. A
setting that the person changes meanwhile is theirs: it leaves the notes at once
(`keep_changes`) and is not touched when the preset ends.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

KEY = "development"
_MISSING = object()

# What is set, and for which values of now it has to be. The place of a setting
# is its key, or a key and one inside it. Gemini, the approvals, the chats and
# the reminders are not here and must not be.
_WANTED: tuple[tuple[str, Any, Callable[[Any], bool]], ...] = (
    # Solid windows, and nothing moves.
    ("background_mode", True, lambda now: now is not True),
    # An answer stays where it can be read.
    ("look.folds", False, lambda now: now is True),
    ("look.sounds", False, lambda now: now is not False),
    ("remarks_of_its_own", False, lambda now: now not in (_MISSING, False)),
    # "spoken", the default, is silent for what was typed; "never" always is.
    ("read_answers_aloud", "spoken", lambda now: now == "always"),
)


def _get(data: dict, place: str) -> Any:
    first, _, second = place.partition(".")
    value = data.get(first, _MISSING)
    if not second:
        return value
    return value.get(second, _MISSING) if isinstance(value, dict) else _MISSING


def _put(data: dict, place: str, value: Any) -> None:
    """With _MISSING the setting is taken out again."""
    first, _, second = place.partition(".")
    inside, name = data, first
    if second:
        inside, name = data.get(first), second
        if inside is None:
            inside = data[first] = {}
    if value is _MISSING:
        inside.pop(name, None)
        if second and not inside:
            del data[first]
    else:
        inside[name] = value


def record(data: dict) -> dict | None:
    """What was noted, or None while the preset is off."""
    found = data.get(KEY)
    return found if isinstance(found, dict) else None


def begin(data: dict) -> dict:
    """Sets what is missing. While the preset is on it changes nothing."""
    found = record(data)
    if found is not None:
        return found
    changed = {}
    for place, value, needed in _WANTED:
        now = _get(data, place)
        first, _, second = place.partition(".")
        damaged = second and not isinstance(data.get(first, {}), dict)
        if damaged or not needed(now):
            continue
        changed[place] = {"set": value}
        if now is not _MISSING:
            changed[place]["before"] = now
        _put(data, place, value)
    data[KEY] = {"changed": changed}
    return data[KEY]


def keep_changes(data: dict) -> None:
    """After every write: what no longer is as the preset set it was changed by
    the person, also when they later choose the same value again."""
    found = record(data)
    changed = found.get("changed") if found else None
    if not isinstance(changed, dict):
        return
    for place, noted in list(changed.items()):
        if not isinstance(noted, dict) or _get(data, place) != noted.get("set"):
            del changed[place]


def end(data: dict) -> None:
    """Everything that is still as the preset set it is as it was before."""
    keep_changes(data)
    found = record(data)
    data.pop(KEY, None)
    changed = found.get("changed") if found else None
    for place, noted in (changed if isinstance(changed, dict) else {}).items():
        _put(data, place, noted.get("before", _MISSING))
