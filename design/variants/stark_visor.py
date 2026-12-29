"""3. Visor: you are inside the helmet and JARVIS is what you look through."""

import math

import _kit as kit
import _light as light
from PyQt6.QtCore import QLineF, QPointF, Qt
from PyQt6.QtGui import QColor, QPainterPath, QPen

from gui.themes.tokens import C

DARK = (
    "#04090c #071116 #0d1d25 #142b36 #183441 #20414f #37687c #4f879d "
    "#8be4ff #3e8aa3 #0f3442 #dff4fb #9cc3d1 #7ca2b0 #f5fdff"
)
LIGHT = (
    "#e4eef2 #f5fafc #e8f1f5 #d8e6ec #c6d8e0 #b4cad4 #8dabb8 #6c8e9c "
    "#07607c #3f8299 #cde6ee #0f2a35 #38545f #48646f #04161d"
)


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 6, 4)
    kit.canvas(HudCanvas, light.label(["Bahnschrift", "Segoe UI"], 17), 8)


def _corners(p, cx, cy, half, long, turn=0.0):
    """Four corners of a square, as a sight has them."""
    ca, sa = math.cos(turn), math.sin(turn)
    place = lambda x, y: QPointF(cx + x * ca - y * sa, cy + x * sa + y * ca)  # noqa: E731
    for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
        light.line(
            p,
            [
                place(sx * (half - long), sy * half),
                place(sx * half, sy * half),
                place(sx * half, sy * (half - long)),
            ],
        )


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    mark = kit.mark(hud)
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), r * 0.8
    muted = state == "muted"
    X = min(W / 2 - 16, r * 1.45)
    cx += hud._pointer_tilt_x * 14
    cy += hud._pointer_tilt_y * 14
    main = C.PRI

    if muted:
        # The plates have come down. One red line is left between them.
        for side in (-1, 1):
            plate = QPainterPath()
            edge, back = cy + side * r * 0.055, cy + side * r * 0.86
            plate.moveTo(cx - X, edge + side * r * 0.16)
            plate.lineTo(cx - X * 0.52, edge)
            plate.lineTo(cx + X * 0.52, edge)
            plate.lineTo(cx + X, edge + side * r * 0.16)
            plate.lineTo(cx + X * 0.86, back - side * r * 0.12)
            plate.quadTo(cx, back + side * r * 0.10, cx - X * 0.86, back - side * r * 0.12)
            plate.closeSubpath()
            p.setPen(QPen(kit.alpha(C.BORDER_B, 255), 1.4))
            p.setBrush(QColor(C.PANEL2 if side < 0 else C.PANEL3))
            p.drawPath(plate)
            light.pen(p, C.BORDER_B, 150, 1.2)
            for x in (0.30, 0.62):
                for flip in (-1, 1):
                    p.drawLine(
                        QPointF(cx + flip * X * x, edge + side * r * (0.02 + 0.13 * max(0, x - 0.52))),
                        QPointF(cx + flip * X * x * 0.9, back - side * r * 0.10),
                    )
        light.pen(p, mark, 255, 4)
        p.drawLine(QPointF(cx - X * 0.50, cy), QPointF(cx + X * 0.50, cy))
        return

    # The edge of sight: brow, chin and two scales, all bent as on a visor.
    light.pen(p, main, 210, 2.0)
    for side in (-1, 1):
        run = []
        for i in range(33):
            s = i / 16 - 1
            run.append(
                QPointF(cx + s * X * 0.80, cy + side * r * (0.93 - 0.15 * s * s))
            )
        light.line(p, run)
        for flip in (-1, 1):
            light.line(
                p,
                [
                    QPointF(cx + flip * X * 0.80, cy + side * r * 0.78),
                    QPointF(cx + flip * X * 0.92, cy + side * r * 0.62),
                ],
            )
    light.pen(p, main, 70, 1.0)
    for side in (-1, 1):
        light.line(
            p,
            [
                QPointF(
                    cx + (i / 16 - 1) * X * 0.74,
                    cy + side * r * (0.86 - 0.14 * (i / 16 - 1) ** 2),
                )
                for i in range(33)
            ],
        )
    # Both scales show the sound that is heard or made.
    count = 27
    lit = round(amp * count)
    for flip in (-1, 1):
        off, on = [], []
        for i in range(count):
            s = i / (count - 1) * 2 - 1
            x = cx + flip * X * (0.97 - 0.05 * s * s)
            long = r * (0.10 if i % 13 == 0 else 0.05)
            y = cy + s * r * 0.54
            (on if count - i <= lit else off).append(
                QLineF(x, y, x - flip * long, y)
            )
        light.pen(p, main, 150, 1.4, True)
        p.drawLines(off)
        light.pen(p, mark, 255, 3.0, True)
        p.drawLines(on)

    # The horizon. When JARVIS speaks it is his voice.
    if state == "speaking":
        for step, a, width in ((2, 70, 1.2), (1, 140, 1.6), (0, 255, 3.0)):
            run = []
            for i in range(121):
                s = i / 60 - 1
                hill = max(0.0, 1 - s * s) ** 1.6
                wave = math.sin(s * 17 - t * 7) * 0.7 + math.sin(s * 29 + t * 5) * 0.3
                y = wave * hill * r * (0.08 + 0.62 * amp) * (1 - 0.28 * step)
                run.append(QPointF(cx + s * X * 0.80, cy + y))
            light.pen(p, mark, a, width)
            light.line(p, run)
        return
    light.pen(p, main, 170, 1.5)
    for flip in (-1, 1):
        p.drawLine(
            QPointF(cx + flip * r * 0.66, cy), QPointF(cx + flip * X * 0.80, cy)
        )

    if state == "thinking":
        # It tries one frame after another round the same point.
        for k, (half, a) in enumerate(((0.62, 120), (0.42, 185), (0.24, 255))):
            light.pen(p, mark, a, 1.6 + 0.8 * k)
            _corners(p, cx, cy, r * half, r * half * 0.45, 0.16 * (2 - k) * (1 + t) )
        light.pen(p, mark, 255, 9)
        p.drawPoint(QPointF(cx, cy))
        return
    # Open and at rest: a round sight that widens with what it hears.
    color = mark if state == "listening" else main
    far = r * (0.42 + 0.12 * amp)
    light.pen(p, color, 255, 3.4, True)
    for start in (15, 105, 195, 285):
        light.arc(p, cx, cy, far, start, 60)
    light.pen(p, main, 190, 1.4)
    light.ring(p, cx, cy, r * 0.30)
    light.pen(p, main, 120, 1.2, True)
    p.drawLines(
        [
            QLineF(light.at(cx, cy, r * 0.32, i * 10), light.at(cx, cy, r * 0.355, i * 10))
            for i in range(36)
        ]
    )
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(cx, cy), r * 0.05, r * 0.05)
