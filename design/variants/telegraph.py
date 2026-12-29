"""d. Telegraph: a ship's order telegraph. A pointer stands at what JARVIS does."""

import math

import _kit as kit
from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPen, QPolygonF

from gui.themes.tokens import C

DARK = (
    "#08171a #0c1f23 #143036 #1d4047 #1f434a #2a535b #46757d #5f9199 "
    "#eadfc6 #a39a80 #2f4a47 #e4e6da #a9c0bf #8aa8a9 #fbf7ea"
)
LIGHT = (
    "#dfe7e4 #f1f5f2 #e3ebe7 #d0ddd8 #bfcfca #aec1bb #86a09b #6a8782 "
    "#17474f #4b757b #c6dad6 #12302f #35534f #48645f #051e20"
)
PLATES = ("muted", "listening", "thinking", "speaking")
NAMES = {"muted": "Muted", "listening": "Listening", "thinking": "Thinking",
         "speaking": "Speaking"}
FACE = ["Bahnschrift", "DIN Alternate"]
EACH, GAP = 45.0, 1.6


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 3, 2)
    kit.canvas(HudCanvas, lambda *_: None, 4)


def _at(cx, cy, far, angle):
    w = math.radians(angle)
    return QPointF(cx + math.cos(w) * far, cy - math.sin(w) * far)


def _plate(cx, cy, inner, outer, start, sweep):
    """A piece of a ring; angles in degrees, counter-clockwise from the right."""
    path = QPainterPath()
    path.arcMoveTo(QRectF(cx - outer, cy - outer, 2 * outer, 2 * outer), start)
    path.arcTo(QRectF(cx - outer, cy - outer, 2 * outer, 2 * outer), start, sweep)
    path.arcTo(
        QRectF(cx - inner, cy - inner, 2 * inner, 2 * inner), start + sweep, -sweep
    )
    path.closeSubpath()
    return path


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp = kit.state(hud), kit.level(hud)
    outer = r * 0.93
    inner = outer * 0.40
    hy = cy + outer * 0.50
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), r * 0.95
    ink = QColor("#071416")
    font = kit.font(FACE, max(12, r * 0.088), QFont.Weight.DemiBold)
    metrics = QFontMetricsF(font)
    p.setFont(font)
    aim = 90.0

    for i, name in enumerate(PLATES):
        start = 180 - EACH * (i + 1)
        middle = start + EACH / 2
        on = name == state
        far = outer * 1.09 if on else outer
        if on:
            aim = middle
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(kit.mark(hud) if on else QColor(C.PANEL2))
        p.drawPath(_plate(cx, hy, inner, far, start + GAP / 2, EACH - GAP))
        spot = _at(cx, hy, outer * 0.755, middle)
        wide = metrics.horizontalAdvance(NAMES[name])
        p.setPen(ink if on else QColor(C.TEXT_MED))
        p.drawText(
            QRectF(spot.x() - wide, spot.y() - 14, 2 * wide, 28),
            Qt.AlignmentFlag.AlignCenter,
            NAMES[name],
        )
        # The rim counts the voice, over the plate it belongs to.
        ticks = 11
        lit = round(amp * ticks) if on and name in ("listening", "speaking") else 0
        for some, color, length in (
            (range(lit), kit.mark(hud), 0.085),
            (range(lit, ticks), QColor(C.BORDER_B), 0.04),
        ):
            lines = []
            for k in some:
                angle = start + EACH - (k + 0.5) * EACH / ticks
                lines.append(
                    QLineF(
                        _at(cx, hy, outer * 1.13, angle),
                        _at(cx, hy, outer * (1.13 + length), angle),
                    )
                )
            if lines:
                p.setPen(QPen(color, 2.4, cap=Qt.PenCapStyle.FlatCap))
                p.drawLines(lines)

    # The handle: broad at the hub, a point at the plate.
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(C.TEXT_DIM if state == "idle" else C.PRI))
    tip = inner * (0.9 if state == "idle" else 1.16)
    base = inner * 0.17
    p.drawPolygon(
        QPolygonF(
            [
                _at(cx, hy, base, aim + 90),
                _at(cx, hy, tip, aim),
                _at(cx, hy, base, aim - 90),
            ]
        )
    )
    p.drawEllipse(QPointF(cx, hy), inner * 0.30, inner * 0.30)
    p.setBrush(QColor(C.PANEL))
    p.drawEllipse(QPointF(cx, hy), inner * 0.13, inner * 0.13)

    # The maker's plate. A state without a place on the dial is written here.
    text = (hud._assistant_name or "").replace(".", "")
    if kit.state(hud) == "idle":
        text = kit.word(hud)
    font = kit.font(FACE, max(15, r * 0.105))
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
    p.setFont(font)
    p.setPen(QColor(C.TEXT_MED))
    p.drawText(
        QRectF(cx - r, hy + outer * 0.24, 2 * r, 32), Qt.AlignmentFlag.AlignCenter, text
    )
