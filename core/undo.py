"""
core/undo.py — one shared undo stack for every action that changes state.

WHY THIS EXISTS
    A voice assistant misunderstands. When it does, "sorry" is not a remedy —
    the file is already in another folder and the brightness is already at 10%.
    Before this module the only recovery was to fix it by hand.

    The alternative — asking "are you sure?" before everything — is worse. Every
    confirmation is a round trip to the model and back, and an assistant that
    checks with you before turning the volume down is one you stop talking to.

    So: act immediately, remember how to reverse it, and let the user say
    "undo". Confirmation is then reserved for the handful of actions that
    genuinely cannot be reversed (see core/confirm.py).

HOW AN ACTION OPTS IN
    Actions do not have to know anything about this file's internals. They
    capture the "before" state and hand back a zero-argument callable:

        from core.undo import push_undo
        old = volume_get()
        volume_set(new)
        push_undo(f"volume → {new}%", lambda: volume_set(old))

    Only the action itself can know that the reverse of "move A to B" is "move
    B to A", which is why this cannot be fully centralised. What IS central is
    the stack, the ordering, the thread safety and the tool the model calls.

AFTER A RESTART
    Most entries end with the process. Tidying a folder keeps a journal in the
    profile (actions/_tidy), which is read back here before anything else is.

COST
    Pushing is a list append behind a lock: microseconds. Nothing in here runs
    until the user actually asks to undo something. This module cannot make the
    assistant slower.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from core.i18n import t

# How many reversible operations we keep. Ten is roughly "this conversation":
# far enough back to catch a mistake you noticed a few commands later, short
# enough that a closure holding a file's old contents cannot pile up in RAM.
MAX_DEPTH = 10


@dataclass
class _Entry:
    label: str  # human sentence, spoken back to the user
    undo: Callable[[], str]  # returns a short result string
    at: float = field(default_factory=time.monotonic)
    destructive: bool = False  # undoing it removes or replaces a file
    key: str = ""  # one kept on disk: it is listed once, however it got here


_stack: list[_Entry] = []
_lock = threading.Lock()
_restore_lock = threading.Lock()
_restored = False


def restore() -> None:
    """Read back, once, what can still be undone from before a restart. It goes
    below everything else. A damaged record costs that record, never a start."""
    global _restored
    with _restore_lock:
        if _restored:
            return
        _restored = True
        try:
            from actions._tidy import saved_undos

            older = [
                _Entry(label=label[:120], undo=undo_fn, key=key)
                for label, undo_fn, key in saved_undos()
            ]
        except Exception as e:  # noqa: BLE001
            print(f"[Undo] could not read the saved changes: {e}")
            return
        with _lock:
            _stack[:0] = older
            del _stack[:-MAX_DEPTH]


def push_undo(
    label: str,
    undo_fn: Callable[[], str],
    *,
    destructive: bool = False,
    key: str = "",
) -> None:
    """Record that `label` just happened and `undo_fn()` reverses it.

    Called from action handlers, which run in executor threads — hence the
    lock. Never raises: a broken undo registration must not take down the
    action that actually succeeded."""
    if not callable(undo_fn):
        return
    try:
        restore()
        with _lock:
            if key:
                _stack[:] = [e for e in _stack if e.key != key]
            _stack.append(
                _Entry(
                    label=str(label)[:120],
                    undo=undo_fn,
                    destructive=destructive,
                    key=key,
                )
            )
            # Drop the oldest rather than refusing the newest: the recent past
            # is what people ask to undo.
            while len(_stack) > MAX_DEPTH:
                _stack.pop(0)
    except Exception as e:  # pragma: no cover
        print(f"[Undo] push failed: {e}")


def can_undo() -> bool:
    restore()
    with _lock:
        return bool(_stack)


def peek() -> str:
    """Label of the operation that `undo_last()` would reverse, or ''."""
    restore()
    with _lock:
        return _stack[-1].label if _stack else ""


def latest() -> tuple[str, str] | None:
    """The same label with a name for this very change, so that a window can tell
    whether it is still the last one."""
    restore()
    with _lock:
        if not _stack:
            return None
        last = _stack[-1]
        return f"{last.at}-{id(last)}", last.label


def history() -> list[str]:
    """Most recent first — used by the UI panel and the `undo` tool's list mode."""
    restore()
    with _lock:
        return [e.label for e in reversed(_stack)]


def request_undo() -> str:
    """Undo the last change, asking in the JARVIS window first when that would
    remove or replace a file. Every caller that is not that window uses this."""
    restore()
    with _lock:
        entry = _stack[-1] if _stack else None
    if entry is None or not entry.destructive:
        return undo_last()
    from core import confirm

    def run() -> str:
        with _lock:
            current = bool(_stack) and _stack[-1] is entry
        if not current:
            return "Something else changed since, so nothing was undone."
        return undo_last()

    return confirm.request(
        key="undo",
        title=t("Undo: {what}?", what=entry.label),
        detail=t(
            "This removes the file that was made, or replaces its contents with "
            "the earlier ones. Changes made to it since then are lost."
        ),
        run=run,
        risk=confirm.Risk.DESTRUCTIVE,
        action="undo",
        args={"label": entry.label, "at": entry.at},
    )


def undo_last() -> str:
    """Reverse the most recent reversible operation.

    The entry is popped *before* running so a failing undo cannot be retried
    forever against a world that has already moved on (the file the user is
    trying to restore may have been deleted by something else since)."""
    restore()
    with _lock:
        entry = _stack.pop() if _stack else None

    if entry is None:
        return (
            "There is nothing to undo. I only track things I changed myself — "
            "files I moved or wrote, and settings I adjusted."
        )

    try:
        detail = entry.undo() or ""
    except Exception as e:
        return f"Could not undo '{entry.label}': {e}"

    return f"Undone: {entry.label}." + (f" {detail}" if detail else "")


def clear() -> None:
    """Forget the stack. Called when the app shuts down so closures holding old
    file contents do not outlive the session. What is kept on disk is read
    again when it is next asked for."""
    global _restored
    with _restore_lock, _lock:
        _stack.clear()
        _restored = False
