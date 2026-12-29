"""How well JARVIS runs: reply times, tools, tokens and cost, kept in one file.

Numbers and fixed names only. No function here takes free text: a tool or model
the program does not know is stored as "other", and everything else is turned
into a number before it is kept.

Recording never raises and never waits: a note is queued, and a thread of its
own reads and writes the file.
"""

from __future__ import annotations

import atexit
import json
import os
import queue
import threading
import time
from collections.abc import Callable, Iterable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from core.i18n import t
from core.runtime_paths import PATHS

# USD per million tokens: text in, audio in, text out, audio out.
# From aistudio.google.com/docs/pricing, paid tier.
PRICES_DATED = "2026-12-29"
PRICES: dict[str, tuple[float, float, float, float]] = {
    "gemini-live-1": (0.75, 3.00, 4.50, 12.00),
    "gemini-3.1-flash-live-preview": (0.75, 3.00, 4.50, 12.00),
    "gemini-2.5-flash-native-audio-preview-12-2025": (0.50, 3.00, 2.00, 12.00),
    "gemini-3.8-flash": (0.75, 0.75, 3.75, 3.75),
    "gemini-3.6-flash": (0.75, 0.75, 3.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 0.30, 2.50, 2.50),
    "gemini-3.1-flash-lite": (0.25, 0.50, 1.50, 1.50),
    "gemini-2.5-flash-lite": (0.10, 0.30, 0.40, 0.40),
    "gemini-4-carbon": (4.00, 4.00, 20.00, 20.00),
    "gemini-4-neon": (3.00, 3.00, 15.00, 15.00),
    "gemini-4-hydrogen": (1.50, 1.50, 7.50, 7.50),
}
# Announced changes: from this day on, the second table applies.
_LATER_FROM = date(2027, 1, 1)
_LATER = {
    "gemini-3.8-flash": (1.50, 1.50, 7.50, 7.50),
    "gemini-3.6-flash": (1.50, 1.50, 7.50, 7.50),
}
OUTCOMES = ("done", "failed", "unverified", "ask", "started")
WARN_AT = (50, 80, 100)
_TIMINGS = ("first_word", "first_sound", "start")
_KEPT_TIMINGS = 500
_KEPT_MONTHS = 13
_SAMPLE_EVERY = 300.0
_SAVE_EVERY = 30.0
_STALE = 120.0  # an answer this late belongs to no question

_known_tools: frozenset[str] = frozenset()


def price(model: str, day: date) -> tuple[float, float, float, float] | None:
    if day >= _LATER_FROM and model in _LATER:
        return _LATER[model]
    return PRICES.get(model)


def know_tools(names: Iterable[str]) -> None:
    """The names of the program's own tools. Every other one is "other"."""
    global _known_tools
    _known_tools = frozenset(str(name) for name in names)


def _settings() -> tuple[bool, float]:
    """(measuring, limit in USD; 0 means none)."""
    from memory import config_manager as c

    return c.get_day_meter_enabled(), float(c.get_month_limit())


def _split(details: Any) -> int:
    """The tokens that are sound."""
    return sum(
        int(one.token_count or 0)
        for one in details or ()
        if "AUDIO" in str(getattr(one, "modality", "")).upper()
    )


def _count(usage: Any, *names: str) -> int | None:
    for name in names:
        value = getattr(usage, name, None)
        if isinstance(value, int):
            return value
    return None


class Meter:
    def __init__(
        self,
        path: Path,
        *,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        settings: Callable[[], tuple[bool, float]] = _settings,
        threaded: bool = True,
    ) -> None:
        self.path = Path(path)
        self._clock, self._monotonic, self._settings = clock, monotonic, settings
        self._threaded = threaded
        self._thread: threading.Thread | None = None
        self._jobs: queue.SimpleQueue = queue.SimpleQueue()
        self._lock = threading.RLock()
        self._data: dict | None = None
        self._dirty = False
        self._process: Any = None
        self._sample_due = self._save_due = 0.0
        self.notify: Callable[[str], Any] | None = None
        # The present exchange.
        self._asked_at: float | None = None
        self._asked = False
        self._waiting = {"first_word": False, "first_sound": False}
        self._ready_seen = False

    # ── recording: any thread, never raises, never waits ─────────────────────

    def _put(self, apply: Callable[[dict], None]) -> None:
        self._jobs.put((self._clock(), apply))
        if self._threaded and self._thread is None:
            with self._lock:
                if self._thread is None:
                    self._thread = threading.Thread(
                        target=self._run, name="day-meter", daemon=True
                    )
                    self._thread.start()

    def asked(self) -> None:
        """The person said or typed something; called again while they speak."""
        self._asked_at, self._asked = self._monotonic(), True
        self._waiting = dict.fromkeys(self._waiting, True)

    def _first(self, kind: str) -> None:
        if not self._waiting[kind] or self._asked_at is None:
            return
        self._waiting[kind] = False
        seconds = self._monotonic() - self._asked_at
        if 0 <= seconds <= _STALE:
            self._put(lambda month: _timing(month, kind, seconds))

    def first_word(self) -> None:
        self._first("first_word")

    def first_sound(self) -> None:
        self._first("first_sound")

    def turn_over(self, spoke: bool, more: bool = False) -> None:
        """`more`: tools still run, and their answer belongs to the same request."""
        if spoke and not self._asked:
            self._put(lambda month: _add(month, "unasked"))
        if not more:
            self._asked, self._asked_at = False, None

    def tool(self, name: str, seconds: float, outcome: str) -> None:
        try:
            name = name if name in _known_tools else "other"
            seconds = max(0.0, float(seconds))
            failed = outcome == "failed" or outcome not in OUTCOMES
        except (TypeError, ValueError):
            return

        def apply(month: dict) -> None:
            row = month.setdefault("tools", {}).setdefault(
                name, {"n": 0, "failed": 0, "seconds": 0.0}
            )
            row["n"] += 1
            row["failed"] += failed
            row["seconds"] = round(row["seconds"] + seconds, 3)

        self._put(apply)

    def usage(self, model: str, usage: Any, *, expected: bool = False) -> None:
        """Tokens as Google reports them. `expected`: a reply that should carry
        them, so that its lack is counted as unknown rather than as nothing."""
        try:
            if usage is None and not expected:
                return
            model = str(model).removeprefix("models/")
            model = model if model in PRICES else "other"
            sent = _count(usage, "prompt_token_count")
            got = _count(usage, "response_token_count", "candidates_token_count")
            extra = _count(usage, "tool_use_prompt_token_count") or 0
            thought = _count(usage, "thoughts_token_count") or 0
            heard = _split(getattr(usage, "prompt_tokens_details", None))
            said = _split(
                getattr(usage, "response_tokens_details", None)
                or getattr(usage, "candidates_tokens_details", None)
            )
            day = date.fromtimestamp(self._clock())
        except Exception:
            return

        def apply(month: dict) -> None:
            row = month.setdefault("tokens", {}).setdefault(model, {})
            _add(row, "calls")
            if sent is None or got is None:
                _add(row, "unknown")
            tokens = (
                max(0, (sent or 0) + extra - heard),
                heard,
                max(0, (got or 0) + thought - said),
                said,
            )
            for key, value in zip(
                ("in_text", "in_audio", "out_text", "out_audio"), tokens
            ):
                _add(row, key, value)
            cost = price(model, day)
            if cost and (sent is not None or got is not None):
                usd = sum(n * p for n, p in zip(tokens, cost)) / 1_000_000
                row["usd"] = row.get("usd", 0.0) + usd
            elif not cost:
                _add(row, "unpriced")

        self._put(apply)

    def ready(self) -> None:
        """A session opened: the first one ends the start, later ones are
        reconnects."""
        if self._ready_seen:
            self._put(lambda month: _add(month, "reconnects"))
            return
        self._ready_seen = True
        try:
            import psutil

            seconds = self._clock() - psutil.Process().create_time()
        except Exception:
            return
        self._put(lambda month: _timing(month, "start", max(0.0, seconds)))

    def handover(self) -> None:
        """Work that was handed over came back done."""
        self._put(lambda month: _add(month, "handovers"))

    # ── the file ─────────────────────────────────────────────────────────────

    def _load(self) -> dict:
        if self._data is None:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                assert isinstance(data["months"], dict)
            except Exception:
                data = {"months": {}}
            self._data = data
        return self._data

    def _month(self, at: float) -> dict:
        months = self._load()["months"]
        name = datetime.fromtimestamp(at).strftime("%Y-%m")
        month = months.setdefault(name, {})
        for old in sorted(months)[:-_KEPT_MONTHS]:
            del months[old]
        return month

    def drain(self) -> None:
        """Apply what is queued."""
        with self._lock:
            while True:
                try:
                    at, apply = self._jobs.get_nowait()
                except queue.Empty:
                    return
                self._apply(at, apply)

    def _apply(self, at: float, apply: Callable[[dict], None]) -> None:
        with self._lock:
            try:
                on, limit = self._settings()
                if not on:
                    return
                month = self._month(at)
                apply(month)
                self._dirty = True
                self._warn(month, limit)
            except Exception as exc:
                print(f"[Meter] not recorded: {type(exc).__name__}")

    def _warn(self, month: dict, limit: float) -> None:
        if limit <= 0:
            return
        spent = _spent(month)
        warned = month.setdefault("warned", [])
        new = [at for at in WARN_AT if spent * 100 >= limit * at and at not in warned]
        if not new:
            return
        warned += new
        said = t(
            "This month's spending reached {percent}% of your limit of ${limit}.",
            percent=new[-1],
            limit=f"{limit:g}",
        )
        if new[-1] >= 100:
            said += " " + t("Background work pauses; we can go on talking.")
        if self.notify is not None:
            self.notify("WARN: " + said)

    def sample(self) -> None:
        try:
            import psutil

            if self._process is None:
                self._process = psutil.Process()
                self._process.cpu_percent()
                return
            cpu = self._process.cpu_percent() / (psutil.cpu_count() or 1)
            memory = self._process.memory_info().rss / 1024**2
        except Exception:
            return

        def apply(month: dict) -> None:
            for key, value in (("cpu", cpu), ("memory", memory)):
                n, total, most = month.get(key) or (0, 0.0, 0.0)
                month[key] = [
                    n + 1,
                    round(total + value, 2),
                    round(max(most, value), 2),
                ]

        self._put(apply)

    def save(self) -> None:
        self.drain()
        with self._lock:
            if not self._dirty:
                return
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                part = self.path.with_suffix(".part")
                part.write_text(json.dumps(self._data), encoding="utf-8")
                os.replace(part, self.path)
                self._dirty = False
            except OSError as exc:
                print(f"[Meter] not saved: {type(exc).__name__}")

    def _run(self) -> None:
        while True:
            now = self._monotonic()
            if now >= self._sample_due:
                self._sample_due = now + _SAMPLE_EVERY
                self.sample()
            if now >= self._save_due:
                self._save_due = now + _SAVE_EVERY
                self.save()
            try:
                job = self._jobs.get(timeout=_SAVE_EVERY)
            except queue.Empty:
                continue
            self._apply(*job)

    # ── reading ──────────────────────────────────────────────────────────────

    def over_limit(self) -> bool:
        try:
            self.drain()
            with self._lock:
                on, limit = self._settings()
                return on and limit > 0 and _spent(self._month(self._clock())) >= limit
        except Exception:
            return False

    def month(self) -> dict:
        """A copy of the present month."""
        self.drain()
        with self._lock:
            return json.loads(json.dumps(self._month(self._clock())))


def _add(row: dict, key: str, value: int = 1) -> None:
    row[key] = row.get(key, 0) + value


def _timing(month: dict, kind: str, seconds: float) -> None:
    if kind in _TIMINGS:
        kept = month.setdefault(kind, [])
        kept.append(round(seconds, 2))
        del kept[:-_KEPT_TIMINGS]


def _spent(month: dict) -> float:
    return sum(row.get("usd", 0.0) for row in month.get("tokens", {}).values())


def spending(month: dict) -> tuple[float | None, int]:
    """(USD, or None when nothing could be priced; requests of unknown cost)."""
    rows = month.get("tokens", {}).values()
    priced = any("usd" in row for row in rows)
    unknown = sum(row.get("unknown", 0) + row.get("unpriced", 0) for row in rows)
    return (_spent(month) if priced else None), unknown


METER = Meter(PATHS.databases_dir / "day_meter.json")
atexit.register(METER.save)

asked = METER.asked
first_word = METER.first_word
first_sound = METER.first_sound
turn_over = METER.turn_over
tool = METER.tool
usage = METER.usage
ready = METER.ready
handover = METER.handover
over_limit = METER.over_limit


def warn_to(notify: Callable[[str], Any]) -> None:
    METER.notify = notify
