"""The centrepiece of the Graphite look: a shell of glass round a core of light.

The numbers come from ``SPHERE``, ``P.draw``, ``P.arcs`` and the sound bars in
design/graphite/components/bundle.js. Painting is on the processor, up to 30
times a second, hence two rules: whatever stands still is one prepared picture,
and light is a prepared spot, never a blur.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import NamedTuple

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

from gui.components.ground import paint_ground
from gui.themes.tokens import C
from gui.themes.typography import ui_font

# Where a still picture is well composed; the clocks start here.
START_TIME, START_TURN = 2.4, 0.31
STATES = ("listening", "thinking", "speaking", "muted", "resting")

_FOOT = 206.6  # name, state, sound bars and the line below, with their gaps
_ORBITS = (
    # degrees, width, height, colour, start of the satellite in degrees
    (-9, 1.34, 0.40, "wire", 158),
    (-52, 1.24, 0.60, "wire", 24),
    (40, 1.20, 0.52, "amber", 312),
)
_TRAIL = 48  # pieces of an orbit, brightest just behind the satellite
_GLOW_SIZES = 6
_CORE_LEVELS = 8


class Palette(NamedTuple):
    """The colours of the centrepiece, as hex values."""

    bg: str
    grid: str
    panel: str
    panel3: str
    border_b: str
    pri: str
    pri_dim: str
    pri_gho: str
    warm: str
    warm_dim: str
    warm_gho: str
    wire: str
    amber: str
    white: str
    text: str
    text_med: str
    muted_c: str
    accent_text: str
    warm_text: str
    muted_c_text: str

    @classmethod
    def current(cls) -> Palette:
        """The colours the window uses now."""
        return cls(*(getattr(C, name.upper()) for name in cls._fields))

    @property
    def light(self) -> bool:
        return QColor(self.bg).red() > 128


def _geodesic(n: int) -> tuple[list, list]:
    """Split each face of an icosahedron n by n and push the points outwards."""
    g = (1 + math.sqrt(5)) / 2
    corners = (
        (-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0),
        (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g),
        (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1),
    )  # fmt: skip
    faces = (
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    )  # fmt: skip
    points: list[tuple[float, float, float]] = []
    seen: dict[tuple, int] = {}
    edges: set[tuple[int, int]] = set()

    def add(point) -> int:
        length = math.hypot(*point)
        point = tuple(value / length for value in point)
        key = tuple(round(value * 10_000) for value in point)
        if key not in seen:
            seen[key] = len(points)
            points.append(point)
        return seen[key]

    for face in faces:
        a, b, c = (corners[index] for index in face)
        rows = [
            [
                add([a[d] * (n - i - j) + b[d] * i + c[d] * j for d in range(3)])
                for j in range(n - i + 1)
            ]
            for i in range(n + 1)
        ]
        for i in range(n):
            for j in range(n - i):
                triangle = rows[i][j], rows[i + 1][j], rows[i][j + 1]
                for k in range(3):
                    edges.add(tuple(sorted((triangle[k], triangle[k - 1]))))
    return points, sorted(edges)


def _noise(index: int, factor: float) -> float:
    value = math.sin(index * factor + 1.7) * 43758.5453
    return value - math.floor(value)


SHELL = _geodesic(4)  # 162 nodes, 480 wires
INNER = _geodesic(3)  # 92 nodes, 270 wires
_DUST = tuple(
    (
        _noise(i, 12.99) * math.tau,
        1.04 + _noise(i, 78.23) * 0.5,
        0.7 + _noise(i, 31.7) * 1.1,
        _noise(i, 5.13),
    )
    for i in range(34)
)


def _colour(value: str, alpha: float = 1.0) -> QColor:
    colour = QColor(value)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


def _project(points, cx, cy, radius, turn, tip) -> list[tuple[float, float, float]]:
    a, b, c, d = math.cos(turn), math.sin(turn), math.cos(tip), math.sin(tip)
    shown = []
    for x, y, z in points:
        side, depth = x * a + z * b, z * a - x * b
        up, near = y * c - depth * d, y * d + depth * c
        size = radius * 4.2 / (4.2 - near)
        shown.append((cx + side * size, cy + up * size, near))
    return shown


def _wires(points, edges, *limits: float) -> list[list[QLineF]]:
    """Sort the wires by depth into the bands between the limits."""
    bands: list[list[QLineF]] = [[] for _ in range(len(limits) + 1)]
    for i, j in edges:
        a, b = points[i], points[j]
        depth = (a[2] + b[2]) / 2
        band = sum(depth >= limit for limit in limits)
        bands[band].append(QLineF(a[0], a[1], b[0], b[1]))
    return bands


class Centrepiece:
    """Paints the sphere with its name, state, sound and the line below."""

    def __init__(self) -> None:
        self._still: QPixmap | None = None
        self._still_key: tuple = ()
        self._lights: dict[tuple, QPixmap] = {}
        self._lights_key: tuple = ()
        self.pictures_made = 0  # for the test that a frame prepares nothing new

    @staticmethod
    def place(width: float, height: float) -> tuple[float, float, float]:
        """Centre and radius of the shell. All of it stays inside 1.5 radii."""
        room = height - _FOOT
        radius = max(40.0, min(room / 2.72, width / 4.1))
        return width / 2, room / 2 + radius * 0.02, radius

    def paint(
        self,
        p: QPainter,
        width: int,
        height: int,
        palette: Palette,
        state: str,
        *,
        level: float = 0.0,
        time: float = START_TIME,
        turn: float = START_TURN,
        tilt: tuple[float, float] = (0.0, 0.0),
        name: str = "JARVIS",
        word: str = "",
        hint: str = "",
        window_width: float = 0.0,
        origin: tuple[float, float] = (0.0, 0.0),
        orb: Callable[..., None] | None = None,
    ) -> None:
        """``orb(p, cx, cy, width, height)`` paints another centrepiece in place of
        the sphere, its arcs and its light; name, state and sound stay the same."""
        # A widget that is rendered into a picture still reports its own ratio,
        # so ask the painter how many pixels one unit has.
        scale = max(0.5, p.deviceTransform().m11())
        cx, cy, r = self.place(width, height)
        key = (
            width, height, scale, palette, state, name, word, hint,
            window_width or width, origin, orb is None,
        )  # fmt: skip
        if key != self._still_key or self._still is None:
            self._still = self._make_still(*key)
            self._still_key = key
        if self._lights_key != (palette, r, scale):
            self._lights.clear()
            self._lights_key = (palette, r, scale)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(0, 0, self._still)
        level = 0.0 if state == "muted" else max(0.0, min(1.0, level))
        if orb is None:
            self._sphere(
                p, cx, cy, r, palette, state, level, time, turn, tilt, scale
            )
        else:
            p.save()
            orb(p, cx, (height - _FOOT) / 2, width, max(80.0, height - _FOOT))
            p.restore()
        self._bars(p, width, height, palette, state, level, time)

    # ── what stands still ──────────────────────────────────────────────────
    def _picture(self, width: float, height: float, scale: float) -> QPixmap:
        self.pictures_made += 1
        picture = QPixmap(math.ceil(width * scale), math.ceil(height * scale))
        picture.setDevicePixelRatio(scale)
        return picture

    def _make_still(
        self, width, height, scale, palette, state, name, word, hint, window, origin,
        sphere,
    ) -> QPixmap:  # fmt: skip
        cx, cy, r = self.place(width, height)
        picture = self._picture(width, height, scale)
        picture.fill(QColor(palette.bg))
        p = QPainter(picture)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_ground(
            p,
            QRectF(0, 0, width, height),
            QColor(palette.bg),
            QColor(palette.grid),
            window,
            origin,
        )
        if sphere:
            self._arcs(p, cx, cy, r, palette, width / 2 - 6)
        if sphere and state != "muted":
            strength = 0.14 if palette.light else 0.34
            if state == "resting":
                strength *= 0.5
            self._spot(p, cx, cy, r * 1.5, palette.pri, strength)
        self._foot(p, width, height, palette, state, name, word, hint)
        p.end()
        return picture

    @staticmethod
    def _spot(p: QPainter, x, y, size, colour: str, alpha: float) -> None:
        light = QRadialGradient(x, y, size)
        light.setColorAt(0, _colour(colour, alpha))
        light.setColorAt(0.35, _colour(colour, alpha * 0.32))
        light.setColorAt(1, _colour(colour, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(light)
        p.drawEllipse(QPointF(x, y), size, size)
        p.setBrush(Qt.BrushStyle.NoBrush)

    @staticmethod
    def _arcs(p: QPainter, cx, cy, r, palette: Palette, room: float) -> None:
        """The two graduated arcs that frame the sphere."""

        def pen(alpha: float, width: float) -> None:
            line = QPen(_colour(palette.border_b, alpha), width)
            line.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(line)

        def ray(degrees: float, start: float, end: float) -> None:
            x, y = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            p.drawLine(
                QPointF(cx + x * r * start, cy + y * r * start),
                QPointF(cx + x * r * end, cy + y * r * end),
            )

        for side in (0, 180):
            for size, half, alpha in ((1.74, 44, 0.95), (1.86, 31, 0.7)):
                pen(alpha, 1.2)
                box = QRectF(cx - r * size, cy - r * size, 2 * r * size, 2 * r * size)
                p.drawArc(box, (side - half) * 16, 2 * half * 16)
            for i in range(69):
                long = i % 8 == 2
                pen(1 if long else 0.7, 1.2 if long else 1)
                ray(side - 43 + i * 1.25, 1.665, 1.665 - (0.075 if long else 0.026))
            pen(0.8, 1.2)
            for end in (-31, 31):
                ray(side + end, 1.86, 1.79)
            way = 1 if side == 0 else -1
            p.drawLine(
                QPointF(cx + way * r * 1.86, cy),
                QPointF(cx + way * max(r * 1.86, min(r * 2.02, room)), cy),
            )

    @staticmethod
    def _foot(p, width, height, palette: Palette, state, name, word, hint) -> None:
        cx = width / 2
        # The name, tracked wide; the gap after the last letter does not count.
        size, gap = 44, 13.0
        while True:
            font = ui_font(size, QFont.Weight.DemiBold)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, gap)
            wide = QFontMetricsF(font).horizontalAdvance(name) - gap
            if wide <= width - 32 or size <= 14:
                break
            size, gap = size - 2, gap * (size - 2) / size
        p.setFont(font)
        p.setPen(QColor(palette.text))
        p.drawText(
            QRectF(cx - wide / 2, height - _FOOT, wide + gap + 4, 48.4),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            name,
        )

        ink, edge, fill, mark = {
            "listening": (
                palette.warm_text, palette.warm_dim, palette.warm_gho, palette.warm,
            ),
            "speaking": (palette.white, palette.white, palette.panel3, palette.white),
            "muted": (
                palette.muted_c_text, palette.muted_c, palette.panel, palette.muted_c,
            ),
        }.get(
            state,
            (palette.accent_text, palette.pri_dim, palette.pri_gho, palette.pri),
        )  # fmt: skip
        if word:
            font = ui_font(14, QFont.Weight.DemiBold)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.3)
            wide = QFontMetricsF(font).horizontalAdvance(word) + 42
            chip = QRectF(cx - wide / 2, height - 142.2, wide, 30)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if state not in ("muted", "resting"):
                for step in range(14):  # a soft light round it, drawn once
                    p.setPen(QPen(_colour(edge, 0.19 * (1 - step / 14) ** 2), 1.4))
                    away = step + 0.5
                    p.drawRoundedRect(
                        chip.adjusted(-away, -away, away, away), 15 + away, 15 + away
                    )
            p.setPen(QPen(QColor(edge), 1))
            p.setBrush(QColor(fill))
            p.drawRoundedRect(chip.adjusted(0.5, 0.5, -0.5, -0.5), 14.5, 14.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(mark))
            p.drawEllipse(QPointF(chip.left() + 16, chip.center().y()), 5, 5)
            p.setPen(QColor(ink))
            p.setFont(font)
            p.drawText(
                chip.adjusted(29, 0, 0, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                word,
            )
        if hint:
            size = 13
            while size > 10 and (
                QFontMetricsF(ui_font(size)).horizontalAdvance(hint) > width - 8
            ):
                size -= 1
            p.setFont(ui_font(size))
            p.setPen(QColor(palette.text_med))
            p.drawText(
                QRectF(4, height - 28.2, width - 8, 18.2),
                Qt.AlignmentFlag.AlignCenter,
                QFontMetricsF(p.font()).elidedText(
                    hint, Qt.TextElideMode.ElideRight, width - 8
                ),
            )

    # ── light, prepared once ───────────────────────────────────────────────
    def _light(self, p, x, y, size, colour: str, alpha: float, scale: float) -> None:
        key = (colour, round(size * 4), alpha)
        picture = self._lights.get(key)
        if picture is None:
            picture = self._picture(2 * size, 2 * size, scale)
            picture.fill(Qt.GlobalColor.transparent)
            inner = QPainter(picture)
            inner.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._spot(inner, size, size, size, colour, alpha)
            inner.end()
            self._lights[key] = picture
        p.drawPixmap(QPointF(x - size, y - size), picture)

    def _core(self, p, cx, cy, r, palette: Palette, state, level, scale) -> None:
        step = round(level * _CORE_LEVELS)
        key = ("core", state, step)
        amp = step / _CORE_LEVELS
        speaking = state == "speaking"
        size = r * (0.7 + 0.2 * amp if speaking else 0.62 + 0.12 * amp)
        picture = self._lights.get(key)
        if picture is None:
            picture = self._picture(2 * size, 2 * size, scale)
            picture.fill(Qt.GlobalColor.transparent)
            paper = "#ffffff" if palette.light else "#fffdf8"
            colour = palette.pri if state in ("thinking", "resting") else palette.warm
            faint = 0.42 if state == "resting" else 1.0
            hot = 0.16 if speaking else 0.06
            light = QRadialGradient(size, size, size)
            light.setColorAt(0, _colour(paper, faint))
            light.setColorAt(hot, _colour(paper, 0.96 * faint))
            light.setColorAt(hot + 0.13, _colour(colour, 0.82 * faint))
            light.setColorAt(0.5, _colour(colour, 0.27 * faint))
            light.setColorAt(1, _colour(colour, 0))
            inner = QPainter(picture)
            inner.setRenderHint(QPainter.RenderHint.Antialiasing)
            inner.setPen(Qt.PenStyle.NoPen)
            inner.setBrush(light)
            inner.drawEllipse(QPointF(size, size), size, size)
            inner.end()
            self._lights[key] = picture
        p.drawPixmap(QPointF(cx - size, cy - size), picture)

    # ── what moves ─────────────────────────────────────────────────────────
    def _sphere(
        self, p, cx, cy, r, palette, state, amp, time, turn, tilt, scale
    ) -> None:
        muted, thinking = state == "muted", state == "thinking"
        speaking, resting = state == "speaking", state == "resting"
        wire = palette.muted_c if muted else palette.white if speaking else palette.wire
        dim = 0.55 if muted else 0.75 if resting else 1.0
        size = r * (0.9 if muted else 0.93 if thinking or resting else 1 + 0.03 * amp)
        tip, turn = 0.22 + tilt[1], turn + tilt[0]

        def lines(items: list[QLineF], width: float, alpha: float) -> None:
            pen = QPen(_colour(wire, alpha * dim), width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawLines(items)

        def dots(points: list[QPointF], radius: float, colour: QColor) -> None:
            pen = QPen(colour, 2 * radius)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPoints(QPolygonF(points))

        p.setBrush(Qt.BrushStyle.NoBrush)
        if state == "listening":
            self._orbits(p, cx, cy, r, palette, time, scale, dots)

        # The back of the shell, the light, the inner shell, the front.
        shell = _project(SHELL[0], cx, cy, size, turn, tip)
        inner = _project(INNER[0], cx, cy, size * 0.55, -turn * 1.4, -tip)
        far, behind, front, near = _wires(shell, SHELL[1], -0.35, 0.05, 0.55)
        inner_back, inner_front = _wires(inner, INNER[1], 0.0)

        thin = max(0.6, r * 0.005)
        lines(far, thin, 0.13)
        lines(behind, thin, 0.24)
        dots(
            [QPointF(x, y) for x, y, z in shell if z < -0.05],
            max(0.9, r * 0.0085),
            _colour(wire, 0.32 * dim),
        )
        if not muted:
            self._core(p, cx, cy, r, palette, state, amp, scale)
        thin = max(0.5, r * 0.0036)
        lines(inner_back, thin, 0.12)
        lines(inner_front, thin, 0.6 if thinking else 0.42)
        dots(
            [QPointF(x, y) for x, y, z in inner if z > 0],
            max(0.8, r * 0.0065),
            _colour(wire, 0.55 * dim),
        )
        thick = max(0.8, r * 0.0068)
        lines(front, thick, 0.6 + 0.2 * amp)
        lines(near, thick, 0.82 + 0.18 * amp)

        groups: list[list[QPointF]] = [[] for _ in range(_GLOW_SIZES)]
        for x, y, z in shell:
            if z >= -0.05:
                step = round((min(1.0, z) + 0.05) / 1.05 * (_GLOW_SIZES - 1))
                groups[step].append(QPointF(x, y))
        ink = _colour(
            wire if muted or palette.light else palette.white,
            0.95 * (0.75 if muted or resting else 1),
        )
        for step, group in enumerate(groups):
            depth = step / (_GLOW_SIZES - 1) * 1.05 - 0.05
            radius = max(1.3, r * (0.0115 + 0.009 * depth))
            if not muted and not resting:
                for point in group:
                    self._light(
                        p, point.x(), point.y(), radius * 5, palette.pri, 0.62, scale
                    )
            if group:
                dots(group, radius, ink)

        self._ring(p, cx, cy, r, palette, state, amp, time, scale, dots)

    def _orbits(self, p, cx, cy, r, palette, time, scale, dots) -> None:
        for degrees, wide, high, name, start in _ORBITS:
            colour = getattr(palette, name)
            head = time * 0.22 + math.radians(start)
            cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))

            def at(angle: float) -> QPointF:
                x, y = math.cos(angle) * r * wide, math.sin(angle) * r * high
                return QPointF(cx + x * cos - y * sin, cy + x * sin + y * cos)

            piece = math.tau / _TRAIL
            path = [at(head - i * piece / 2) for i in range(2 * _TRAIL + 1)]
            for i in range(_TRAIL):
                alpha = 0.1 + 0.55 * (1 - i / _TRAIL) ** 1.6
                pen = QPen(_colour(colour, alpha), 1)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawPolyline(QPolygonF(path[2 * i : 2 * i + 3]))
            self._light(p, path[0].x(), path[0].y(), r * 0.075, colour, 0.75, scale)
            ink = colour if palette.light else palette.white
            dots([path[0]], max(1.6, r * 0.013), QColor(ink))
        for angle, away, size, kind in _DUST:
            angle += time * 0.02 * (kind - 0.5)
            colour = palette.warm if kind > 0.72 else palette.wire
            place = QPointF(
                cx + math.cos(angle) * away * r, cy + math.sin(angle) * away * r * 0.86
            )
            dots([place], size * 0.8, _colour(colour, 0.25 + 0.5 * kind))

    def _ring(self, p, cx, cy, r, palette, state, amp, time, scale, dots) -> None:
        """Says which state it is by its shape, also in a still picture."""
        ring = r * 1.2
        box = QRectF(cx - ring, cy - ring, 2 * ring, 2 * ring)
        if state == "muted":
            pen = QPen(_colour(palette.muted_c, 0.75), 1.6)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setDashPattern([11 / 1.6, 10 / 1.6])
            p.setPen(pen)
            p.drawEllipse(box)
            pen = QPen(QColor(palette.muted_c), max(3.0, r * 0.026))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(cx - r * 0.34, cy), QPointF(cx + r * 0.34, cy))
        elif state == "thinking":
            p.setPen(QPen(_colour(palette.pri, 0.3), 1))
            p.drawEllipse(box)
            for i in range(3):
                start = time * 1.2 + i * math.tau / 3
                end = start + math.radians(46)
                pen = QPen(_colour(palette.pri, 0.95), max(2.2, r * 0.018))
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawArc(box, round(-math.degrees(end) * 16) % 5760, 46 * 16)
                x, y = cx + math.cos(end) * ring, cy + math.sin(end) * ring
                self._light(p, x, y, r * 0.09, palette.pri, 0.8, scale)
                dots([QPointF(x, y)], max(2.4, r * 0.02), QColor(palette.white))
        elif state == "speaking":
            ticks: tuple[list[QLineF], list[QLineF]] = ([], [])
            for i in range(72):
                a = i / 72 * math.tau
                wave = abs(math.sin(a * 3 + time * 3.4) * math.cos(a * 5 - time * 2))
                end = ring + r * (0.025 + (0.04 + 0.12 * amp) * wave)
                x, y = math.cos(a), math.sin(a)
                ticks[i % 2].append(
                    QLineF(cx + x * ring, cy + y * ring, cx + x * end, cy + y * end)
                )
            for colour, group in zip((palette.white, palette.warm), ticks):
                pen = QPen(_colour(colour, 0.9), max(1.6, r * 0.013))
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawLines(group)

    @staticmethod
    def _bars(p, width, height, palette: Palette, state, amp, time) -> None:
        """The real sound level, mirrored on a middle line."""
        room, half, step = min(470.0, width - 32.0), 30.0, 5
        count = int(room // step) | 1
        middle, y, left = (count - 1) / 2, height - 68.2, width / 2
        muted = state == "muted"
        above, below = {
            "muted": (palette.muted_c, palette.muted_c),
            "thinking": (palette.pri, palette.pri_dim),
            "speaking": (palette.wire, palette.white),
            "resting": (palette.border_b, palette.border_b),
        }.get(state, (palette.wire, palette.amber))
        for i in range(count):
            away = abs(i - middle) / middle
            length = 1.2
            if muted:
                alpha = 0.9 if away < 0.86 else 0.3
            else:
                alpha = max(0.16, 1 - away**2.2)
                if away < 0.86:
                    hump = abs(math.sin((away * 2.15 + 0.06) * math.pi)) ** 1.5
                    hump = max(0.05, hump * (1 - away * 0.55))
                    grain = 0.62 + 0.38 * math.sin(i * 2.4 + time * 5)
                    length = max(1.4, (half - 1) * min(1, amp * 1.35) * hump * grain)
            x = left + (i - middle) * step - 1.4
            p.fillRect(QRectF(x, y - length, 2.8, length), _colour(above, alpha))
            p.fillRect(QRectF(x, y, 2.8, length), _colour(below, alpha))
