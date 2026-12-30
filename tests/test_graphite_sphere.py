"""The centrepiece of the Graphite look, see gui/components/sphere.py."""

import importlib.util
import math
import os
from itertools import combinations
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter

from gui.components.ground import paint_ground
from gui.components.sphere import INNER, SHELL, STATES, Centrepiece
from tests.qt_app import qt_app

_FILE = Path(__file__).resolve().parents[1] / "design" / "variants" / "graphite.py"
_spec = importlib.util.spec_from_file_location("look_graphite", _FILE)
variant = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(variant)

W, H = 640, 650


@pytest.fixture(autouse=True)
def app():
    return qt_app()


def picture(painter=None, state="listening", mode="dark", **values) -> QImage:
    image = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(image)
    (painter or Centrepiece()).paint(p, W, H, variant.palette(mode), state, **values)
    p.end()
    return image


def test_the_shells_have_the_nodes_and_wires_of_the_design():
    assert (len(SHELL[0]), len(SHELL[1])) == (162, 480)
    assert (len(INNER[0]), len(INNER[1])) == (92, 270)
    for x, y, z in SHELL[0] + INNER[0]:
        assert math.isclose(math.hypot(x, y, z), 1.0)


@pytest.mark.parametrize("state", STATES)
def test_the_sphere_keeps_to_its_place(state):
    image = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx, cy, r = Centrepiece.place(W, H)
    Centrepiece()._sphere(
        p, cx, cy, r, variant.palette("dark"), state, 1.0, 5.0, 1.0, (0.28, 0.16), 1.0
    )
    p.end()
    # The outermost specks of dust are a little further out than the rest.
    limit = r * (1.56 if state == "listening" else 1.5)
    painted = [
        math.hypot(x - cx, y - cy)
        for x in range(0, W, 2)
        for y in range(0, H, 2)
        if image.pixelColor(x, y).alpha() > 8
    ]
    assert painted and max(painted) <= limit


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_every_state_has_its_own_shape_without_colour(mode):
    # A still picture without colour, as in low-resource mode.
    cx, cy, r = Centrepiece.place(W, H)
    box = QRectF(cx - 1.4 * r, cy - 1.4 * r, 2.8 * r, 2.8 * r).toRect()
    grey = {
        state: picture(state=state, mode=mode)
        .copy(box)
        .scaled(56, 56, transformMode=Qt.TransformationMode.SmoothTransformation)
        .convertToFormat(QImage.Format.Format_Grayscale8)
        for state in STATES
    }
    for one, other in combinations(STATES, 2):
        different = sum(
            abs(
                grey[one].pixelColor(x, y).red() - grey[other].pixelColor(x, y).red()
            )
            > 12
            for x in range(56)
            for y in range(56)
        )
        assert different > 150, (one, other, different)


@pytest.mark.parametrize("state", STATES)
def test_the_next_picture_prepares_nothing_new(state):
    painter = Centrepiece()
    picture(painter, state, level=0.5, word="WORD", hint="hint")
    made = painter.pictures_made
    for frame in range(1, 20):
        picture(
            painter, state, level=0.5, time=2.4 + frame, turn=frame, word="WORD",
            hint="hint",
        )  # fmt: skip
    # A depth that no node had at first may still need its light.
    assert painter.pictures_made - made <= 2
    before = painter.pictures_made
    picture(painter, state, level=0.5, time=2.4, word="WORD", hint="hint")
    assert painter.pictures_made == before


def test_prepared_pictures_are_sharp_on_a_scaled_display():
    image = QImage(960, 975, QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(1.5)
    painter = Centrepiece()
    p = QPainter(image)
    painter.paint(p, W, H, variant.palette("dark"), "listening")
    p.end()
    assert painter._still.width() == 960


def test_two_widgets_continue_one_grid():
    ground, lines = QColor("#000000"), QColor("#ffffff")

    def grid(width, height, origin):
        image = QImage(width, height, QImage.Format.Format_RGB32)
        p = QPainter(image)
        paint_ground(
            p, QRectF(0, 0, width, height), ground, lines, 1440, origin
        )
        p.end()
        return image

    window = grid(1440, 810, (0, 0))
    part = grid(684, 654, (378, 102))
    assert part == window.copy(378, 102, 684, 654)
    assert window.pixelColor(697, 20) == lines
