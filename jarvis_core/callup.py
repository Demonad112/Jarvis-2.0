"""The key that brings the input line of the window from any program."""

from __future__ import annotations

from typing import Any, Callable

from core import stop
from core.system import shortcut
from jarvis_core.setting import Refused, _t
from memory import config_manager as c

# The first is suggested; the next is taken when another program has it.
KEYS = ("Ctrl+Alt+J", "Ctrl+Alt+K", "Ctrl+Alt+Space", "Ctrl+Shift+F8")


class CallUp:
    def __init__(
        self,
        pressed: Callable[[], None],
        tell: Callable[[str], None],
        window_pid: int = 0,
        listen: Callable[..., Any] = shortcut.listen,
    ) -> None:
        self._pressed, self._tell, self._pid = pressed, tell, window_pid
        self._listen = listen
        self._release: Callable[[], None] | None = None
        self.keys = ""  # what is held now

    def _take(self, keys: str) -> bool:
        release = self._listen(keys, self._pressed, hand_to=self._pid)
        if release:
            self._release, self.keys = release, keys
        return bool(release)

    def start(self) -> None:
        """Once, after the Stop key, which therefore has the first claim."""
        chosen = c.get_call_up_key()
        if chosen == "off":
            return
        if chosen:
            if not self._take(chosen):
                self._tell(
                    _t(
                        "{key} is taken by another program. Choose another one in the settings.",
                        key=chosen,
                    )
                )
            return
        for keys in KEYS:
            if self._take(keys):
                c.save_call_up_key(keys)
                self._tell(
                    _t(
                        "{key} brings the input line from any program. You can change it in the settings.",
                        key=keys,
                    )
                )
                return

    def change(self, keys: str) -> None:
        """The person chose in the settings. What is held stays if it fails."""
        before, held = self._release, self.keys
        if keys == held:
            c.save_call_up_key(keys)
            return
        if keys != "off":
            if keys == stop.SHORTCUT or not self._take(keys):
                raise Refused(
                    _t(
                        "{key} is taken by another program. Choose another one in the settings.",
                        key=keys,
                    )
                )
        else:
            self._release, self.keys = None, ""
        if before:
            before()
        c.save_call_up_key(keys)
