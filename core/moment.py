"""Whether now is a good moment for JARVIS to speak unasked.

Remarks, headlines, computer warnings and finished tasks all ask `may_speak`.
Reminders do not: the system scheduler shows them by itself. Times are seconds
of one monotonic clock, which the caller reads.
"""

from collections.abc import Callable

VOICE_SECONDS = 10.0  # after the person's last words
CONVERSATION_SECONDS = 30.0
TYPING_SECONDS = 60.0
BETWEEN_HELD_SECONDS = 60.0


def may_speak(
    now: float,
    *,
    speaking: bool,
    heard_at: float,
    typed_at: float,
    quiet_hours: bool,
    urgent: bool = False,
) -> bool:
    """`typed_at` is 0 when nothing was typed. Urgent news (a failure, a
    deadline) passes everything but a voice."""
    if speaking or now - heard_at < VOICE_SECONDS:
        return False
    if urgent:
        return True
    typing = typed_at > 0 and now - typed_at < TYPING_SECONDS
    return not (quiet_hours or typing or now - heard_at < CONVERSATION_SECONDS)


class Held:
    """What had to wait. It is given back one at a time, urgent first."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._items: list[tuple[str, str, bool]] = []
        self._last = float("-inf")

    def __len__(self) -> int:
        return len(self._items)

    def put(self, kind: str, message: str, urgent: bool = False) -> None:
        # Only the newest computer warning is still true.
        if kind == "system_monitor":
            self._items = [row for row in self._items if row[0] != kind]
        if (kind, message, urgent) not in self._items:
            self._items.append((kind, message, urgent))

    def take(self, may: Callable[[bool], bool]) -> tuple[str, str, bool] | None:
        """The next one that `may(urgent)` allows now, or None."""
        early = self._clock() - self._last < BETWEEN_HELD_SECONDS
        for row in sorted(self._items, key=lambda row: not row[2]):
            if may(row[2]) and (row[2] or not early):
                self._items.remove(row)
                self._last = self._clock()
                return row
        return None
