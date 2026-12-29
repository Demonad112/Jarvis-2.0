"""2. Reactor: a machined core. Metal, coils and a light that can be shut."""

import math

import _kit as kit
import _light as light
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QConicalGradient, QPainterPath, QPen, QPolygonF, QRadialGradient

from gui.themes.tokens import C

DARK = (
    "#0c0d0f #15171a #202327 #2c3035 #33383e #40464d #5f676f #7e8790 "
    "#8fe3ff #4b97b3 #1c3a46 #e9edf0 #b5bdc4 #949da5 #ffffff"
)
LIGHT = (
    "#dfe2e5 #f0f2f4 #e4e7ea #d3d8dc #c4cad0 #b3bac1 #8f989f #707a82 "
    "#0b5a75 #44849a #cfe3ea #1c2226 #434c53 #525c64 #0a0e11"
)
COILS = 10


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 8, 5)
    kit.canvas(HudCanvas, light.label(["Bahnschrift"], 17), 10)


def _metal(cx, cy, turn=0):
    """Turned steel: light and shade alternate round the axis."""
    steel = QConicalGradient(cx, cy, 60 + turn)
    tones = (
        ("#f4f6f8", "#aab2ba", "#e3e7ea", "#8d969f")
        if kit.is_light()
        else ("#8a939c", "#30353b", "#6a727a", "#1f2327")
    )
    for i in range(8):
        steel.setColorAt(i / 8, QColor(tones[i % 4]))
    steel.setColorAt(1, QColor(tones[0]))
    return steel


def _block(cx, cy, inner, outer, middle, half):
    a, b = half, half * 0.80
    return QPolygonF(
        [
            light.at(cx, cy, outer, middle - a),
            light.at(cx, cy, outer * 1.012, middle),
            light.at(cx, cy, outer, middle + a),
            light.at(cx, cy, inner, middle + b),
            light.at(cx, cy, inner, middle - b),
        ]
    )


def _band(p, cx, cy, outer, inner, brush):
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), outer, outer)
    path.addEllipse(QPointF(cx, cy), inner, inner)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(brush)
    p.drawPath(path)


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    mark = kit.mark(hud)
    R = r * 0.97
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), R
    shine = QColor(C.PRI)
    well = QColor("#c9d0d5" if kit.is_light() else "#07090b")
    hot = QColor("#ffffff")

    # The housing.
    _band(p, cx, cy, R, R * 0.885, _metal(cx, cy))
    _band(p, cx, cy, R * 0.885, R * 0.10, well)
    light.pen(p, "#000000", 120, 1.2)
    light.ring(p, cx, cy, R * 0.885)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(well)
    for i in range(COILS):
        q = light.at(cx, cy, R * 0.942, 90 + i * 36)
        p.drawEllipse(q, R * 0.019, R * 0.019)

    # Ten coils. How they are lit is the state.
    head = (t * 7) % COILS
    for i in range(COILS):
        middle = 90 - (i + 0.5) * 36
        if state == "thinking":
            behind = (head - i) % COILS
            power, color = max(0.0, 1 - behind / 4), mark
        elif state == "speaking":
            beat = 0.5 + 0.5 * math.sin(t * 9 + i * 2.4)
            power, color = 0.25 + (0.25 + 0.75 * amp) * beat, mark
        elif state == "listening":
            power, color = 0.80 + 0.2 * amp, shine
        else:
            power, color = 0.0 if state == "muted" else 0.35, shine
        inner, outer = R * 0.585, R * 0.855
        p.setPen(QPen(kit.alpha(C.BORDER_B, 255), 1))
        p.setBrush(QColor(C.PANEL3))
        p.drawPolygon(_block(cx, cy, inner, outer, middle, 15.2))
        if power > 0.02:
            power = min(1.0, power)
            p.setPen(Qt.PenStyle.NoPen)
            if state == "speaking":
                # Each coil is filled from the middle outwards, like a meter.
                p.setBrush(kit.alpha(color, 245))
                far = inner + (outer - inner) * (0.12 + 0.80 * power)
                p.drawPolygon(_block(cx, cy, inner * 1.04, far, middle, 12.6))
            else:
                p.setBrush(kit.alpha(color, 235 * power))
                p.drawPolygon(
                    _block(cx, cy, inner * 1.04, outer * 0.965, middle, 12.6)
                )
        # The windings lie across the coil.
        light.pen(p, well, 230, max(1.5, R * 0.014), True)
        for k in (0.665, 0.725, 0.785):
            light.arc(p, cx, cy, R * k, middle - 15, 30)

    # The inner bearing and the chamber.
    _band(p, cx, cy, R * 0.545, R * 0.455, _metal(cx, cy, 40))
    chamber = R * 0.455
    if state == "muted":
        # Six blades have closed over the light.
        for k in range(6):
            a = 60 * k + 12
            blade = QPolygonF(
                [
                    light.at(cx, cy, chamber, a),
                    light.at(cx, cy, chamber * 1.02, a + 30),
                    light.at(cx, cy, chamber, a + 60),
                    light.at(cx, cy, chamber * 0.13, a + 105),
                    light.at(cx, cy, chamber * 0.13, a + 45),
                ]
            )
            p.setBrush(QColor(C.PANEL3 if k % 2 else C.PANEL2))
            p.setPen(QPen(kit.alpha(mark, 210), 1.6))
            p.drawPolygon(blade)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mark)
        p.drawPolygon(
            QPolygonF([light.at(cx, cy, chamber * 0.13, 60 * k + 57) for k in range(6)])
        )
        return
    color = shine if state in ("listening", "idle") else mark
    size = {"listening": 1.0, "speaking": 0.80 + 0.35 * amp, "thinking": 0.62}.get(
        state, 0.7
    )
    p.save()
    clip = QPainterPath()
    clip.addEllipse(QPointF(cx, cy), chamber, chamber)
    p.setClipPath(clip)
    fire = QRadialGradient(cx, cy, chamber * 1.02)
    reach = min(1.0, size)
    fire.setColorAt(0, hot)
    fire.setColorAt(0.26 * reach, hot)
    fire.setColorAt(0.58 * reach, color)
    fire.setColorAt(1, kit.alpha(color, 110 if state == "thinking" else 190))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fire)
    p.drawEllipse(QPointF(cx, cy), chamber, chamber)
    p.restore()
    # A three-armed spider holds the lens.
    for k in range(3):
        a = 90 + 120 * k + (t * 25 if state == "thinking" else 0)
        p.setPen(QPen(well, R * 0.030, cap=Qt.PenCapStyle.FlatCap))
        p.drawLine(light.at(cx, cy, R * 0.225, a), light.at(cx, cy, chamber, a))
    light.pen(p, well, 255, R * 0.030)
    light.ring(p, cx, cy, R * 0.225)
    if state == "listening":
        light.pen(p, mark, 255, 3.2)
        light.ring(p, cx, cy, R * 0.50)
