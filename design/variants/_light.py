"""Light drawn with lines, for the Stark looks. No blur anywhere."""

import math

import _kit as kit
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QFont, QFontMetricsF, QPen, QPolygonF, QRadialGradient

from gui.themes.tokens import C


def pen(p, color, a, width, flat=False):
    cap = Qt.PenCapStyle.FlatCap if flat else Qt.PenCapStyle.RoundCap
    p.setPen(
        QPen(kit.alpha(color, a), width, cap=cap, join=Qt.PenJoinStyle.RoundJoin)
    )
    p.setBrush(Qt.BrushStyle.NoBrush)


def ring(p, x, y, rx, ry=None):
    p.drawEllipse(QPointF(x, y), rx, rx if ry is None else ry)


def arc(p, x, y, r, start, span, ry=None):
    """Degrees, counter-clockwise from three o'clock."""
    ry = r if ry is None else ry
    box = QRectF(x - r, y - ry, 2 * r, 2 * ry)
    p.drawArc(box, round(start * 16), round(span * 16))


def at(x, y, r, degrees):
    w = math.radians(degrees)
    return QPointF(x + math.cos(w) * r, y - math.sin(w) * r)


def glow(p, x, y, r, color, a):
    shine = QRadialGradient(x, y, r)
    shine.setColorAt(0, kit.alpha(color, a))
    shine.setColorAt(0.4, kit.alpha(color, a * 0.38))
    shine.setColorAt(1, kit.alpha(color, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shine)
    p.drawEllipse(QPointF(x, y), r, r)


def line(p, points):
    p.drawPolyline(QPolygonF(points))


def label(families, pixels, weight=QFont.Weight.Medium):
    """The state in words, with its colour in a dot beside it."""

    def draw(hud, p, W, top, side):
        text = kit.word(hud)
        font = kit.font(families, pixels, weight)
        wide = QFontMetricsF(font).horizontalAdvance(text) + 20
        left = (W - wide) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(kit.mark(hud))
        p.drawEllipse(QPointF(left + 5, top + 17), 4.5, 4.5)
        p.setFont(font)
        p.setPen(kit.alpha(C.TEXT, 255))
        p.drawText(
            QRectF(left + 20, top, wide + 10, 32), Qt.AlignmentFlag.AlignVCenter, text
        )

    return draw
