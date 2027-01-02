"""The project panel of the Holo Desk: a code project as a shape in the air.

Each dot is a file, each cluster a folder, and folders whose files name each
other often hang together (_code_map.py reads all that). Turn it with a pinch
beside the dots. Pull a folder out and it opens: its files stand round a ball,
the other folders circle it. Pull a file out and its links light up, to what it
needs and to what needs it. Two hands inside pull the whole apart.

The picture is made of the last reading of the project alone: no model is
asked, nothing of the project is run.
"""

from __future__ import annotations

import math
import time
from datetime import datetime

import numpy as np

from core.qt.QtCore import QPointF, QRectF, Qt
from core.qt.QtGui import QColor, QImage
from plugins import _code_map as M
from plugins import _hands as H
from plugins import _holo_desk_core as D
from plugins import _holo_look as L

DRAWN = 1200  # dots of the whole shape
OPEN = 110  # files of an open folder
FEW = 20  # dots of each other folder beside an open one
ROWS = 4  # of a list under the picture
ROW = 25.0
TOP = 30.0  # the line that says where one is
MOVE = 0.45  # s from one shape to the next
PULLED = 55.0  # px: a folder pulled out this far opens
FINE = 2  # the picture is drawn this much bigger: small dots stay round

NEEDS, NEEDED = L.CYAN, L.GREEN
OPENED, RECENT, FAILED = L.AMBER, QColor(0xB8, 0x8E, 0x3C), L.RED


def _ink(color: QColor) -> tuple[int, int, int]:
    return color.blue(), color.green(), color.red()


def _hue(i: int, n: int) -> tuple[int, int, int]:
    """A quiet cool colour for the group `i`; the bright ones have a meaning."""
    c = QColor.fromHsvF(0.47 + 0.34 * ((i * 0.618) % 1.0), 0.40, 0.86)
    return _ink(c)


def which(name: str = "") -> tuple[str, str]:
    """(name, folder) of a project: the one called `name` in the person's own
    list, or the one they are working on. ("", "") when there is none. Only
    folders that the person has chosen in the settings are read."""
    from pathlib import Path

    from core import projects

    name = " ".join(name.casefold().split())
    mine = [p for p in projects.listed() if p.folder]
    if name:
        found = [p for p in mine if p.name.casefold() == name]
        found = found or [p for p in mine if name in p.name.casefold()]
        return (found[0].name, found[0].folder) if found else ("", "")
    now = projects.current()
    if now and now.folder:
        return now.name, now.folder
    folder = projects.folder()
    if not folder:
        return "", ""
    known = projects.for_folder(folder)
    return (known.name if known else Path(folder).name), folder


class ProjectPanel(D.Panel):
    kind, title, size, refresh = "project", "Project", (680.0, 650.0), 60.0
    stretches = True

    def __init__(self, x, y, **options):
        super().__init__(x, y, **options)
        self.yaw, self.pitch, self.spin = 0.5, 0.25, 0.3
        self.spread = 1.0
        self.open = -1  # the folder that is open
        self.file = -1  # the file whose links are shown
        self.out = None  # where that file (or the folder in the hand) is, in the picture
        self.held = None  # ("group" | "file", number): in the hand
        self.under = None  # what is pointed at
        self._taken = None  # what a pinch began on
        self._from = None  # the shape before, while it changes
        self._since = 0.0
        self._shown = None  # what was drawn last: where, how big, which
        self.folder = ""  # that was read last
        self._map: dict = {}  # the reading that the numbers above belong to
        self._links: list = [[], []]
        self._rows: list = []  # (rect, file) of the lists; -1 and -2 turn their page
        self._page = [0, 0]

    # ── the reading ────────────────────────────────────────────────────────
    def load(self):
        from pathlib import Path

        name, folder = which(str(self.options.get("project") or ""))
        self.folder = folder
        if not folder or not Path(folder).expanduser().is_dir():
            return {"error": D._say("No project is chosen. In Settings, choose the project folder or write it under Your projects.")}
        self.title = name
        m = M.scan(Path(folder).expanduser())
        if not m["files"]:
            return {"error": D._say("No code files were found in this project.")}
        n, groups = len(m["files"]), len(m["groups"])
        ends = np.bincount(m["links"].ravel(), minlength=n)
        rank = np.lexsort((np.arange(n), -ends, -m["changed"], -m["failed"].astype(int)))
        order = np.empty(n, int)  # of each file in its group, the telling ones first
        count = np.bincount(m["group"], minlength=groups)
        seen = np.zeros(groups, int)
        for i in rank:
            order[i] = seen[m["group"][i]]
            seen[m["group"][i]] += 1
        local, shell = np.zeros((n, 3)), np.zeros((n, 3))
        for g in range(groups):
            mine = np.flatnonzero(m["group"] == g)
            local[mine] = M.ball(len(mine))
            near = mine[order[mine] < OPEN]
            shell[near] = M.sphere(len(near))
        hues = np.array([_hue(g, groups) for g in range(groups)], float)
        return m | {
            "count": count,
            "order": order,
            "local": local,
            "shell": shell,
            "ink": hues[m["group"]],
            "most": np.maximum(FEW, DRAWN * count // max(n, DRAWN)),
            "mass": np.cbrt(m["lines"]),
        }

    def turn_to(self, project: str) -> None:
        """Another project, by its name in the list, or the current one."""
        self.options["project"] = project
        self.data, self._loaded_at, self._tries = None, -1e9, 0

    def _adopt(self) -> dict:
        """The newest reading, with what was open and chosen found in it."""
        m = self.data
        if m is self._map:
            return m
        old, self._map = self._map, m

        def again(key: str, i: int) -> int:
            name = old[key][i] if old and i >= 0 else None
            return m[key].index(name) if name in m[key] else -1

        self.open, file = again("groups", self.open), again("files", self.file)
        self.held = self._taken = self.under = self._from = self._shown = None
        self._choose(file)
        if file < 0:
            self.out = None
        return m

    def _choose(self, file: int) -> None:
        self.file = file
        self._page = [0, 0]
        links = self._map["links"]
        self._links = [
            links[links[:, 0] == file, 1].tolist() if file >= 0 else [],
            links[links[:, 1] == file, 0].tolist() if file >= 0 else [],
        ]
        if file >= 0:
            self.open = int(self._map["group"][file])

    # ── the hand ───────────────────────────────────────────────────────────
    def _picture(self) -> QRectF:
        body = self.body()
        return body.adjusted(0, TOP, 0, -(26 + ROWS * ROW + 6))

    def _hit(self, pt: QPointF):
        """What is at `pt`. Everything is bigger for a hand than it looks."""
        pic = self._picture()
        if self._shown is None or not pic.contains(pt):
            return None
        at = np.array([pt.x() - pic.left(), pt.y() - pic.top()])
        xy, z, r, seen, mid, wide = self._shown
        if self.file >= 0 and np.hypot(*(xy[self.file] - at)) < r[self.file] + 14:
            return ("file", self.file)
        if self.open >= 0:
            mine = np.flatnonzero(seen & (self._map["group"] == self.open))
            over = np.hypot(*(xy[mine] - at).T) - r[mine] + 9 * (z[mine] < -0.1)
            if len(mine) and over.min() < 12:
                return ("file", int(mine[over.argmin()]))
        far = np.hypot(*(mid[:, :2] - at).T)
        if self.open >= 0:
            far[self.open] = 1e9
        near = np.flatnonzero(far < wide + 10)
        return ("group", int(near[mid[near, 2].argmax()])) if len(near) else None

    def grip(self, pt):
        self._taken = self._hit(pt)
        return "pull" if self._taken else "orbit"

    def point_at(self, pt):
        self.under = self._hit(pt) if pt is not None else None

    def orbit(self, dx, dy):
        self.yaw += dx / 150.0
        self.pitch = max(-1.4, min(1.4, self.pitch + dy / 150.0))
        self.spin = 0.0

    def twist(self, angle):
        self.yaw += angle * 1.6

    def closer(self, times):
        """Pulled apart, or together again."""
        self.spread = max(0.8, min(2.6, self.spread * times))

    def _change(self) -> None:
        """What is drawn now glides into what comes next."""
        if self._shown is not None:
            self._from = (*(a.copy() for a in self._shown[:3]), self._shown[3].copy())
            self._since = time.monotonic()

    def pull(self, pt):
        if self._taken is None or not self._map:
            return
        pic = self._picture()
        if self.held is None:
            self._change()
            self.held = self._taken
            if self.held[0] == "file":
                self._choose(self.held[1])
            self._began = (pt.x(), pt.y())
        x = max(14.0, min(pic.width() - 14, pt.x() - pic.left()))
        y = max(14.0, min(pic.height() - 14, pt.y() - pic.top()))
        self.out = (x, y)

    def put_down(self):
        """A file stays where it was let go; a folder opens, or goes back."""
        held, self.held, self._taken = self.held, None, None
        if held is None or held[0] == "file":
            return
        out, self.out = self.out, None
        mid = self._home[held[1]]
        if math.hypot(out[0] - mid[0], out[1] - mid[1]) > PULLED:
            self.enter(held[1])
        else:
            self._change()

    def enter(self, group: int) -> None:
        self._change()
        self._choose(-1)
        self.open, self.out, self.spread = group, None, 1.0

    def bring(self, file: int) -> None:
        """Asked for in words, perhaps before the panel was drawn."""
        self._adopt()
        self.go(file)

    def go(self, file: int) -> None:
        """This file to the front, with its links."""
        self._change()
        if self.open != self._map["group"][file]:
            self.spread = 1.0
        self._choose(file)
        pic = self._picture()
        self.out = (pic.width() / 2, pic.height() / 2)

    def back(self) -> None:
        """One step out: the file back to its folder, the folder to the whole."""
        self._change()
        self.out, self.spread = None, 1.0
        if self.file >= 0:
            self._choose(-1)
        else:
            self.open = -1

    def tap(self, pt):
        if not self._map:
            return
        for rect, file in self._rows:
            if rect.contains(pt):
                if file < 0:
                    self._page[-file - 1] += 1
                else:
                    self.go(file)
                return
        hit = self._hit(pt)
        if hit is None:
            if pt.y() < self._picture().bottom():
                self.back()
        elif hit[0] == "group":
            self.enter(hit[1])
        elif hit[1] == self.file:
            self.back()
        else:
            self.go(hit[1])

    def find(self, name: str) -> int:
        """The file meant by `name`, or -1."""
        files = (self.data or {}).get("files") or []
        name = name.strip().replace("\\", "/").casefold()
        if not name:
            return -1
        low = [f.casefold() for f in files]
        tests = (
            lambda f: f == name,
            lambda f: f.endswith("/" + name),
            lambda f: f.split("/")[-1].rsplit(".", 1)[0] == name,
            lambda f: name in f.split("/")[-1],
        )
        for test in tests:
            found = [i for i, f in enumerate(low) if test(f)]
            if found:
                return min(found, key=lambda i: (low[i].count("/"), len(low[i])))
        return -1

    # ── where everything is ────────────────────────────────────────────────
    def _targets(self, m: dict, w: float, h: float):
        """(x and y, depth, size, drawn) of every file, (x, y, depth) and
        size of every folder, in the picture."""
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        rot = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]]) @ np.array(
            [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
        )
        of, order = m["group"], m["order"]
        centre = np.array([w / 2, h / 2])
        s = min(w, h) * (0.50 if self.open < 0 else 0.47)
        mid, wide = m["places"]

        def flat(v):
            near = 1.0 / (1.0 - 0.24 * np.clip(v[:, 2], -3, 2.5))
            return centre + v[:, :2] * [s, -s] * near[:, None], near

        if self.open < 0:
            at = mid * self.spread @ rot.T
            v = at[of] + m["local"] * wide[of][:, None] @ rot.T
            xy, near = flat(v)
            size = np.clip(1.3 + 0.30 * m["mass"], 1.8, 6.5) * near
            size = np.where(m["failed"], np.maximum(size, 5.0), size)
            seen = order < m["most"][of]
            gxy, near = flat(at)
            groups = np.c_[gxy, at[:, 2]]
            around = wide * s * near
        else:
            g = self.open
            others = [i for i in range(len(mid)) if i != g]
            a = np.linspace(0, 2 * math.pi, len(others), endpoint=False) - math.pi / 2
            groups = np.zeros((len(mid), 3))
            groups[:, :2] = centre
            # round the edge; more of them where the picture is wider
            a = a + 0.16 * np.sin(2 * a)
            groups[others, 0] += np.cos(a) * (w / 2 - 52)
            groups[others, 1] += np.sin(a) * (h / 2 - 30)
            groups[others, 2] = -0.5
            around = np.full(len(mid), 24.0)
            count = min(OPEN, int(m["count"][g]))
            ball = 0.64 * min(1.0, 0.45 + count / 40) * self.spread
            v = np.where((of == g)[:, None], m["shell"] * ball, 0.0) @ rot.T
            xy, near = flat(v)
            big = np.clip(4.0 + 0.72 * m["mass"], 6, 19) * (1.0 if count < 45 else 0.72)
            tiny = m["local"] @ rot.T
            inside = of == g
            xy = np.where(inside[:, None], xy, groups[of, :2] + tiny[:, :2] * 15)
            v[~inside] = np.c_[xy[~inside], np.full((~inside).sum(), -0.5)]
            size = np.where(inside, big * near, 1.7)
            seen = np.where(inside, order < OPEN, order < FEW)
            groups[g, 2] = 0
            around[g] = ball * s
        z = v[:, 2].copy()
        self._home = groups[:, :2].copy()
        if self.held and self.held[0] == "group":
            g = self.held[1]
            away = np.array(self.out) - groups[g, :2]
            xy[of == g] += away
            groups[g, :2] += away
            z[of == g] += 1.0
        if self.file >= 0:
            for side in self._links:
                seen[side] = True
                size[side] = np.maximum(size[side], 4.0)
            seen[self.file] = True
            size[self.file] = max(12.0, size[self.file] * 1.15)
            if self.out is not None:
                xy[self.file], z[self.file] = self.out, 2.0
        return xy, z, size, seen, groups, around

    # ── the picture ────────────────────────────────────────────────────────
    def paint_body(self, p, body, t):
        m = self._adopt()
        if not (self.held_by or self.under or self.file >= 0):
            self.spin = min(0.3, self.spin + 0.002)
            self.yaw += self.spin / 60.0
        pic = self._picture()
        w, h = int(pic.width()), int(pic.height())
        xy, z, r, seen, groups, around = self._targets(m, w, h)
        shown = seen.astype(float)
        if self._from is not None:
            k = (time.monotonic() - self._since) / MOVE
            if k >= 1:
                self._from = None
            else:
                k = k * k * (3 - 2 * k)
                xy0, z0, r0, seen0 = self._from
                moving = np.ones(len(xy), bool)
                if self.held and self.held[0] == "file":
                    moving[self.file] = False  # it is already in the hand
                xy = np.where(moving[:, None], xy0 + (xy - xy0) * k, xy)
                z, r = z0 + (z - z0) * k, r0 + (r - r0) * k
                shown = seen0 + (shown - seen0) * k
        self._shown = (xy, z, r, seen, groups, around)
        buf = np.zeros((h * FINE, w * FINE, 4), np.uint8)
        self._paint_links(buf, m, xy, groups)
        self._paint_dots(buf, m, xy, z, r, shown, t)
        img = QImage(
            buf.data,
            w * FINE,
            h * FINE,
            4 * w * FINE,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        p.drawImage(QRectF(pic.left(), pic.top(), w, h), img)
        p.save()
        p.translate(pic.topLeft())
        self._paint_names(p, m, xy, z, r, seen, groups, around, w, h)
        p.restore()
        self._paint_top(p, m, body)
        self._paint_lists(p, m, body)

    def _paint_links(self, buf, m, xy, groups) -> None:
        cv2 = H.cv2

        def line(a, b, color, alpha, thick=1):
            ink = tuple(int(c * alpha) for c in color) + (int(255 * alpha),)
            a, b = (tuple(int(v * 8 * FINE) for v in q) for q in (a[:2], b[:2]))
            cv2.line(buf, a, b, ink, int(thick * FINE), cv2.LINE_AA, shift=3)

        if self.file >= 0:
            for side, color in ((1, _ink(NEEDED)), (0, _ink(NEEDS))):
                alpha = max(0.35, 0.85 - 0.006 * len(self._links[side]))
                for i in self._links[side]:
                    line(xy[self.file], xy[i], color, alpha, 1.5 if alpha > 0.7 else 0.5)
        elif self.open < 0:
            both = np.triu(m["weight"] + m["weight"].T, 1)
            strong = np.argsort(-both, axis=None)[:40]
            most = max(1.0, both.max())
            for a, b in zip(*np.unravel_index(strong, both.shape)):
                if both[a, b] < 1:
                    break
                much = math.sqrt(both[a, b] / most)
                line(groups[a], groups[b], (190, 165, 120), 0.12 + 0.30 * much, 0.6 + 2 * much)
        else:
            of, near = m["group"], m["order"] < OPEN
            links = m["links"]
            own = (of[links] == self.open).all(axis=1) & near[links].all(axis=1)
            links = links[own][:400]
            alpha = max(0.10, 0.34 - 0.0012 * len(links))
            for a, b in links:
                line(xy[a], xy[b], (190, 165, 120), alpha, 0.5)

    def _paint_dots(self, buf, m, xy, z, r, shown, t) -> None:
        circle, smooth = H.cv2.circle, H.cv2.LINE_AA
        ink = m["ink"].copy()
        hot = m["failed"] | (m["changed"] > 0)
        ink[m["changed"] == 1] = _ink(RECENT)
        ink[m["changed"] == 2] = _ink(OPENED)
        ink[m["failed"]] = _ink(FAILED)
        deep = np.clip(0.62 + 0.45 * z, 0.22, 1.0)
        deep[m["failed"]] = np.maximum(deep[m["failed"]], 0.9)  # also on the far side
        if self.file >= 0:
            needed, needs = self._links[1], self._links[0]
            deep *= 0.38
            for side, color in ((needed, NEEDED), (needs, NEEDS)):
                ink[side], deep[side] = _ink(color), 1.0
            deep[self.file] = 1.0
            hot = np.zeros(len(ink), bool)
            hot[self.file] = True
            if not (m["failed"][self.file] or m["changed"][self.file]):
                ink[self.file] = (240, 244, 246)
        elif self.open >= 0:
            away = m["group"] != self.open
            deep[away] = np.where(hot[away], 0.95, 0.5)
        pulse = 0.20 + 0.10 * math.sin(t * 3.2)
        front = z + 3.0 * m["failed"]  # what is linked or fails hides the rest
        front[[*self._links[0], *self._links[1]]] += 4.0
        if self.file >= 0:
            front[self.file] += 8.0
        some = np.flatnonzero(shown > 0.03)
        some = some[np.argsort(front[some])]
        at = np.round(xy * 8 * FINE).astype(int)
        size = np.round(r * 8 * FINE).astype(int)
        under = self.under[1] if self.under and self.under[0] == "file" else -1
        for i in some.tolist():
            a = float(deep[i] * shown[i])
            b, g, d = ink[i] * a
            x = (int(at[i, 0]), int(at[i, 1]))
            k = int(size[i])
            if hot[i] or i == under:
                c = pulse * shown[i]
                glow = (*(float(v * c) for v in ink[i]), 255.0 * c)
                circle(buf, x, k + 8 * FINE * (5 if k > 80 else 3), glow, -1, smooth, 3)
            circle(buf, x, k, (b, g, d, 255 * max(a, 0.55)), -1, smooth, 3)
            if k > 48:  # lit from above, like the glass
                lift = (x[0] - k // 4, x[1] - k // 3)
                full = 255 * max(a, 0.55)  # no colour may be more than its alpha
                light = (*(min(full, v + 52 * a) for v in (b, g, d)), full)
                circle(buf, lift, k // 2, light, -1, smooth, 3)

    def _paint_names(self, p, m, xy, z, r, seen, groups, around, w, h) -> None:
        """The names that find room, the nearest first."""
        taken: list[QRectF] = []
        line = Qt.AlignmentFlag.AlignCenter

        def put(text, x, y, color, size=9.0, bold=False, must=False, widest=170.0):
            p.setFont(D._font(size, bold))
            fm = p.fontMetrics()
            text = fm.elidedText(text, Qt.TextElideMode.ElideMiddle, int(widest))
            wide, high = fm.horizontalAdvance(text) + 8.0, float(fm.height())
            x = max(0.0, min(w - wide, x - wide / 2))
            box = QRectF(x, max(0.0, min(h - high, y)), wide, high)
            if not must and any(box.intersects(one) for one in taken):
                return False
            taken.append(box)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(10, 13, 15, 150))
            p.drawRoundedRect(box, 5, 5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(color)
            p.drawText(box, line, text)
            return True

        def name(i):
            return m["files"][i].split("/")[-1]

        def file(i, color, **more):
            return put(name(i), xy[i, 0], xy[i, 1] + r[i] + 2, color, **more)

        if self.file >= 0:
            file(self.file, L.TEXT, size=11.0, bold=True, must=True, widest=300.0)
        elif self.under and self.under[0] == "file":
            file(self.under[1], L.TEXT, size=10.0, bold=True, must=True, widest=300.0)
        linked = {int(m["group"][i]) for side in self._links for i in side}
        for g in np.argsort(-groups[:, 2]).tolist():
            if g == self.open:
                continue
            text = self._group_name(g)
            if self.open < 0:
                near = self.under == ("group", g) or self.held == ("group", g)
                color = L.TEXT if near else L.tone(L.TEXT, 0.72 + 0.28 * min(1, max(0, groups[g, 2] + 0.5)))
                low = groups[g, 1] + around[g] * 0.72
                put(f"{text}  {m['count'][g]}", groups[g, 0], low, color, 9.5, True, near)
            else:
                color = L.TEXT if g in linked else L.TEXT_DIM
                put(text, groups[g, 0], groups[g, 1] + 15, color, 8.5, g in linked, widest=118.0)
        if self.open >= 0:
            mine = np.flatnonzero(seen & (m["group"] == self.open))
            if self.file >= 0:
                pairs = {i: c for s, c in ((1, NEEDED), (0, NEEDS)) for i in self._links[s]}
                mine = [i for i in mine.tolist() if i in pairs]
            else:
                worth = m["failed"][mine] * 9 + (m["changed"][mine] > 0) * 2 - m["order"][mine] / 200
                mine = mine[np.argsort(-(worth + 1.6 * z[mine]))].tolist()
                told = m["failed"] | (m["changed"] == 2)
                mine = [i for i in mine if told[i] or z[i] > 0.12 * len(mine) ** 0.25][:16]
                pairs = {}
            for i in mine[:60]:
                file(i, pairs.get(i, L.TEXT), widest=130.0)

    def _group_name(self, g: int) -> str:
        """The last two names of its path: whole ones would not fit."""
        name = self._map["groups"][g]
        if name == "…":
            return D._say("other folders")
        return "/".join(name.split("/")[-2:]) or D._say("main folder")

    def _paint_top(self, p, m, body) -> None:
        """Where one is, and how to go on or back."""
        r = QRectF(body.left(), body.top() - 2, body.width(), TOP - 4)
        p.setFont(D._font(10.5, True))
        if self.open < 0:
            words, color = D._say("Pull a folder out to open it"), L.TEXT_DIM
            files = f"{len(m['files'])}"
            if len(m["files"]) < m["code"]:
                files += f" / {m['code']}"
            right = D._say("{n} code files", n=files)
        else:
            inside = m["groups"][self.open]
            inside = self._group_name(self.open) if inside in ("", "…") else inside
            if self.file >= 0:
                inside = m["files"][self.file]
            words, color = f"‹  {inside}", L.CYAN
            n = int(m["count"][self.open])
            right = D._say("{n} code files", n=f"{min(n, OPEN)} / {n}" if n > OPEN else n)
            if self.file >= 0:
                right = D._say("{n} lines", n=f"{m['lines'][self.file]:,}".replace(",", " "))
        p.setFont(D._font(9))
        wide = p.fontMetrics().horizontalAdvance(right) + 12
        p.setPen(L.TEXT_DIM)
        p.drawText(r, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), right)
        p.setFont(D._font(10.5, True))
        p.setPen(color)
        words = p.fontMetrics().elidedText(
            words, Qt.TextElideMode.ElideMiddle, int(r.width() - wide)
        )
        p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), words)

    def _tests(self, m) -> tuple[str, list[int]]:
        when = m["tested"]
        if when is None:
            return D._say("No test result found"), []
        today = when.date() == datetime.now().date()
        said = when.strftime("%H:%M" if today else "%Y-%m-%d %H:%M")
        bad = np.flatnonzero(m["failed"]).tolist()
        if not bad:
            return D._say("No failing tests at {when}", when=said), []
        return D._say("Files with failing tests: {n}, at {when}", n=len(bad), when=said), bad

    def _columns(self, m) -> list[tuple]:
        """Two lists: (title, colours of the title's dots, files)."""
        if self.file >= 0:
            return [
                (D._say("It needs: {n}", n=len(self._links[0])), NEEDS, self._links[0]),
                (D._say("Needed by: {n}", n=len(self._links[1])), NEEDED, self._links[1]),
            ]
        inside = np.ones(len(m["files"]), bool) if self.open < 0 else m["group"] == self.open
        now = np.flatnonzero((m["changed"] == 2) & inside).tolist()
        before = np.flatnonzero((m["changed"] == 1) & inside).tolist()
        if not m["git"]:
            change = D._say("No Git history found")
        else:
            change = D._say("Changed: {n}, in the last commits: {m}", n=len(now), m=len(before))
        tests, bad = self._tests(m)
        return [
            (change, OPENED if now else RECENT if before else None, now + before),
            (tests, FAILED if bad else None, bad),
        ]

    def _paint_lists(self, p, m, body) -> None:
        top = body.bottom() - (26 + ROWS * ROW)
        p.setPen(QColor(255, 255, 255, 30))
        p.drawLine(QPointF(body.left(), top - 2), QPointF(body.right(), top - 2))
        self._rows = []
        wide = (body.width() - 20) / 2
        elide = Qt.TextElideMode
        for k, (title, color, files) in enumerate(self._columns(m)):
            left = body.left() + k * (wide + 20)
            x = left
            if color is not None:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color)
                p.drawEllipse(QPointF(left + 5, top + 13), 4.5, 4.5)
                p.setBrush(Qt.BrushStyle.NoBrush)
                x += 17
            p.setFont(D._font(9.5, True))
            p.setPen(L.TEXT)
            r = QRectF(x, top, left + wide - x, 26)
            p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), p.fontMetrics().elidedText(title, elide.ElideRight, int(r.width())))
            p.setFont(D._font(9))
            fm = p.fontMetrics()
            room = ROWS if len(files) <= ROWS else ROWS - 1
            first = self._page[k] * room
            if first >= len(files):  # after the last page comes the first
                first = self._page[k] = 0
            for row, i in enumerate(files[first : first + room]):
                r = QRectF(left, top + 26 + row * ROW, wide, ROW)
                self._rows.append((r, i))
                mark = L.tone(FAILED, 1) if m["failed"][i] else None
                if mark is None and self.file < 0 and m["changed"][i]:
                    mark = OPENED if m["changed"][i] == 2 else RECENT
                p.setPen(mark or L.TEXT_DIM)
                p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), fm.elidedText(m["files"][i], elide.ElideLeft, int(wide)))
            if len(files) > room:
                p.setPen(L.CYAN)
                r = QRectF(left, top + 26 + room * ROW, wide, ROW)
                self._rows.append((r, -1 - k))
                left_over = len(files) - first - room
                more = D._say("and {n} more", n=left_over) if left_over > 0 else D._say("back to the first")
                p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), more)

    # ── in words ───────────────────────────────────────────────────────────
    def describe(self):
        m = self.data or {}
        if not m.get("files"):
            return str(m.get("error") or "")
        files, of = m["files"], m["group"]

        def some(numbers, most=25):
            said = ", ".join(files[i] for i in list(numbers)[:most])
            return said + (f" and {len(numbers) - most} more" if len(numbers) > most else "") if len(numbers) else "none"

        groups = ", ".join(
            f"{g or 'the main folder'} ({n})" for g, n in zip(m["groups"], m["count"]) if g != "…"
        )
        said = [f"The code project {self.title}: {m['code']} code files."]
        if len(files) < m["code"]:
            said.append(f"Only {len(files)} of them are read and drawn.")
        said.append(f"Folders (files): {groups}.")
        if self.file >= 0 and m is self._map:
            said.append(
                f"In front: {files[self.file]}, {m['lines'][self.file]} lines. It needs: "
                f"{some(self._links[0])}. Needed by: {some(self._links[1])}."
            )
        elif self.open >= 0 and m is self._map:
            mine = np.flatnonzero(of == self.open)
            said.append(f"Open folder: {self._group_name(self.open)}: {some(mine, 40)}.")
        if m["git"]:
            said.append(f"Changed and not committed: {some(np.flatnonzero(m['changed'] == 2))}.")
            said.append(f"Changed in the last {M.COMMITS} commits: {some(np.flatnonzero(m['changed'] == 1))}.")
        else:
            said.append("No Git history was found.")
        if m["tested"] is None:
            said.append("No test result was found: whether tests fail is not known, and none were run.")
        else:
            bad = np.flatnonzero(m["failed"])
            said.append(
                f"The last result that pytest left, of {m['tested']:%Y-%m-%d %H:%M}: "
                f"files with failing tests: {some(bad)}."
            )
        said.append("Links are read from import lines of Python, JavaScript, TypeScript and Rust only")
        if m["unlinked"]:
            said[-1] += f"; here none are read for {', '.join(m['unlinked'])}"
        return " ".join(said) + "."


D.register_panel("project", "Project", "⬡", ProjectPanel)
