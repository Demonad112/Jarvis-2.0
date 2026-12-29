"""1. Mind: golden filaments that rearrange themselves with every thought."""

import math
import random

import _kit as kit
import _light as light
from PyQt6.QtCore import QLineF, QPointF

from gui.themes.tokens import C

DARK = (
    "#0b0704 #120c07 #1f150c #2c1e11 #37271a #453121 #6b4d2e #8c683f "
    "#ffb454 #a3722f #3a2510 #f7e6cf #cfb08a #ab8e6c #fff6e6"
)
LIGHT = (
    "#f3ece2 #fcf9f4 #f5eee3 #eadfce #dccdb7 #cebda3 #b19a7a #94795a "
    "#8a5200 #a9783a #f3e0c2 #33210d #5e4526 #705535 #1f1204"
)


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 14, 9)
    kit.canvas(HudCanvas, light.label(["Segoe UI Variable Display"], 17), 18)


def _filaments():
    """Pieces of circles at every tilt: shell, tilt, turn, start, length."""
    dice = random.Random(3)
    return [
        (
            0.50 + 0.50 * dice.random() ** 0.6,
            math.acos(dice.uniform(-1, 1)),
            dice.uniform(0, math.tau),
            dice.uniform(0, math.tau),
            dice.uniform(0.6, 2.2),
            dice.uniform(0, math.pi),
        )
        for _ in range(120)
    ]


FILAMENTS = _filaments()


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    mark = kit.mark(hud)
    muted = state == "muted"
    main = mark if muted else C.PRI
    R = r * (0.40 if muted else 0.66)
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), r * 0.85
    spin = 0 if muted else hud._orb_rot * 0.5 + hud._pointer_tilt_x

    light.glow(p, cx, cy, R * 1.25, main, 50 if muted else 95)
    groups = ([], [], [], [])
    for n, (shell, tilt, turn, start, long, roll) in enumerate(FILAMENTS):
        if muted and n % 3:
            continue
        if state == "thinking" and n % 5:
            # The thought gathers in three planes and closes into whole rings.
            plane = n % 3
            tilt = 1.18 + 0.05 * ((n * 7) % 5 - 2)
            turn = plane * math.pi / 3 * 2 + 0.03 * (n % 4)
            shell = 0.80 + 0.24 * ((n * 5) % 7) / 6
            start += t * (1.2 if plane else -1.0)
            long *= 1.35
        st, ct = math.sin(tilt), math.cos(tilt)
        ca, sa = math.cos(turn + spin), math.sin(turn + spin)
        cr, sr = math.cos(roll), math.sin(roll)
        steps = 4 + int(long * 5)
        last = None
        for i in range(steps + 1):
            w = start + long * i / steps
            x, y = math.cos(w) * shell, math.sin(w) * shell
            y, z = y * ct, y * st
            if state == "thinking" and n % 5:
                # Rings that share the middle, seen from the front.
                x, y = x * ca - y * sa, x * sa + y * ca
            else:
                x, y = x * cr - y * sr, x * sr + y * cr
                x, z = x * ca + z * sa, -x * sa + z * ca
            q = QPointF(cx + x * R, cy + y * R)
            if last is not None:
                near = 0 if z < -0.3 else 1 if z < 0.25 else 2
                if n % 9 == 0 and near == 2:
                    near = 3
                groups[near].append(QLineF(last, q))
            last = q
    for lines, color, a, width in (
        (groups[0], main, 55, 0.8),
        (groups[1], main, 125, 1.0),
        (groups[2], main, 215, 1.4),
        (groups[3], main if muted else C.WHITE, 255, 2.0),
    ):
        light.pen(p, color, a * (0.7 if muted else 1), width)
        p.drawLines(lines)

    if not muted:
        light.glow(p, cx, cy, R * (0.34 + 0.12 * amp), C.WHITE, 235)
    if state == "listening":
        # Everything points inwards: the room is heard.
        lines, loud = [], []
        for i in range(120):
            w = i * 3
            reach = 0.05 + (0.04 + 0.22 * amp) * abs(math.sin(i * 0.37 + t * 3)) ** 2
            inner, outer = R * 1.17, R * (1.19 + reach)
            q = QLineF(light.at(cx, cy, inner, w), light.at(cx, cy, outer, w))
            (loud if i % 5 == 0 else lines).append(q)
        light.pen(p, mark, 130, 1.3, True)
        p.drawLines(lines)
        light.pen(p, mark, 255, 2.0, True)
        p.drawLines(loud)
    elif state == "thinking":
        for k in range(3):
            w = t * (1.6 + 0.2 * k) + k * 2.1
            turn = k * math.pi / 3 * 2 + spin
            x, y = math.cos(w), math.sin(w) * math.cos(1.18)
            q = QPointF(
                cx + (x * math.cos(turn) - y * math.sin(turn)) * R * 1.05,
                cy + (x * math.sin(turn) + y * math.cos(turn)) * R * 1.05,
            )
            light.pen(p, mark, 255, 11)
            p.drawPoint(q)
    elif state == "speaking":
        # A corona: the voice leaves in every direction.
        soft, hard = [], []
        for i in range(144):
            w = i * 2.5
            wave = abs(math.sin(i * 0.21 + t * 4) * math.sin(i * 0.083 - t * 2.3))
            far = R * (1.10 + 0.05 + (0.08 + 0.42 * amp) * wave)
            q = QLineF(light.at(cx, cy, R * 1.08, w), light.at(cx, cy, far, w))
            (hard if wave > 0.45 else soft).append(q)
        light.pen(p, mark, 150, 1.6, True)
        p.drawLines(soft)
        light.pen(p, mark, 255, 2.6, True)
        p.drawLines(hard)
    elif muted:
        light.pen(p, mark, 230, 3, True)
        for start in (20, 200):
            light.arc(p, cx, cy, r * 0.62, start, 140)
