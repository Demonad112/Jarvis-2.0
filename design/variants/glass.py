"""b. Glass: a drop that listens with its whole body and looks at you."""

import math

import _kit as kit
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
    QTransform,
)

from gui.themes.tokens import C

DARK = (
    "#0c0e15 #12151f #1b1f2d #262c3e #2a3044 #343b53 #4d5675 #667196 "
    "#8fdcf5 #4a8aa6 #1c3344 #e1e5f1 #a9b1c9 #8c95b0 #f8faff"
)
LIGHT = (
    "#e9ecf4 #f7f8fc #eceff7 #dfe4f0 #d2d8e6 #c2cadb #a6b0c6 #8791ab "
    "#0b6480 #4796ae #d6ebf3 #20263a #474f68 #59627d #10152a"
)
STEPS = 90


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 20, 9)
    kit.canvas(HudCanvas, label, 26, border=False)


def _smooth(points):
    path = QPainterPath()
    last = points[-1]
    path.moveTo((last + points[0]) / 2)
    for here, after in zip(points, [*points[1:], points[0]]):
        path.quadTo(here, (here + after) / 2)
    path.closeSubpath()
    return path


def _outline(state, amp, t, cx, cy, R):
    """The skin of the drop. Each state gives it another silhouette."""
    points = []
    for i in range(STEPS):
        w = i / STEPS * math.tau
        x, y = math.cos(w), math.sin(w)
        k = 1 + 0.012 * math.sin(3 * w + t * 0.8)
        if state == "speaking":
            k += (0.02 + 0.055 * amp) * math.sin(4 * w + t * 4)
            k += (0.015 + 0.055 * amp) * math.sin(7 * w - t * 2.6 + 1)
        elif state == "listening":
            k += 0.02 * amp * math.sin(6 * w + t * 5)
        x, y = x * k, y * k
        if state == "thinking":
            # It leans towards what it is looking for.
            pull = max(0.0, math.cos(w + 0.95)) ** 5 * 0.27
            x, y = x * 0.95 + pull * 0.58, y * 0.95 - pull * 0.81
        elif state == "muted":
            # It has let go and lies flat.
            x, y = x * 1.24, (y * 0.62 if y < 0 else y * 0.42) + 0.34
        points.append(QPointF(cx + x * R, cy + y * R))
    return points


def _film(state, mark):
    """Colours of a thin film, with the state's own colour in the lower half."""
    if state == "muted":
        return [mark, QColor("#8d5a72"), QColor("#c0849a"), QColor("#7a4660"), mark]
    if state == "idle":
        mark = QColor(C.PRI)
    # Counter-clockwise from three o'clock.
    return [QColor("#6f8cff"), QColor("#86e3ff"), QColor("#c79bff"), mark, mark]


def _drop(p, path, cx, cy, R, film, light, strong=1.0):
    """Three fills and one line: the film, the dark inside, the light below."""
    box = path.boundingRect()
    mx, my = box.center().x(), box.center().y()
    wide, high = box.width() / 2, box.height() / 2
    ring = QConicalGradient(mx, my, 20)
    for i, color in enumerate((*film, film[0])):
        ring.setColorAt(i / len(film), QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ring)
    p.drawPath(path)

    # The inside covers the film, less and less towards the rim. It is
    # stretched with the drop, so a flat one has a rim of the same kind.
    stretch = QTransform().translate(mx, my).scale(wide, high)
    core, edge = ("#ffffff", "#e6ebf8") if light else ("#0b0f1e", "#141a30")
    body = QRadialGradient(0, 0, 1)
    for at, color, a in (
        (0, core, 255), (0.62, edge, 252), (0.80, edge, 222), (0.93, edge, 150),
        (1, edge, 95),
    ):
        body.setColorAt(at, kit.alpha(color, 255 - (255 - a) * strong))
    inside = QBrush(body)
    inside.setTransform(stretch)
    p.setBrush(inside)
    p.drawPath(path)

    # Light that has gone through collects at the bottom.
    pool = QRadialGradient(mx, box.bottom() + high * 0.18, max(wide, high) * 1.02)
    pool.setColorAt(0, kit.alpha(film[-1], 150 * strong))
    pool.setColorAt(0.45, kit.alpha(film[-1], 60 * strong))
    pool.setColorAt(1, kit.alpha(film[-1], 0))
    p.setBrush(pool)
    p.setPen(QPen(ring, max(1.2, R * 0.016)))
    p.drawPath(path)


def _lamp(p, points, cx, cy, light):
    """The window that every glass ball reflects. It follows the skin."""
    middle = QPointF(cx, cy)
    first, last = int(STEPS * 0.575), int(STEPS * 0.80)
    outer, inner = [], []
    for i in range(first, last + 1):
        share = (i - first) / (last - first)
        thick = 0.115 * math.sin(math.pi * share ** 0.8) ** 0.8
        outer.append(middle + (points[i] - middle) * 0.885)
        inner.append(middle + (points[i] - middle) * (0.885 - thick))
    shape = QPainterPath()
    shape.addPolygon(QPolygonF([*outer, *reversed(inner)]))
    shape.closeSubpath()
    shine = QLinearGradient(outer[0], outer[-1])
    shine.setColorAt(0, QColor(255, 255, 255, 120 if light else 40))
    shine.setColorAt(0.6, QColor(255, 255, 255, 240 if light else 165))
    shine.setColorAt(1, QColor(255, 255, 255, 160 if light else 70))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shine)
    p.drawPath(shape)


def _eyes(p, state, amp, cx, cy, R, look, color):
    gx, gy = look
    if state == "thinking":
        gx, gy = 0.20, -0.24
    elif state == "muted":
        gx, gy = 0.0, 0.30
    line = QPen(color, R * 0.052, cap=Qt.PenCapStyle.RoundCap)
    for side in (-1, 1):
        x = cx + R * (side * 0.27 + gx)
        y = cy + R * (gy - 0.02)
        if state == "muted":
            p.setPen(line)
            p.drawLine(QPointF(x - R * 0.13, y), QPointF(x + R * 0.13, y))
        elif state == "speaking":
            # Smiling eyes.
            p.setPen(line)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(
                QRectF(x - R * 0.13, y - R * 0.10, R * 0.26, R * 0.26), 20 * 16, 140 * 16
            )
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            tall = 0.13 if state == "thinking" else 0.10 if state == "idle" else 0.19
            p.drawEllipse(QPointF(x, y), R * 0.092, R * (tall + 0.03 * amp))


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    light, mark = kit.is_light(), kit.mark(hud)
    R = r * 0.68
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), R * 1.25
    film = _film(state, mark)

    if state == "listening":
        # A ring in the air for the voice that arrives.
        p.setBrush(Qt.BrushStyle.NoBrush)
        for step, a in ((1, 170), (2, 80)):
            far = R * (1 + step * (0.13 + 0.05 * amp))
            p.setPen(QPen(kit.alpha(mark, a), 2.4 - 0.6 * step))
            p.drawEllipse(QPointF(cx, cy), far, far)

    points = _outline(state, amp, t, cx, cy, R)
    path = _smooth(points)
    _drop(p, path, cx, cy, R, film, light, 0.8 if state == "muted" else 1.0)
    middle = path.boundingRect().center()
    _lamp(p, points, middle.x(), middle.y(), light)
    look = (hud._pointer_tilt_x * 0.6, hud._pointer_tilt_y * 0.8)
    _eyes(p, state, amp, cx, cy, R, look, QColor(C.WHITE))

    if state == "thinking":
        # Thoughts come away as smaller drops.
        for x, y, size in ((0.92, -1.02, 0.135), (1.22, -1.20, 0.08)):
            y += 0.02 * math.sin(t * 2 + x * 5)
            small = QPainterPath()
            small.addEllipse(QPointF(cx + x * R, cy + y * R), size * R, size * R)
            _drop(p, small, cx + x * R, cy + y * R, size * R * 2.4, film, light)


def label(hud, p, W, top, side):
    text = kit.word(hud)
    font = kit.font(["Segoe UI Variable Display", "Inter"], 17, QFont.Weight.DemiBold)
    wide = QFontMetricsF(font).horizontalAdvance(text) + 20
    left = (W - wide) / 2
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(kit.mark(hud))
    p.drawEllipse(QPointF(left + 5, top + 16), 5, 5)
    p.setFont(font)
    p.setPen(QColor(C.TEXT))
    p.drawText(
        QRectF(left + 20, top, wide + 10, 30), Qt.AlignmentFlag.AlignVCenter, text
    )
