"""What the look variants share: the state, the card, and patched corners."""

from __future__ import annotations

import re

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from gui.themes import tokens
from gui.themes.tokens import C

WORDS = {
    "muted": "Microphone muted",
    "speaking": "Speaking",
    "thinking": "Thinking",
    "listening": "Listening",
}
MARKS = {"muted": "MUTED_C", "speaking": "ACC", "thinking": "ACC2", "listening": "GREEN"}


def state(hud) -> str:
    if hud.muted:
        return "muted"
    if hud.speaking:
        return "speaking"
    if hud.state in ("THINKING", "PROCESSING"):
        return "thinking"
    return "listening" if hud.state == "LISTENING" else "idle"


def word(hud) -> str:
    return WORDS.get(state(hud)) or hud.state.replace("_", " ").capitalize()


def mark(hud) -> QColor:
    """The colour that carries the meaning; the same in every theme."""
    return QColor(getattr(C, MARKS.get(state(hud), "PRI")))


def level(hud) -> float:
    return 0.0 if hud.muted else max(0.0, min(1.0, hud._amp_disp))


def is_light() -> bool:
    return tokens.THEME_MODE == "light"


def alpha(color, value) -> QColor:
    color = QColor(color)
    color.setAlpha(max(0, min(255, int(value))))
    return color


def font(families, pixels, weight=QFont.Weight.Normal) -> QFont:
    f = QFont()
    f.setFamilies([*families, "Inter", "Segoe UI", "Noto Sans"])
    f.setPixelSize(int(pixels))
    f.setWeight(weight)
    return f


def set_tokens(C, dark: str, light: str) -> None:
    names = (
        "BG PANEL PANEL2 PANEL3 BORDER BORDER_A BORDER_B BORDER_H "
        "PRI PRI_DIM PRI_GHO TEXT TEXT_MED TEXT_DIM WHITE"
    ).split()
    for name, value in zip(names, (light if is_light() else dark).split(), strict=True):
        setattr(C, name, value)
    C.DARK = C.BAR_BG = C.BG
    C.ACCENT = C.INFO = C.PRI


def corners(styles, card: int, control: int) -> None:
    """Give the shared controls other corners, in this process only."""
    for name, radius in (
        ("_card_qss", card),
        ("_ghost_qss", control),
        ("_input_qss", control),
        ("_combo_qss", control),
    ):
        old = getattr(styles, name)

        def new(*args, _old=old, _radius=radius):
            return re.sub(r"radius: \d+px", f"radius: {_radius}px", _old(*args))

        setattr(styles, name, new)


def canvas(HudCanvas, label, card: int, border: bool = True) -> None:
    """Replace the whole centre card. The centrepiece stays in _paint_orb3d."""

    def paint_event(hud, _):
        p = QPainter(hud)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = hud.width(), hud.height()
        box = QRectF(hud.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shape = QPainterPath()
        shape.addRoundedRect(box, card, card)
        p.fillPath(shape, QColor(C.PANEL))
        side = min(W, H)
        bottom = H / 2 + side * 0.40
        band = max(60.0, bottom - 24.0)
        r = min(W * 0.46, band / 2)
        p.save()
        hud._paint_orb3d(p, W / 2, 12 + band / 2, r, W, band)
        p.restore()
        label(hud, p, W, bottom, side)
        if border:
            p.setPen(QPen(QColor(C.BORDER), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(shape)
        p.end()

    HudCanvas.paintEvent = paint_event
