"""The ground of the Graphite look: one colour and a still grid."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPoint, QRectF
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QWidget

CELL = 45


def paint_ground(
    painter: QPainter,
    rect: QRectF,
    colour: QColor,
    lines: QColor,
    window_width: float,
    origin: tuple[float, float] = (0.0, 0.0),
) -> None:
    """Fill ``rect`` and draw the part of the window's grid that lies in it.

    ``origin`` is where (0, 0) of the painter lies in the window, so that every
    widget that paints its own ground continues the same grid.
    """
    painter.fillRect(rect, colour)
    first_x = math.floor((window_width - CELL) / 2) - origin[0]
    first_y = -1 - origin[1]
    x = first_x + CELL * math.ceil((rect.left() - first_x) / CELL)
    while x < rect.right():
        painter.fillRect(QRectF(x, rect.top(), 1, rect.height()), lines)
        x += CELL
    y = first_y + CELL * math.ceil((rect.top() - first_y) / CELL)
    while y < rect.bottom():
        painter.fillRect(QRectF(rect.left(), y, rect.width(), 1), lines)
        y += CELL


def place_in_window(widget: QWidget) -> tuple[int, tuple[int, int]]:
    """The window's width and where the widget lies in it, for paint_ground."""
    window = widget.window()
    corner = widget.mapTo(window, QPoint(0, 0))
    return window.width(), (corner.x(), corner.y())
