"""5. Face: somebody is there. A head drawn only with lines of light."""

import math

import _kit as kit
import _light as light
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPolygonF

from gui.themes.tokens import C

DARK = (
    "#0a0a0d #101015 #1b1b22 #272730 #2f2f3a #3b3b48 #5b5b6d #7a7a8f "
    "#c9d6ff #7d8ab8 #2a3050 #ececf4 #b9b9c9 #9696a8 #ffffff"
)
LIGHT = (
    "#e6e6ec #f7f7fa #ececf1 #dddde5 #cdcdd8 #bcbcc9 #9797a8 #777789 "
    "#3a4a8c #6a78ad #dbe0f5 #1c1c26 #474755 #575766 #0a0a12"
)
ROWS, STEPS = 40, 44
EYE = -0.13
MOUTH = 0.50


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 10, 6)
    kit.canvas(HudCanvas, light.label(["Segoe UI Variable Display"], 17), 14)


def _bump(x, middle, wide):
    return math.exp(-(((x - middle) / wide) ** 2))


def _width(v):
    """Half of the head at this height: a round skull and a narrow jaw."""
    if v < -0.15:
        return 0.70 * math.sqrt(max(0.0, 1 - ((v + 0.15) / 0.87) ** 2))
    s = (v + 0.15) / 1.15
    return 0.70 * (1 - 0.10 * s - 0.40 * s**2.6) * math.sqrt(max(0, 1 - s**7))


def _head():
    """x, y and depth of every point, once and for all."""
    rows = []
    for i in range(ROWS):
        v = -0.985 + 1.955 * i / (ROWS - 1)
        half = _width(v)
        row = []
        for k in range(STEPS + 1):
            u = k / STEPS * 2 - 1
            x = u * half
            deep = 0.62 * math.sqrt(max(0, 1 - u * u)) * min(1, half / 0.45)
            # Nose, brow, eyes, cheeks, lips and chin.
            deep += 0.34 * _bump(x, 0, 0.075 + 0.05 * max(0, v)) * (
                _bump(v, 0.17, 0.17) + 0.45 * _bump(v, -0.06, 0.14)
            )
            deep += 0.10 * _bump(v, -0.30, 0.09) * _bump(abs(x), 0.26, 0.20)
            deep -= 0.25 * _bump(v, EYE, 0.095) * _bump(abs(x), 0.27, 0.13)
            deep += 0.08 * _bump(v, 0.12, 0.13) * _bump(abs(x), 0.42, 0.12)
            deep += 0.12 * _bump(v, MOUTH, 0.07) * _bump(x, 0, 0.17)
            deep += 0.13 * _bump(v, 0.80, 0.10) * _bump(x, 0, 0.15)
            row.append((x, v, deep))
        rows.append((v, row))
    return rows


HEAD = _head()


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    mark = kit.mark(hud)
    muted = state == "muted"
    main = QColor(C.WHITE)
    R = r * 0.93
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), r * 0.95
    turn = 0.0 if muted else hud._pointer_tilt_x * 0.9
    nod = 0.0 if muted else hud._pointer_tilt_y * 0.5
    middle = cy + R * 0.15

    def place(x, v, deep):
        return QPointF(
            cx + (x + (deep - 0.45) * turn) * R,
            middle + (v - deep * (0.30 + nod)) * R,
        )

    scan = -0.95 + 1.0 * ((t * 0.35) % 1.0)
    for i, (v, row) in enumerate(HEAD):
        color, a, width = main, 60 + 110 * (0.5 + 0.5 * math.cos((v - 0.05) * 2.2)), 1.25
        if muted:
            if i % 2:
                continue
            color, a, width = mark, 95, 1.1
        elif state == "thinking":
            near = _bump(v, scan, 0.16)
            if near > 0.35:
                color, a, width = mark, 110 + 145 * near, 1.2 + 1.8 * near
            else:
                a *= 0.62
        speech = _bump(v, MOUTH, 0.13) if state == "speaking" else 0.0
        if speech > 0.25:
            run = [
                place(
                    x,
                    v,
                    deep
                    + speech * (0.05 + 0.42 * amp) * _bump(x, 0, 0.20)
                    * math.sin(x * 30 + t * 9 + i * 0.5),
                )
                for x, _, deep in row
            ]
        else:
            run = [place(*q) for q in row]
        light.pen(p, color, a, width)
        light.line(p, run)
        if speech > 0.25:
            # Only the lips carry the colour; the cheeks stay part of the face.
            lips = [q for q, at in zip(run, row) if abs(at[0]) < 0.10 + 0.17 * speech]
            light.pen(p, mark, 110 + 145 * speech, 1.6 + 1.8 * speech)
            light.line(p, lips)

    # The eyes carry the attention.
    tall = {"listening": 0.052 + 0.02 * amp, "thinking": 0.026, "speaking": 0.040}.get(
        state, 0.030
    )
    lamp = mark if state != "idle" else QColor(C.PRI)
    for side in (-1, 1):
        deep = 0.40
        eye = [
            (0.145, 0.012), (0.20, -tall * 0.7), (0.29, -tall * 1.05),
            (0.385, -tall * 0.75 - 0.018), (0.415, -0.030),
            (0.36, tall * 0.55), (0.26, tall * 0.85), (0.19, tall * 0.6),
        ]
        if muted:
            light.pen(p, mark, 255, 3.6)
            light.line(
                p,
                [
                    place(side * x, EYE + 0.035 * math.sin((x - 0.15) / 0.26 * math.pi), deep)
                    for x in (0.15, 0.20, 0.25, 0.30, 0.35, 0.41)
                ],
            )
            continue
        q = place(side * 0.28, EYE, deep)
        light.glow(p, q.x(), q.y(), R * 0.20, lamp, 150)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(lamp)
        shape = QPolygonF([place(side * x, EYE + y, deep) for x, y in eye])
        p.drawPolygon(shape)
        if state in ("listening", "speaking"):
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(q, R * 0.030, R * tall * 0.62)

    if state == "listening":
        # Sound comes in at the ears.
        for k, a in ((0, 255), (1, 120)):
            light.pen(p, mark, a, 3 - k)
            far = R * (0.84 + 0.11 * k + 0.05 * amp)
            for way in (0, 180):
                light.arc(p, cx, cy - R * 0.02, far, way - 17, 34)
