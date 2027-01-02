"""The focus timer. There is one of it: what is started in the Development view
and what is started by voice (plugins/pomodoro.py) is the same, so the two can
never show different times.

A block ends at a time of the clock. It is written down when it begins, so the
same block goes on after a restart (`take_up`), to the same end and without
breaks. A block whose end passed while JARVIS was closed or the computer slept is
told as missed and not counted: nobody can say that it was spent working.

Nothing here asks a model or the network.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import NamedTuple

from core.runtime_paths import PATHS
from core.user_data import atomic_write_text

MINUTES = 25
MOST_MINUTES = 180
# Later than this after its end, a block was not watched to its end.
LATE = 60.0
# The clock may be changed, so no wait is longer.
_LOOK = 20.0


class Block(NamedTuple):
    phase: str  # "focus" or "break"
    minutes: int
    task: str
    began: float  # times of the clock, in seconds
    ends: float

    def left(self, now: float) -> int:
        """Minutes, the one that is running included."""
        return max(0, min(self.minutes, int(-((now - self.ends) // 60))))


class Ended(NamedTuple):
    how: str  # "finished", "cancelled" or "missed"
    minutes: int  # that it was to last
    spent: int  # whole minutes that it lasted
    task: str
    at: float


class Teller:
    """Who started it hears how it goes, on the thread of the timer. This one
    says nothing."""

    every = _LOOK  # seconds between two calls of `tick` at most

    def tick(self, block: Block) -> None: ...
    def finished(self, minutes: int, rest: int, long: bool) -> None: ...
    def rested(self) -> None: ...
    def over(self) -> None: ...


class _Run:
    def __init__(self, minutes: int, task: str, rest: int, teller: Teller) -> None:
        self.minutes, self.task, self.rest = minutes, task, rest
        self.teller = teller
        self.stop = threading.Event()
        self.completed = 0


class Timer:
    def __init__(
        self,
        state: Path,
        stats: Path,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._state, self._stats, self._clock = state, stats, clock
        self._lock = threading.RLock()
        self._run: _Run | None = None
        self._block: Block | None = None
        self._last: Ended | None = None
        self._listeners: list[Callable[[], None]] = []

    # ── what is going on ─────────────────────────────────────────────────────

    def now(self) -> Block | None:
        with self._lock:
            return self._block

    def last(self) -> Ended | None:
        """How the last one ended, until another is started."""
        with self._lock:
            return self._last

    def listen(self, changed: Callable[[], None]) -> None:
        """Called when it starts, ends, or a minute is over."""
        self._listeners.append(changed)

    def forget(self, changed: Callable[[], None]) -> None:
        if changed in self._listeners:
            self._listeners.remove(changed)

    def _tell(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception as exc:  # noqa: BLE001 - the time goes on
                print(f"[Focus] not shown: {type(exc).__name__}")

    # ── start and stop ───────────────────────────────────────────────────────

    def start(
        self,
        minutes: int = MINUTES,
        task: str = "",
        *,
        rest: int = 0,
        teller: Teller | None = None,
    ) -> bool:
        """False when one is running. With `rest` there is a break of so many
        minutes after each block, and then the next block, until `stop`."""
        minutes = max(1, min(MOST_MINUTES, int(minutes)))
        now = self._clock()
        block = Block("focus", minutes, task, now, now + minutes * 60)
        return self._begin(_Run(minutes, task, rest, teller or Teller()), block)

    def _begin(self, run: _Run, block: Block) -> bool:
        with self._lock:
            if self._run is not None:
                return False
            self._run, self._last = run, None
            self._put(run, block)
        threading.Thread(
            target=self._work, args=(run, block), daemon=True, name="focus"
        ).start()
        self._tell()
        return True

    def stop(self) -> int | None:
        """Ends it at once. How many blocks were completed, or None when nothing
        was running."""
        with self._lock:
            run = self._run
            if run is None:
                return None
            self._close(run, "cancelled")
        self._tell()
        return run.completed

    def _close(self, run: _Run, how: str) -> bool:
        """False when something else has ended it already."""
        with self._lock:
            block = self._block
            if self._run is not run or block is None:
                return False
            if block.phase == "focus":
                now = self._clock()
                spent = int(max(0.0, min(now, block.ends) - block.began) // 60)
                at = now if how == "cancelled" else block.ends
                self._last = Ended(how, block.minutes, spent, block.task, at)
            self._run = self._block = None
            run.stop.set()
            self._write(None)
            return True

    def take_up(self, teller: Teller | None = None) -> None:
        """After a start: the block that was running when JARVIS ended."""
        try:
            kept = json.loads(self._state.read_text(encoding="utf-8"))
            minutes, task = int(kept["minutes"]), str(kept["task"])
            began, ends = float(kept["began"]), float(kept["ends"])
            if not (1 <= minutes <= MOST_MINUTES and 0 < ends - began <= minutes * 60 + 1):
                raise ValueError("not a block")
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            print(f"[Focus] the last block cannot be read: {type(exc).__name__}")
            self._write(None)
            return
        now = self._clock()
        block = Block("focus", minutes, task, began, ends)
        if began <= now < ends:
            self._begin(_Run(minutes, task, 0, teller or Teller()), block)
            return
        with self._lock:
            if self._run is None:
                self._last = Ended("missed", minutes, 0, task, ends)
                self._write(None)
        self._tell()

    # ── the thread of it ─────────────────────────────────────────────────────

    def _work(self, run: _Run, block: Block) -> None:
        try:
            while True:
                how = self._count(run, block)
                if how == "cancelled":
                    return
                if block.phase == "focus" and how == "finished":
                    run.completed += 1
                if how == "missed" or not run.rest:
                    if not self._close(run, how):
                        return
                    if how == "finished":
                        self._record(block)
                        run.teller.finished(block.minutes, 0, False)
                    self._tell()
                    return
                if block.phase == "focus":
                    self._record(block)
                    long = run.completed % 4 == 0
                    rest = max(run.rest, 15) if long else run.rest
                    run.teller.finished(block.minutes, rest, long)
                    block = self._next(run, "break", rest)
                else:
                    run.teller.rested()
                    block = self._next(run, "focus", run.minutes)
                if block is None:
                    return
                self._tell()
        finally:
            if self._close(run, "cancelled"):  # something above failed
                self._tell()
            run.teller.over()

    def _next(self, run: _Run, phase: str, minutes: int) -> Block | None:
        now = self._clock()
        block = Block(phase, minutes, run.task, now, now + minutes * 60)
        with self._lock:
            if self._run is not run:
                return None
            self._put(run, block)
        return block

    def _put(self, run: _Run, block: Block) -> None:
        self._block = block
        # A break is not worth going on with after a restart.
        self._write(block if block.phase == "focus" else None)

    def _count(self, run: _Run, block: Block) -> str:
        shown = block.left(self._clock())
        while True:
            left = block.ends - self._clock()
            if left <= 0:
                return "missed" if left < -LATE else "finished"
            minutes = block.left(block.ends - left)
            if minutes != shown:
                shown = minutes
                self._tell()
            run.teller.tick(block)
            # To the next full minute, where the number changes.
            pause = min(left, left % 60 or 60, run.teller.every)
            if run.stop.wait(pause + 0.01):
                return "cancelled"

    # ── what is kept ─────────────────────────────────────────────────────────

    def _write(self, block: Block | None) -> None:
        try:
            if block is None:
                self._state.unlink(missing_ok=True)
                return
            kept = {k: v for k, v in block._asdict().items() if k != "phase"}
            atomic_write_text(self._state, json.dumps(kept, ensure_ascii=False))
        except OSError as exc:
            print(f"[Focus] not kept for a restart: {type(exc).__name__}")

    def today(self) -> dict:
        """What was finished today: date, sessions, minutes, and both per task."""
        try:
            data = json.loads(self._stats.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        day = date.fromtimestamp(self._clock()).isoformat()
        if not isinstance(data, dict) or data.get("date") != day:
            data = {"date": day, "sessions": 0, "minutes": 0, "tasks": {}}
        return data

    def _record(self, block: Block) -> None:
        data = self.today()
        data["sessions"] = data.get("sessions", 0) + 1
        data["minutes"] = data.get("minutes", 0) + block.minutes
        if block.task:
            tasks = data.setdefault("tasks", {})
            tasks[block.task] = tasks.get(block.task, 0) + block.minutes
        try:
            atomic_write_text(self._stats, json.dumps(data, ensure_ascii=False))
        except OSError as exc:
            print(f"[Focus] not counted: {type(exc).__name__}")


def clock_time(at: float) -> str:
    return f"{datetime.fromtimestamp(at):%H:%M}"


def shortcut_name(saved: str) -> str:
    """Of a folder only its own name."""
    parts = [part for part in saved.replace("\\", "/").split("/") if part]
    return parts[-1][:60] if parts else ""


_timer: Timer | None = None
_making = threading.Lock()


def timer() -> Timer:
    """The one of this program."""
    global _timer
    with _making:
        if _timer is None:
            _timer = Timer(
                PATHS.config_dir / "focus.json",
                PATHS.memory_dir / "pomodoro_state.json",
            )
        return _timer
