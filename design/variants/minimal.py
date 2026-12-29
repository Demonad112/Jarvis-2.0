"""c. Minimal: one line and one dot. What the line does is the state."""

import math

import _kit as kit
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainterPath, QPen

from gui.themes.tokens import C

DARK = (
    "#000000 #010101 #141414 #1f1f1f #262626 #303030 #4a4a4a #6b6b6b "
    "#f5f5f5 #9c9c9c #2b2b2b #e6e6e6 #b0b0b0 #8f8f8f #ffffff"
)
LIGHT = (
    "#ffffff #fefefe #f4f4f4 #eaeaea #e0e0e0 #d2d2d2 #b0b0b0 #8d8d8d "
    "#121212 #5a5a5a #dedede #1e1e1e #4c4c4c #636363 #000000"
)


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 4, 4)
    for name in ("_card_qss", "_ghost_qss", "_input_qss", "_combo_qss"):
        old = getattr(styles, name)
        # Surfaces are told apart by their shade; only a focused one has a line.
        setattr(
            styles,
            name,
            lambda *a, _old=old: _old(*a).replace(
                f"1px solid {C.BORDER};", "1px solid transparent;"
            ),
        )
    kit.canvas(HudCanvas, label, 4, border=False)


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    A = r * 0.60
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), r * 0.75
    line, dot = QPainterPath(), None

    if state == "listening":
        # A cupped hand; the voice lifts the dot.
        for i in range(49):
            w = math.pi * (i / 48)
            q = QPointF(
                cx - math.cos(w) * A * 0.70, cy + (math.sin(w) * 0.70 - 0.22) * A
            )
            line.lineTo(q) if i else line.moveTo(q)
        dot = QPointF(cx, cy - A * (0.10 + 0.50 * amp))
    elif state == "thinking":
        # The line turns back on itself once, and the dot goes round.
        def curl(w):
            x = (w / math.tau - 0.5) * 0.9 + 0.66 * math.sin(w)
            return QPointF(cx + x * A, cy + (0.42 - 0.47 * (1 - math.cos(w))) * A)

        line.moveTo(cx - A, cy + 0.42 * A)
        for i in range(73):
            line.lineTo(curl(i / 72 * math.tau))
        line.lineTo(cx + A, cy + 0.42 * A)
        dot = curl((t * 1.8 + 1.7) % math.tau)
    elif state == "speaking":
        for i in range(97):
            x = i / 48 - 1
            y = math.cos(x * math.pi / 2) ** 1.4 * math.sin(x * 11 - t * 6)
            q = QPointF(cx + x * A, cy + y * A * (0.10 + 0.50 * amp))
            line.lineTo(q) if i else line.moveTo(q)
        dot = QPointF(cx + A, cy)
    else:
        line.moveTo(cx - A, cy)
        if state == "muted":
            # Flat, and cut where the dot sits.
            gap = A * 0.17
            line.lineTo(cx - gap, cy)
            line.moveTo(cx + gap, cy)
            dot = QPointF(cx, cy)
        line.lineTo(cx + A, cy)

    width = max(3.0, r * 0.021)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(
        QPen(
            QColor(C.TEXT_DIM if state in ("muted", "idle") else C.WHITE),
            width,
            cap=Qt.PenCapStyle.RoundCap,
            join=Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.drawPath(line)
    if dot is not None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(kit.mark(hud))
        p.drawEllipse(dot, width * 2.4, width * 2.4)


def label(hud, p, W, top, side):
    p.setFont(
        kit.font(["Segoe UI Variable Display", "Inter"], 20, QFont.Weight.Light)
    )
    p.setPen(QColor(C.TEXT))
    p.drawText(QRectF(0, top - 6, W, 32), Qt.AlignmentFlag.AlignCenter, kit.word(hud))
