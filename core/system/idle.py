"""Whether the person is at the keyboard, asked in one place."""

from __future__ import annotations


def idle_seconds() -> float | None:
    """Since the last key or mouse movement; None where the system does not say."""
    from core.presence import os_idle_seconds

    return os_idle_seconds()


def locked() -> bool:
    """True only where the system says so."""
    from core.presence import screen_locked

    return screen_locked() is True
