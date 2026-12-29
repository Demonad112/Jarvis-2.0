"""4. Hologram: a figure of rings that stands in the light above a table."""

import math

import _kit as kit
import _light as light
from PyQt6.QtCore import QLineF, QPointF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPolygonF

from gui.themes.tokens import C

DARK = (
    "#030915 #061022 #0b1a35 #112548 #162d55 #1d3866 #335a97 #4b77bb "
    "#6db0ff #3a70b5 #10305e #dfeaff #a3bce4 #7f9ac6 #f4f8ff"
)
LIGHT = (
    "#e3eaf6 #f5f8fe #e8eefa #d8e2f3 #c7d4ea #b5c5e0 #8da5cc #6b86b2 "
    "#1450a8 #4a78bd #d0e0f8 #10244a #37496f #475a80 #061231"
)
RINGS = 23
FLAT = 0.24


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 12, 7)
    kit.canvas(HudCanvas, light.label(["Segoe UI Variable Display"], 17), 14)


def _round(state, h, amp, t):
    """The radius of the figure at this height, from 0 at the foot to 1."""
    if state == "listening":  # a dish, open to the room
        return 0.10 + 0.86 * h ** (1.9 - 0.7 * amp)
    if state == "speaking":  # a column that the voice runs up
        beat = math.sin(h * 15 - t * 8) * (0.10 + 0.30 * amp)
        return 0.46 + beat * math.sin(math.pi * min(1, h * 1.1 + 0.08))
    return math.sin(math.pi * (0.06 + 0.88 * h)) * 0.72  # at rest: a sphere


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    mark = kit.mark(hud)
    muted = state == "muted"
    main = QColor(C.PRI)
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), r * 0.95
    foot, tall, wide = cy + r * 0.74, r * 1.50, r * 0.92
    lean = hud._pointer_tilt_x * r * 0.3

    if not muted:
        # The beam of the projector.
        beam = QLinearGradient(0, foot, 0, foot - tall * 1.05)
        beam.setColorAt(0, kit.alpha(main, 85))
        beam.setColorAt(0.55, kit.alpha(main, 22))
        beam.setColorAt(1, kit.alpha(main, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(beam)
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(cx - r * 0.34, foot),
                    QPointF(cx + r * 0.34, foot),
                    QPointF(cx + wide * 1.08, foot - tall * 1.05),
                    QPointF(cx - wide * 1.08, foot - tall * 1.05),
                ]
            )
        )
    # The table.
    edge = mark if muted else main
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(C.PANEL2))
    light.ring(p, cx, foot, wide, wide * FLAT)
    for size, a, width in ((1.0, 235, 2.4), (0.90, 90, 1.0), (0.37, 220, 1.8)):
        light.pen(p, edge, a, width)
        light.ring(p, cx, foot, wide * size, wide * size * FLAT)
    light.pen(p, edge, 130, 1.2, True)
    p.drawLines(
        [
            QLineF(
                cx + math.cos(w) * wide * 0.92, foot + math.sin(w) * wide * 0.92 * FLAT,
                cx + math.cos(w) * wide * 0.98, foot + math.sin(w) * wide * 0.98 * FLAT,
            )
            for w in (i / 60 * math.tau for i in range(60))
        ]
    )
    if muted:
        # The figure has sunk into the table; only its trace lies there.
        for k in range(4):
            size = wide * (0.72 - 0.09 * k)
            light.pen(p, mark, 200 - 38 * k, 1.8)
            light.ring(p, cx, foot, size, size * FLAT)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mark)
        light.ring(p, cx, foot, r * 0.16, r * 0.16 * FLAT)
        return

    base, top = foot - r * 0.10, foot - tall
    if state == "thinking":
        # Two strands wind round each other; steps join them.
        strands, steps = ([], []), []
        count = 61
        for i in range(count):
            h = i / (count - 1)
            w = h * math.tau * 1.55 + t * 1.8
            y = base + (top - base) * h
            size = wide * 0.52
            pair = []
            for k in (0, 1):
                a = w + k * math.pi
                pair.append(
                    (QPointF(cx + math.cos(a) * size + lean * h,
                             y + math.sin(a) * size * FLAT), math.sin(a))
                )
                strands[k].append(pair[-1])
            if i % 3 == 0:
                steps.append(QLineF(pair[0][0], pair[1][0]))
        light.pen(p, main, 150, 1.3)
        p.drawLines(steps)
        for k, strand in enumerate(strands):
            front, back = [], []
            for a, b in zip(strand, strand[1:]):
                (front if a[1] + b[1] > 0 else back).append(QLineF(a[0], b[0]))
            color = mark if k == 0 else C.WHITE
            light.pen(p, color, 110, 2.0)
            p.drawLines(back)
            light.pen(p, color, 255, 4.2)
            p.drawLines(front)
        return

    tint = mark if state in ("listening", "speaking") else main
    accent = {"listening": {RINGS - 1, RINGS - 2}, "idle": {RINGS // 2}}.get(state, ())
    outline = ([], [])
    for i in range(RINGS):
        h = i / (RINGS - 1)
        size = wide * max(0.02, _round(state, h, amp, t))
        y = base + (top - base) * h
        x = cx + lean * h
        for k, side in enumerate((-1, 1)):
            outline[k].append(QPointF(x + side * size, y))
        loud = state == "speaking" and size > wide * 0.52
        chosen = i in accent or loud
        color = tint if chosen else main
        light.pen(p, color, 130 if chosen else 60, 1.0)
        light.arc(p, x, y, size, 0, 180, size * FLAT)
        light.pen(p, color, 255 if chosen else 185, 3.0 if chosen else 1.4)
        light.arc(p, x, y, size, 180, 180, size * FLAT)
    light.pen(p, main, 90, 1.0)
    for run in outline:
        light.line(p, run)
    if state == "listening":
        # What the dish gathers.
        y = top - r * (0.02 + 0.10 * amp) + r * 0.03
        light.glow(p, cx + lean, y, r * 0.26, mark, 190)
        light.pen(p, C.WHITE, 255, r * 0.075)
        p.drawPoint(QPointF(cx + lean, y))
