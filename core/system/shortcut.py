"""One key combination that works while another program is in front.

Windows only: the system calls us, so nothing is polled. Elsewhere `listen`
answers False and the person uses the window, the tray or their voice.
"""

from __future__ import annotations

import re
import sys
import threading
from collections.abc import Callable

_MODIFIERS = {"alt": 1, "ctrl": 2, "shift": 4}
_NO_REPEAT = 0x4000
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012


def parse(keys: str) -> tuple[int, int] | None:
    """Modifier flags and key code of "Ctrl+Alt+J", or None if it may not be taken.

    A letter, a digit or Space needs two modifiers: with one or none it would be
    taken away from every other program. A function key needs one.
    """
    *modifiers, key = str(keys or "").casefold().replace(" ", "").split("+")
    if len(set(modifiers)) != len(modifiers) or not set(modifiers) <= set(_MODIFIERS):
        return None
    if re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", key):
        code, least = 0x6F + int(key[1:]), 1
    elif re.fullmatch(r"[a-z0-9]", key):
        code, least = ord(key.upper()), 2
    elif key == "space":
        code, least = 0x20, 2
    else:
        return None
    if len(modifiers) < least:
        return None
    return sum(_MODIFIERS[name] for name in modifiers), code


def listen(
    keys: str, pressed: Callable[[], None], hand_to: int = 0
) -> Callable[[], None] | bool:
    """Call `pressed` on "Ctrl+Alt+J" and the like. False: not available, or
    another program has taken it. Otherwise the answer gives the keys back.

    `hand_to` is a process that may put its window in front when they are pressed:
    only the one that the system told of the keys may pass that right on.
    """
    parsed = parse(keys)
    if sys.platform != "win32" or parsed is None:
        return False
    flags, code = parsed
    ready, thread_id = threading.Event(), []

    def serve() -> None:
        import ctypes
        from ctypes import wintypes

        user = ctypes.WinDLL("user32", use_last_error=True)
        message = wintypes.MSG()
        try:
            # Makes the queue, so that a WM_QUIT sent at once is not lost.
            user.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
            if not user.RegisterHotKey(None, 1, flags | _NO_REPEAT, code):
                return
            thread_id.append(ctypes.windll.kernel32.GetCurrentThreadId())
        finally:
            ready.set()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == _WM_HOTKEY:
                try:
                    if hand_to:
                        user.AllowSetForegroundWindow(hand_to)
                    pressed()
                except Exception as exc:  # noqa: BLE001 - keep listening
                    print(f"[Shortcut] {type(exc).__name__}: {exc}")
        user.UnregisterHotKey(None, 1)

    thread = threading.Thread(target=serve, daemon=True, name="shortcut")
    thread.start()
    ready.wait(5)
    if not thread_id:
        return False

    def release() -> None:
        import ctypes

        ctypes.windll.user32.PostThreadMessageW(thread_id[0], _WM_QUIT, 0, 0)
        thread.join(2)

    return release
