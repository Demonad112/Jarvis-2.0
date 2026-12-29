"""The program in front and the title of its window.

The title is private. It is read only when the caller asks for it, after it has
seen which program it belongs to, and it is returned to nobody else. Windows
only: elsewhere nothing is known.
"""

from __future__ import annotations

import sys
from collections.abc import Callable


def window() -> tuple[str, int, Callable[[], str]] | None:
    """The program's name, its process number and a way to read the title."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    import psutil

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    handle = user.GetForegroundWindow()
    if not handle:
        return None
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(pid))
    if not pid.value:
        return None

    def title() -> str:
        # Sends no message to the program, so a hung one cannot hold us.
        text = ctypes.create_unicode_buffer(512)
        user.InternalGetWindowText(wintypes.HWND(handle), text, len(text))
        return text.value

    return psutil.Process(pid.value).name(), pid.value, title
