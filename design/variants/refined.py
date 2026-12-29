"""a. Refined: today's globe with an even mesh, one light and nothing stray."""

import math

import _kit as kit
from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QFont, QFontMetricsF, QPen, QPolygonF, QRadialGradient

from gui.themes.tokens import C

DARK = (
    "#070b10 #0b1219 #121c26 #1a2734 #1d2b38 #243646 #3a5468 #4f7087 "
    "#5cc8e8 #2f7f99 #10293a #d3e3ec #9ab2c1 #7d97a7 #f1f8fc"
)
LIGHT = (
    "#eef2f5 #fbfcfd #f2f5f8 #e6ecf0 #d3dce3 #c4cfd8 #a5b4c0 #8799a7 "
    "#09677f #3b93aa #dceef4 #1c2a34 #435664 #566977 #0d1920"
)


def tokens(C):
    kit.set_tokens(C, DARK, LIGHT)


def setup(HudCanvas, styles):
    kit.corners(styles, 12, 8)
    kit.canvas(HudCanvas, label, 16)


def _mesh(n=4):
    """An even net: a twenty-sided body, every side cut into n * n triangles."""
    g = (1 + math.sqrt(5)) / 2
    corners = []
    for a in (-1, 1):
        for b in (-g, g):
            corners += [(a, b, 0), (0, a, b), (b, 0, a)]
    near = lambda a, b: abs(math.dist(a, b) - 2) < 0.01  # noqa: E731
    sides = [
        (i, j, k)
        for i in range(12)
        for j in range(i + 1, 12)
        for k in range(j + 1, 12)
        if near(corners[i], corners[j])
        and near(corners[j], corners[k])
        and near(corners[i], corners[k])
    ]
    points, index, edges = [], {}, set()

    def add(q):
        size = math.hypot(*q)
        q = tuple(v / size for v in q)
        key = tuple(round(v, 4) + 0.0 for v in q)
        if key not in index:
            index[key] = len(points)
            points.append(q)
        return index[key]

    for side in sides:
        a, b, c = (corners[i] for i in side)
        grid = {
            (i, j): add(
                [(a[m] * (n - i - j) + b[m] * i + c[m] * j) / n for m in range(3)]
            )
            for i in range(n + 1)
            for j in range(n + 1 - i)
        }
        for (i, j), here in grid.items():
            for step in ((1, 0), (0, 1), (1, -1)):
                there = grid.get((i + step[0], j + step[1]))
                if there is not None:
                    edges.add((min(here, there), max(here, there)))
    return points, sorted(edges)


POINTS, EDGES = _mesh()


def paint(hud, p, cx, cy, r, W=0.0, H=0.0):
    state, amp, t = kit.state(hud), kit.level(hud), hud._core_phase
    muted = state == "muted"
    main = kit.alpha(C.MUTED_C if muted else C.PRI, 255)
    mark = kit.mark(hud)
    R = r * 0.66
    hud._orb_hit_center, hud._orb_hit_radius = (cx, cy), R * 1.3

    # One light, up and to the left, gives the globe its volume.
    p.setPen(Qt.PenStyle.NoPen)
    body = QRadialGradient(cx - R * 0.3, cy - R * 0.36, R * 1.35)
    body.setColorAt(0, kit.alpha(main, 20 if muted else 58))
    body.setColorAt(0.75, kit.alpha(main, 8 if muted else 16))
    body.setColorAt(1, kit.alpha(main, 4))
    p.setBrush(body)
    p.drawEllipse(QPointF(cx, cy), R, R)

    ay = hud._orb_rot * 0.5 + hud._pointer_tilt_x
    ax = 0.32 + hud._pointer_tilt_y
    cya, sya, cxa, sxa = math.cos(ay), math.sin(ay), math.cos(ax), math.sin(ax)

    def place(x, y, z):
        x1, z1 = x * cya + z * sya, -x * sya + z * cya
        y1, z2 = y * cxa - z1 * sxa, y * sxa + z1 * cxa
        size = 3.6 / (3.6 - z2) * 0.96
        return cx + x1 * R * size, cy + y1 * R * size, z2

    seen = [place(*q) for q in POINTS]

    if not muted:
        far, middle, near = [], [], []
        for i, j in EDGES:
            a, b = seen[i], seen[j]
            z = (a[2] + b[2]) / 2
            line = QLineF(a[0], a[1], b[0], b[1])
            if z < -0.15:
                far.append(line)
            else:
                (middle if z < 0.45 else near).append(line)
        quiet = 0.55 if state in ("thinking", "speaking") else 1.0
        for lines, color, strength, width in (
            (far, main, 26, 0.7),
            (middle, main, 105 * quiet, 0.9),
            (near, main, 175 * quiet, 1.1),
        ):
            if lines:
                p.setPen(QPen(kit.alpha(color, strength), width))
                p.drawLines(lines)

    # Points of three sizes, drawn in three calls.
    dots = ([], [], [])
    for x, y, z in seen:
        if z > -0.2:
            dots[0 if z < 0.2 else 1 if z < 0.65 else 2].append(QPointF(x, y))
    for group, size, strength in zip(dots, (2.2, 3.4, 4.6), (110, 180, 245)):
        color = main if muted else C.PRI if group is dots[0] else C.WHITE
        if state in ("thinking", "speaking"):
            strength *= 0.6
        p.setPen(
            QPen(kit.alpha(color, strength), size, cap=Qt.PenCapStyle.RoundCap)
        )
        p.drawPoints(QPolygonF(group))

    p.setBrush(Qt.BrushStyle.NoBrush)
    round_cap = Qt.PenCapStyle.RoundCap
    if state == "listening":
        # Two arcs on each side, open to the room. A louder voice opens them.
        for step, strength in ((0, 255), (1, 120)):
            far = R * (1.2 + 0.13 * step + 0.10 * amp)
            half = 24 + 14 * amp - 5 * step
            box = QRectF(cx - far, cy - far, 2 * far, 2 * far)
            p.setPen(QPen(kit.alpha(mark, strength), 3 - step, cap=round_cap))
            for middle in (0, 180):
                p.drawArc(box, int((middle - half) * 16), int(2 * half * 16))
    elif state == "thinking":
        # One orbit, and a bead with a tail on it. It passes behind the globe.
        a, b, turn = R * 1.38, R * 0.40, -0.42
        path = []
        for i in range(97):
            w = i / 96 * math.tau
            x, y = math.cos(w) * a, math.sin(w) * b
            path.append(
                (
                    QPointF(
                        cx + x * math.cos(turn) - y * math.sin(turn),
                        cy + x * math.sin(turn) + y * math.cos(turn),
                    ),
                    math.sin(w),
                )
            )
        front = [QLineF(m[0], n[0]) for m, n in zip(path, path[1:]) if m[1] >= 0]
        back = [
            QLineF(m[0], n[0])
            for m, n in zip(path, path[1:])
            if m[1] < 0 and math.hypot(m[0].x() - cx, m[0].y() - cy) > R
        ]
        p.setPen(QPen(kit.alpha(mark, 130), 1.4))
        p.drawLines(back)
        p.drawPolyline(QPolygonF([front[0].p1(), *(line.p2() for line in front)]))
        head = int((t * 0.22) % 1 * 96)
        for k in range(14):
            i = (head - k) % 96
            if path[i][1] < 0 and math.hypot(path[i][0].x() - cx, path[i][0].y() - cy) < R:
                continue
            p.setPen(QPen(kit.alpha(mark, 255 - 17 * k), 4.5 - 0.2 * k, cap=round_cap))
            p.drawLine(path[i][0], path[(i + 1) % 96][0])
        p.setPen(QPen(mark, 13, cap=round_cap))
        p.drawPoint(path[(head + 1) % 96][0])
    elif state == "speaking":
        # The voice is a belt of waves round the globe, highest in the middle.
        for step, strength, width in ((-2, 90, 1.2), (-1, 165, 1.6), (0, 255, 2.8),
                                      (1, 165, 1.6), (2, 90, 1.2)):
            run = []
            for i in range(97):
                w = (i / 96 - 0.5) * math.pi * 0.94
                lift = (0.05 + 0.40 * amp) * math.cos(w) ** 0.8
                lift *= 1 - 0.24 * abs(step)
                wave = math.sin(6.5 * w + t * 5) * (0.75 + 0.25 * math.sin(3 * w - t))
                y = 0.085 * step * math.cos(w) + lift * wave
                run.append((cx + math.sin(w) * 1.2 * R, cy + y * R))
            _run(p, run, mark, strength, width)
    elif muted:
        # The net is gone, and a bar closes what is left.
        half = R * 1.2
        p.setPen(QPen(kit.alpha(C.PANEL, 255), 17, cap=round_cap))
        p.drawLine(QPointF(cx - half, cy), QPointF(cx + half, cy))
        p.setPen(QPen(main, 5, cap=round_cap))
        p.drawLine(QPointF(cx - half, cy), QPointF(cx + half, cy))


def _run(p, run, color, strength, width):
    if len(run) > 1:
        pen = QPen(kit.alpha(color, strength), width, join=Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawPolyline(QPolygonF([QPointF(*q) for q in run]))


def label(hud, p, W, top, side):
    text = kit.word(hud)
    font = kit.font(["Inter"], 14, QFont.Weight.DemiBold)
    wide = QFontMetricsF(font).horizontalAdvance(text) + 46
    chip = QRectF((W - wide) / 2, top, wide, 30)
    p.setPen(QPen(kit.alpha(C.BORDER_B, 255), 1))
    p.setBrush(kit.alpha(C.PANEL2, 255))
    p.drawRoundedRect(chip, 15, 15)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(kit.mark(hud))
    p.drawEllipse(QPointF(chip.left() + 17, chip.center().y()), 4.5, 4.5)
    p.setFont(font)
    p.setPen(kit.alpha(C.TEXT, 255))
    p.drawText(
        chip.adjusted(30, 0, 0, -1),
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        text,
    )
