"""How the answer being given reaches the person: heard or only read, and its
words while they are still coming.

A typed message gets a silent answer, what was said gets a voice, and what
JARVIS says on its own (reminders, lessons, reports) is always heard. The way
belongs to the request and lasts until its answer is over.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

PERIOD = 0.1  # s between two pieces of an answer shown to the person

# Of what is being sent now.
_SENDING: ContextVar[bool] = ContextVar("answer_aloud", default=True)


def current() -> bool:
    return _SENDING.get()


@contextmanager
def sending(aloud: bool) -> Iterator[None]:
    """Messages to the model sent inside are answered this way."""
    token = _SENDING.set(aloud)
    try:
        yield
    finally:
        _SENDING.reset(token)


class Way:
    def __init__(self, spoken: Callable[[], bool]) -> None:
        self._spoken = spoken  # is what was said answered aloud?
        self.reset()

    def reset(self) -> None:
        self._next: bool | None = None  # of what was sent; None: the microphone
        self._requests = 0
        self._turn: tuple[bool, int] | None = None

    def sent(self) -> None:
        """A message is on its way to the model."""
        self._next = current()
        self._requests += 1

    def heard(self) -> None:
        """The person spoke. An answer already under way stays as it is."""
        self._next = None
        self._requests += 1

    def aloud(self) -> bool:
        """Of the answer being given; settled with its first sign."""
        if self._turn is None:
            chosen = self._spoken() if self._next is None else self._next
            self._turn = (chosen, self._requests)
        return self._turn[0]

    def turn_over(self, *, more_to_come: bool = False) -> None:
        if self._turn is None:
            return
        # Kept when tools still work for the request, or another one came in.
        if not more_to_come and self._turn[1] == self._requests:
            self._next = None
        self._turn = None


class Writing:
    """The words of an answer as they come, a few times a second. `show` takes
    the text so far, the chat, the number of the turn and whether it is over."""

    def __init__(
        self,
        show: Callable[[str, str, int, bool], None],
        clock: Callable[[], float] = time.monotonic,
        later: Callable[[float, Callable[[], None]], object] | None = None,
    ) -> None:
        self._show = show
        self._clock = clock
        self._later = later
        self._lock = threading.Lock()
        self._turn = 0
        self._open = self._due = False
        self._text = self._chat = self._shown = ""
        self._last = 0.0

    def write(self, text: str, chat_id: str) -> None:
        with self._lock:
            if not self._open:
                self._turn += 1
                self._open = True
                self._shown, self._last = "", float("-inf")
            self._text, self._chat = text, chat_id
            self._pass_on()

    @property
    def under_way(self) -> bool:
        return self._open

    def end(self) -> None:
        """The finished line replaces it, or nothing is to be seen of it."""
        with self._lock:
            if self._open:
                self._open = False
                self._show("", self._chat, self._turn, True)

    def _flush(self) -> None:
        with self._lock:
            self._due = False
            if self._open and self._text != self._shown:
                self._pass_on()

    def _pass_on(self) -> None:
        wait = self._last + PERIOD - self._clock()
        if wait <= 0:
            self._last, self._shown = self._clock(), self._text
            self._show(self._text, self._chat, self._turn, False)
        elif not self._due:
            self._due = True
            later = self._later or asyncio.get_running_loop().call_later
            later(wait, self._flush)
