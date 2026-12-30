"""Quiet cards: what JARVIS has to say without saying it.

    cards.add(Card(kind, title, lines, buttons, reason, expires, urgent, key))

A card waits for a natural break (20 s without input, or another program in
front), at most three appear in an hour, and nothing is shown while locked. A
new card with the same `key` replaces the older one. A kind that was closed
three times rests for a week. An urgent card does not wait, does not rest and is
also spoken. A card `at_once` was arranged by the person, like the plan of the
day: it needs only a moment without input, comes before what is on the screen
and does not rest, but it is silent.

A button carries either a tool call, which goes through core/tool_gateway like
any request, or the name of a command registered in this program with
`on_command`. A window sends back only the card's id and the button's number.
"""

from __future__ import annotations

import itertools
import json
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

BREAK_SECONDS = 20.0
MOMENT_SECONDS = 2.0  # for a card `at_once`
PER_HOUR = 3
BUTTONS = 3
_HOUR = 3600.0
_PATIENCE = 3
_REST = 7 * 24 * _HOUR
# What was pressed or closed does not come back unchanged for this long.
_SEEN = 24 * _HOUR


@dataclass(frozen=True)
class Button:
    label: str
    tool: str = ""
    args: Mapping = field(default_factory=dict)
    command: str = ""


@dataclass(frozen=True)
class Card:
    kind: str
    title: str
    lines: tuple[str, ...] = ()
    buttons: tuple[Button, ...] = ()
    reason: str = ""
    expires: float | None = None  # a time of the clock
    urgent: bool = False
    key: str = ""
    at_once: bool = False


@dataclass
class _Entry:
    id: str
    card: Card
    counted: bool = False
    spoken: bool = False


class Board:
    def __init__(
        self, clock: Callable[[], float] = time.time, state: Path | None = None
    ) -> None:
        self._clock = clock
        self._state = state
        self._lock = threading.RLock()
        self._numbers = itertools.count(1)
        self._queue: list[_Entry] = []
        self._current: _Entry | None = None
        self._shows: list[float] = []
        self._seen: dict[tuple, float] = {}
        self._hidden = False  # locked, or cards are off
        self._program = ""
        self._last = (None, 0)
        self._listeners: list[Callable[[], None]] = []
        self._commands: dict[str, Callable[[Mapping], object]] = {}
        self.run_tool: Callable[[str, dict], object] | None = None
        self._closed: dict[str, int] = {}
        self._rests: dict[str, float] = {}
        self._read_state()

    # ── putting in ───────────────────────────────────────────────────────────

    def add(self, card: Card) -> str:
        """The id it waits under, or "" when it is not wanted."""
        with self._lock:
            now = self._clock()
            rests = self._rests.get(card.kind, 0) > now
            if rests and not (card.urgent or card.at_once):
                return ""
            if card.expires is not None and card.expires <= now:
                return ""
            if now - self._seen.get(_print(card), -_SEEN) < _SEEN:
                return ""
            entry = _Entry(f"c{next(self._numbers)}", card)
            for place, old in enumerate(self._queue):
                if card.key and old.card.key == card.key:
                    if old.card == card:
                        return old.id
                    entry.counted = old.counted
                    self._queue[place] = entry
                    if old is self._current:
                        self._current = entry
                    break
            else:
                self._queue.append(entry)
        self._tell()
        return entry.id

    def drop(self, key: str) -> None:
        """What the card was about is over."""
        with self._lock:
            for entry in [e for e in self._queue if e.card.key == key]:
                self._take(entry)
        self._tell()

    def keys(self, prefix: str) -> list[str]:
        with self._lock:
            return [e.card.key for e in self._queue if e.card.key.startswith(prefix)]

    def busy(self) -> bool:
        return bool(self._queue)

    def watched(self) -> bool:
        """Whether there is a window that draws cards."""
        return bool(self._listeners)

    # ── showing ──────────────────────────────────────────────────────────────

    def tick(
        self,
        *,
        idle: float | None = None,
        program: str = "",
        locked: bool = False,
        enabled: bool = True,
    ) -> None:
        with self._lock:
            now = self._clock()
            for entry in list(self._queue):
                if entry.card.expires is not None and entry.card.expires <= now:
                    self._take(entry)
            changed = bool(program and self._program and program != self._program)
            self._program = program or self._program
            self._hidden = locked or not enabled
            if self._hidden:
                self._current = None
            else:
                pause = changed or (idle is not None and idle >= BREAK_SECONDS)
                moment = idle is None or idle >= MOMENT_SECONDS
                self._choose(now, pause, moment)
        self._tell()

    def _choose(self, now: float, pause: bool, moment: bool) -> None:
        current = self._current
        urgent = next((e for e in self._queue if e.card.urgent), None)
        soon = None
        if moment:  # one that was on the screen already waits like the others
            soon = next(
                (e for e in self._queue if e.card.at_once and not e.counted), None
            )
        first = urgent or soon
        if current and (current.card.urgent or first is None):
            return
        self._shows = [at for at in self._shows if now - at < _HOUR]
        if first:
            entry = first
        elif pause:
            room = len(self._shows) < PER_HOUR
            entry = next((e for e in self._queue if e.counted or room), None)
        else:
            entry = None
        if entry is None:
            return
        if not entry.counted:
            entry.counted = True
            self._shows.append(now)
        self._current = entry

    def view(self) -> tuple[tuple[str, Card] | None, int]:
        """The card on the screen with its id, and how many there are."""
        with self._lock:
            if self._hidden:
                return None, 0
            current = self._current
            shown = (current.id, current.card) if current else None
            return shown, len(self._queue)

    def take_to_speak(self) -> list[Card]:
        with self._lock:
            found = [
                e
                for e in self._queue
                if e.card.urgent and not e.spoken and not self._hidden
            ]
            for entry in found:
                entry.spoken = True
            return [entry.card for entry in found]

    def listen(self, changed: Callable[[], None]) -> None:
        self._listeners.append(changed)

    def _tell(self) -> None:
        now = self.view()
        with self._lock:
            if now == self._last:
                return
            self._last = now
        for listener in list(self._listeners):
            try:
                listener()
            except Exception as exc:  # noqa: BLE001 - showing must not break adding
                print(f"[Cards] not shown: {type(exc).__name__}: {exc}")

    # ── what the person does ─────────────────────────────────────────────────

    def on_command(self, name: str, run: Callable[[Mapping], object]) -> None:
        self._commands[name] = run

    def press(self, id: str, number: int) -> bool:
        """A button of the card on the screen. False when it is not there."""
        with self._lock:
            entry = self._current
            if self._hidden or entry is None or entry.id != id:
                return False
            if not 0 <= number < len(entry.card.buttons[:BUTTONS]):
                return False
            button = entry.card.buttons[number]
            self._seen[_print(entry.card)] = self._clock()
            self._closed.pop(entry.card.kind, None)
            self._take(entry)
            self._write_state()
        self._tell()
        if button.tool:
            if self.run_tool:
                self.run_tool(button.tool, dict(button.args))
        elif run := self._commands.get(button.command):
            run(button.args)
        return True

    def dismiss(self, id: str) -> bool:
        with self._lock:
            entry = self._current
            if entry is None or entry.id != id:
                return False
            kind = entry.card.kind
            self._seen[_print(entry.card)] = self._clock()
            if not entry.card.at_once:
                self._closed[kind] = self._closed.get(kind, 0) + 1
            self._take(entry)
            if self._closed.get(kind, 0) >= _PATIENCE:
                del self._closed[kind]
                self._rests[kind] = self._clock() + _REST
                for other in [e for e in self._queue if e.card.kind == kind]:
                    if not other.card.urgent:
                        self._take(other)
            self._write_state()
        self._tell()
        return True

    def _take(self, entry: _Entry) -> None:
        self._queue.remove(entry)
        if self._current is entry:
            self._current = None

    # ── what outlives a restart ──────────────────────────────────────────────

    def _read_state(self) -> None:
        if not self._state:
            return
        try:
            kept = json.loads(self._state.read_text(encoding="utf-8"))
            self._closed = {str(k): int(v) for k, v in kept["closed"].items()}
            self._rests = {str(k): float(v) for k, v in kept["rests"].items()}
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self._closed, self._rests = {}, {}

    def _write_state(self) -> None:
        if not self._state:
            return
        try:
            self._state.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._state.with_suffix(".tmp")
            kept = {"closed": self._closed, "rests": self._rests}
            tmp.write_text(json.dumps(kept), encoding="utf-8")
            tmp.replace(self._state)
        except OSError as exc:
            print(f"[Cards] not remembered: {type(exc).__name__}: {exc}")


def _print(card: Card) -> tuple:
    return card.key or card.kind, card.title, card.lines


_board: Board | None = None
_making = threading.Lock()


def board() -> Board:
    """The one of this program."""
    global _board
    with _making:
        if _board is None:
            from core.runtime_paths import PATHS

            _board = Board(state=PATHS.config_dir / "cards.json")
        return _board


def add(card: Card) -> str:
    return board().add(card)


def through_gate(gateway, name: str, args: dict, *, approved=None) -> str:
    """The person pressed a button that calls a tool: the same gate as any
    request. Returns what stood in the way or what the tool said."""
    from core import confirm, tool_gateway

    caller = tool_gateway.Caller("conversation", confirm.DESKTOP)
    answer = gateway.authorise(name, args, caller, approved=approved)
    if isinstance(answer, tool_gateway.Answer):
        return answer.text
    return str(gateway.execute(answer) or "")
