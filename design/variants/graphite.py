"""The Graphite centrepiece on the bare ground, with the colours of its
specification (design/graphite/tokens.json). See gui/components/sphere.py."""

import json
import re
from pathlib import Path

from PyQt6.QtGui import QPainter

from gui.components.sphere import START_TIME, START_TURN, Centrepiece, Palette
from gui.themes import tokens as theme

_FILE = Path(__file__).resolve().parents[1] / "graphite" / "tokens.json"
_WORDS = {
    "listening": ("LISTENING", "Listening... speak now or press [F4]"),
    "thinking": ("THINKING", "Working on it. [ESC] interrupts"),
    "speaking": ("SPEAKING", "Speaking. [ESC] interrupts"),
    "muted": ("MICROPHONE MUTED", "Press [F4] to turn the microphone on"),
}


def values(mode: str) -> dict[str, str]:
    listed = json.loads(_FILE.read_text("utf-8"))["color"]["tokens"]
    found = {item["name"]: item["value"][mode] for item in listed}

    def solve(value: str) -> str:
        link = re.fullmatch(r"\{(.+)\}", value)
        return solve(found[link[1]]) if link else value

    return {name.replace("-", "_"): solve(value) for name, value in found.items()}


def palette(mode: str) -> Palette:
    found = values(mode)
    return Palette(**{name: found[name] for name in Palette._fields})


def tokens(C):
    for name, value in values(theme.THEME_MODE).items():
        if hasattr(C, name.upper()):
            setattr(C, name.upper(), value)


def setup(HudCanvas, _styles):
    colours = palette(theme.THEME_MODE)

    def paint_event(self, _event):
        state = "muted" if self.muted else self.state.lower()
        word, hint = _WORDS.get(state, (self.state, ""))
        painter = self.__dict__.setdefault("_graphite", Centrepiece())
        p = QPainter(self)
        painter.paint(
            p,
            self.width(),
            self.height(),
            colours,
            state if state in _WORDS else "resting",
            level=self._amp_disp,
            # The preview starts its clocks at 1.2 and 0.6.
            time=START_TIME - 1.2 + self._core_phase,
            turn=START_TURN - 0.6 + self._orb_rot,
            word=word,
            hint=hint,
        )
        p.end()

    helix = HudCanvas.paintEvent
    HudCanvas.paintEvent = lambda self, event: (
        helix(self, event) if self.hud_style == "helix" else paint_event(self, event)
    )
