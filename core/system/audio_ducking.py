"""Optional per-session media ducking on Windows via pycaw.

Lowers other Windows audio sessions (such as Spotify or browser playback) when
JARVIS wakes or push-to-talk is held, and restores their original volumes on
turn completion, interruption, or ``core/stop.py::everything()``.

On non-Windows platforms — or whenever COM/pycaw is unavailable — all calls
degrade cleanly to no-ops and never raise.
"""

from __future__ import annotations

import logging
import os
import platform
import threading

from core import stop

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"
_LOGGER = logging.getLogger("jarvis.audio_ducking")

DEFAULT_DUCK_LEVEL = 0.20


class MediaDucker:
    """Thread-safe Windows per-session audio ducker."""

    def __init__(self, duck_level: float = DEFAULT_DUCK_LEVEL) -> None:
        self._duck_level = max(0.0, min(1.0, float(duck_level)))
        self._lock = threading.Lock()
        self._saved: dict[int, float] = {}
        self._ducked = False

    @property
    def ducked(self) -> bool:
        with self._lock:
            return self._ducked

    def _iter_other_sessions(self):
        """Yield ``(pid, simple_audio_volume)`` for non-JARVIS Windows sessions."""
        if _OS != "Windows":
            return
        import comtypes
        from pycaw.pycaw import AudioUtilities

        try:
            comtypes.CoInitialize()
        except OSError:
            pass

        my_pid = os.getpid()
        for session in AudioUtilities.GetAllSessions():
            proc = getattr(session, "Process", None)
            if proc is None:
                continue
            pid = getattr(proc, "pid", None)
            if pid is None or pid == my_pid:
                continue
            vol = getattr(session, "SimpleAudioVolume", None)
            if vol is None:
                continue
            yield int(pid), vol

    def duck(self, level: float | None = None) -> bool:
        """Lower non-JARVIS audio sessions to ``level``. Idempotent while ducked."""
        if _OS != "Windows":
            return False
        target = self._duck_level if level is None else max(0.0, min(1.0, float(level)))
        with self._lock:
            if self._ducked:
                return True
            saved: dict[int, float] = {}
            try:
                for pid, vol in self._iter_other_sessions():
                    try:
                        current = float(vol.GetMasterVolume())
                        if current > target:
                            saved[pid] = current
                            vol.SetMasterVolume(target, None)
                    except Exception:
                        continue
            except Exception as exc:
                _LOGGER.debug("Media ducking unavailable: %s: %s", type(exc).__name__, exc)
                return False
            self._saved = saved
            self._ducked = bool(saved)
            return self._ducked

    def restore(self) -> bool:
        """Restore previously ducked audio sessions to their original volumes."""
        with self._lock:
            if not self._saved:
                self._ducked = False
                return False
            saved = dict(self._saved)
            self._saved.clear()
            self._ducked = False

        if _OS != "Windows":
            return False
        restored = False
        try:
            for pid, vol in self._iter_other_sessions():
                if pid in saved:
                    try:
                        vol.SetMasterVolume(saved[pid], None)
                        restored = True
                    except Exception:
                        continue
        except Exception as exc:
            _LOGGER.debug("Media restore failed: %s: %s", type(exc).__name__, exc)
        return restored


_DEFAULT_DUCKER = MediaDucker()


def duck(level: float | None = None) -> bool:
    """Lower non-JARVIS audio sessions using the process-wide ducker."""
    return _DEFAULT_DUCKER.duck(level=level)


def restore() -> bool:
    """Restore any ducked audio sessions."""
    return _DEFAULT_DUCKER.restore()


stop.register("audio_ducking", restore)
