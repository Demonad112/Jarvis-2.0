"""The project panel of the Holo Desk: pulled apart by hand and with the mouse,
and what JARVIS may say about it."""

import json
import time

import numpy as np
import pytest

pytest.importorskip("plugins._holo_desk_core")

from core.qt.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from core.qt.QtGui import QImage, QMouseEvent, QPainter, QWheelEvent  # noqa: E402
from plugins import _hands as H  # noqa: E402
from plugins import _holo_project as P  # noqa: E402
from tests.test_code_map import write  # noqa: E402
from tests.test_hands import desk, points  # noqa: E402, F401

FILES = {f"core/f{i}.py": "from core import base\n" for i in range(12)}
FILES |= {f"gui/w{i}.py": "import core.base\n" * (i + 1) for i in range(8)}
FILES |= {"core/base.py": "import main\n", "main.py": "x = 1\n", "web/a.kt": ""}


@pytest.fixture
def project(desk, tmp_path, monkeypatch):  # noqa: F811
    folder = write(tmp_path / "shop", FILES)
    monkeypatch.setattr(P, "which", lambda name="": ("Shop", str(folder)))
    panel = desk.window.add("project", 800, 420, sound=False)
    panel.data = panel.load()
    panel.tick = lambda _now: None
    panel.x, panel.y, panel.tx, panel.ty = 800.0, 420.0, None, None
    panel.scale = panel.alpha = 1.0
    panel.lift = 0.0
    draw(panel)
    panel.root, panel.desk, panel.core = folder, desk.window, desk.core
    return panel


def draw(panel, settled=True) -> QImage:
    if settled:
        panel._since = -9.0
    shot = QImage(1600, 900, QImage.Format.Format_ARGB32_Premultiplied)
    shot.fill(0)
    painter = QPainter(shot)
    real = panel._message
    said = []
    panel._message = lambda p, body, text: said.append(text)
    panel.paint(painter, 1.0, False, False)
    painter.end()
    panel._message = real
    assert not said, said
    return shot


def number(panel, name):
    return panel.data["files"].index(name)


def group(panel, name):
    return panel.data["groups"].index(name)


def place(panel, what):
    """Where a file or a folder is on the screen."""
    draw(panel)
    xy = panel._shown[0] if what[0] == "file" else panel._shown[4]
    s, r, pic = panel.shown_scale, panel.rect(), panel._picture()
    return r.left() + s * (pic.left() + xy[what[1]][0]), r.top() + s * (pic.top() + xy[what[1]][1])


def empty(panel):
    """A place in the picture with nothing near."""
    draw(panel)
    pic = panel._picture()
    for x in range(8, int(pic.width()), 12):
        for y in range(8, int(pic.height()), 12):
            at = QPointF(pic.left() + x, pic.top() + y)
            if panel._hit(at) is None and panel._hit(QPointF(at.x() + 40, at.y())) is None:
                r = panel.rect()
                return r.left() + at.x() * panel.shown_scale, r.top() + at.y() * panel.shown_scale
    raise AssertionError("the picture is full")


class Mouse:
    def __init__(self, window):
        self.window = window

    def __call__(self, kind, x, y):
        left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        act = {
            "MouseButtonPress": self.window.mousePressEvent,
            "MouseMove": self.window.mouseMoveEvent,
            "MouseButtonRelease": self.window.mouseReleaseEvent,
        }[kind]
        act(QMouseEvent(getattr(QEvent.Type, kind), QPointF(x, y), QPointF(x, y), left, left, none))

    def drag(self, a, b):
        self("MouseButtonPress", *a)
        for k in (0.3, 0.7, 1.0):
            self("MouseMove", a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        self("MouseButtonRelease", *b)

    def tap(self, at):
        self("MouseButtonPress", *at)
        self("MouseButtonRelease", *at)


def test_a_folder_opens_and_a_file_shows_its_links(project):
    mouse, where = Mouse(project.desk), (project.x, project.y)
    core = group(project, "core")
    x, y = place(project, ("group", core))
    mouse.drag((x, y), (x + 15, y + 8))
    assert project.open == -1, "hardly pulled, it goes back"
    x, y = place(project, ("group", core))
    mouse.drag((x, y), (x + 90, y + 60))
    assert project.open == core and project.file == -1
    base = number(project, "core/base.py")
    x, y = place(project, ("file", base))
    mouse.drag((x, y), (x - 70, y + 40))
    assert project.file == base
    needs, needed = project._links
    assert [project.data["files"][i] for i in needs] == ["main.py"] and len(needed) == 20
    at = place(project, ("file", base))
    assert at == pytest.approx((x - 70, y + 40), abs=2), "it stays where it was let go"
    assert (project.x, project.y) == where, "the panel itself did not move"
    # a tap on it puts it back, one on nothing closes the folder
    mouse.tap(at)
    assert project.file == -1 and project.open == core
    mouse.tap(empty(project))
    assert project.open == -1


def test_beside_the_dots_it_turns_and_the_title_moves_it(project):
    mouse = Mouse(project.desk)
    x, y = empty(project)
    yaw = project.yaw
    mouse.drag((x, y), (x + 40, y))
    assert project.yaw > yaw + 0.2 and project.open == -1
    top = project.header_rect().center()
    mouse("MouseButtonPress", top.x(), top.y())
    assert project.desk._mouse["inside"] == "", "the title takes the panel"
    mouse("MouseButtonRelease", top.x(), top.y())
    at = QPointF(project.x, project.y)
    turned = QWheelEvent(
        at, at, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False,
    )
    project.desk.wheelEvent(turned)
    assert project.spread > 1 and project.scale_target == 1


def test_a_list_leads_from_file_to_file(project):
    project.go(number(project, "core/base.py"))
    draw(project)
    more = next(r for r, i in project._rows if i == -2)
    first = [i for _, i in project._rows if i >= 0]
    project.tap(more.center())
    draw(project)
    assert [i for _, i in project._rows if i >= 0] != first
    for _ in range(6):  # 20 files, three at a time, and round to the first again
        project.tap(more.center())
        draw(project)
    assert [i for _, i in project._rows if i >= 0] == first
    rect = next(r for r, i in project._rows if i == number(project, "main.py"))
    project.tap(rect.center())
    assert project.file == number(project, "main.py")


# ── with the hands ───────────────────────────────────────────────────────────


def hands(project, now, *them):
    """`them`: (number, place on the screen, holding)."""
    window, seen = project.desk, []
    for who, at, holding in them:
        gap = 0.2 if holding else 1.1
        pts = points(gap, at=(0.5, 0.5))
        side = "right" if who == 1 else "left"
        hand = H.Hand(who, side, pts, np.zeros(2), holding, gap, 1.0, 9 / 16)
        move = np.array([at[0] / 1600, at[1] / 900]) - np.array(hand.aim)
        hand = H.Hand(who, side, points(gap, at=(0.5 + move[0], 0.5 + move[1])), np.zeros(2), holding, gap, 1.0, 9 / 16)
        hand.frame_t = now
        seen.append(hand)
    H.SERVICE._latest = (seen, None, now)
    window._update_hands(now, 1 / 60)


def glide(project, now, start, end, steps=8, other=()):
    for i in range(steps):
        k = (i + 1) / steps
        now += 0.033
        hands(project, now, (1, (start[0] + (end[0] - start[0]) * k, start[1] + (end[1] - start[1]) * k), True), *other)
    return now


def test_a_hand_pulls_a_folder_out(project):
    now = time.monotonic()
    gui = group(project, "gui")
    at = place(project, ("group", gui))
    for i in range(4):
        hands(project, now + i * 0.033, (1, at, False))
    now = glide(project, now + 0.1, at, at, 3)
    assert project.desk.grips[1].mode == "pull"
    now = glide(project, now, at, (at[0] + 120, at[1] + 50), 20)
    assert project.held == ("group", gui)
    draw(project, settled=False)
    for i in range(6):
        hands(project, now + 0.033 * (i + 1), (1, (at[0] + 120, at[1] + 50), False))
    assert project.open == gui and not project.held_by and project.held is None


def test_two_hands_inside_pull_it_apart_and_the_panel_keeps_its_size(project):
    now = time.monotonic()
    a = empty(project)
    b = place(project, ("group", group(project, "core")))
    for i in range(4):
        hands(project, now + i * 0.033, (1, a, False), (2, b, False))
    now += 0.15
    for i in range(4):
        hands(project, now + i * 0.033, (1, a, True), (2, b, True))
    assert {g.mode for g in project.desk.grips.values()} == {"stretch"}
    now += 0.15
    away = np.sign(b[0] - a[0]) or 1
    for i in range(12):
        hands(project, now + i * 0.033, (1, a, True), (2, (b[0] + away * 14 * i, b[1]), True))
    assert project.spread > 1.15 and project.scale_target == 1 and project.held is None
    last = (b[0] + away * 14 * 11, b[1])
    for i in range(5):
        hands(project, now + 0.5 + i * 0.033, (1, a, False), (2, last, True))
    assert project.desk.grips[2].mode == "orbit", "the hand that stays turns it"


# ── a new reading, big projects ──────────────────────────────────────────────


def test_what_is_open_stays_open_when_the_project_changes(project):
    project.go(number(project, "core/base.py"))
    draw(project)
    write(project.root, {"actions/a.py": "import core.base", "core/aa.py": ""})
    project.data = project.load()
    draw(project)
    assert project.data["files"][project.file] == "core/base.py"
    assert project.data["groups"][project.open] == "core" and len(project._links[1]) == 21
    (project.root / "core" / "base.py").unlink()
    project.data = project.load()
    draw(project)
    assert project.file == -1 and project.data["groups"][project.open] == "core"
    for i in range(12):
        (project.root / "core" / f"f{i}.py").unlink()
    (project.root / "core" / "aa.py").unlink()
    project.data = project.load()
    draw(project)
    assert project.open == -1


def test_a_big_project_draws_few_dots(project, monkeypatch):
    monkeypatch.setattr(P, "DRAWN", 60)
    monkeypatch.setattr(P, "OPEN", 30)
    write(project.root, {f"big/f{i}.py": "" for i in range(200)})
    write(project.root, {".pytest_cache/v/cache/lastfailed": '{"big/f77.py::t": true}'})
    project.data = project.load()
    draw(project)
    assert project._shown[3].sum() < 140
    project.enter(group(project, "big"))
    draw(project)
    drawn = project._shown[3] & (project.data["group"] == project.open)
    assert drawn.sum() == 30 and drawn[number(project, "big/f77.py")], "a failing one is always there"
    left_out = next(i for i in np.flatnonzero(~drawn) if project.data["files"][i].startswith("big/"))
    project.go(int(left_out))
    draw(project)
    assert project._shown[3][left_out]


def test_a_failing_file_glows_red(project):
    def red():
        shot = draw(project)
        pic, r = project._picture(), project.rect()
        xy = project._shown[0][number(project, "gui/w7.py")]
        c = shot.pixelColor(int(r.left() + pic.left() + xy[0]), int(r.top() + pic.top() + xy[1]))
        return c.red() - c.green()

    project.enter(group(project, "gui"))
    project.yaw = project.pitch = 0.0
    project.under = ("group", 0)  # pointed at, it does not turn by itself
    assert red() < 30
    write(project.root, {".pytest_cache/v/cache/lastfailed": '{"gui/w7.py::t": true}'})
    project.data = project.load()
    draw(project)
    project.under = ("group", 0)
    assert red() > 60


# ── what JARVIS says ─────────────────────────────────────────────────────────


@pytest.fixture
def holo(project, monkeypatch):
    from plugins import holo_desk

    monkeypatch.setitem(holo_desk._desk, "window", project.desk)
    monkeypatch.setattr(holo_desk, "is_open", lambda: True)
    monkeypatch.setattr(holo_desk.D, "on_gui", lambda job: job())
    return lambda **p: holo_desk.run({"action": "show", "panel": "project", **p})


def test_it_says_what_a_file_is_tied_to_and_invents_no_test_result(holo, project):
    said = holo(file="base")
    assert project.data["files"][project.file] == "core/base.py"
    assert "It needs: main.py" in said and "No test result was found" in said
    assert "untrusted" in said and str(project.root) not in said
    assert "Kotlin" in said, "whose links are not read"
    assert "no code file called 'zebra.py'" in holo(file="zebra.py")


@pytest.mark.parametrize("name", ["other", ""])
def test_asked_for_another_project_it_turns_to_it(holo, project, monkeypatch, tmp_path, name):
    from plugins import holo_desk

    other = write(tmp_path / "other", {"solo.py": ""})
    monkeypatch.setattr(P, "which", lambda name="": ("Other", str(other)))

    def waits(_seconds):  # what the desk's own timer starts meanwhile
        project.data = project.load()

    monkeypatch.setattr(holo_desk.time, "sleep", waits)
    assert "In front: solo.py" in holo(name=name, file="solo")
    assert project.title == "Other" and project.data["files"] == ["solo.py"]
    draw(project)


def test_only_chosen_projects_are_read(desk, tmp_path, monkeypatch):  # noqa: F811
    from core import projects
    from plugins import holo_desk

    shop = write(tmp_path / "shop", {"a.py": ""})
    monkeypatch.setattr(projects.c, "get_projects", lambda: f"My Shop | {shop}\nTalk | | talk")
    monkeypatch.setattr(projects.c, "get_projects_enabled", lambda: False)
    monkeypatch.setattr(projects.c, "get_workspace_path", lambda: "")
    assert P.which("shop") == ("My Shop", str(shop)) and P.which(str(tmp_path)) == ("", "")
    assert P.which() == ("", "") and "error" in P.ProjectPanel(0, 0).load()
    shown = []
    monkeypatch.setattr(holo_desk, "show", lambda *a, **k: shown.append(a))
    told = holo_desk.run({"action": "show", "panel": "project", "name": str(tmp_path)})
    assert told.startswith("status=failed") and "My Shop" in told and not shown
    assert holo_desk.run({"action": "show", "panel": "project"}).startswith("status=failed")
    monkeypatch.setattr(projects.c, "get_workspace_path", lambda: str(shop))
    assert P.which() == ("My Shop", str(shop))


def test_the_layout_keeps_the_name_and_no_folder(project):
    kept = json.dumps(project.desk._rows())
    assert "project" in kept and str(project.root).replace("\\", "\\\\") not in kept
