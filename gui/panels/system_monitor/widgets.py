"""Gauges, load history and facts of the system page, in the Graphite look.

The measures come from ``Gauge``, ``TrendChart`` and ``DetailRows`` in
design/graphite/components/bundle.js and bundle.css.
"""

import math
from collections.abc import Callable

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PyQt6.QtGui import (
    QBrush,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from gui.themes.tokens import C, qcol
from gui.themes.typography import Tracking, TypeScale, Weights, figure_font, ui_font

_THEME_KEYS = ("PRI", "WARM", "GREEN", "GREEN_D", "ACC", "ACC2", "RED", "MUTED_C")


def level_colour(value: float, normal: str) -> str:
    """The colour of a load: its own, then attention, then alarm."""
    if value > 85:
        return C.RED
    if value > 65:
        return C.ACC
    return normal


def level_text(value: float) -> str:
    """The same steps for words, in the tokens that can be read."""
    if value > 85:
        return C.RED_TEXT
    if value > 65:
        return C.ACC_TEXT
    return C.TEXT


def _fit(font: QFont, text: str, width: float, least: int) -> QFont:
    """The font, smaller by whole pixels until the text fits or is ``least``."""
    while (
        font.pixelSize() > least
        and QFontMetricsF(font).horizontalAdvance(text) > width
    ):
        font.setPixelSize(font.pixelSize() - 1)
    return font


class MetricGauge(QWidget):
    """A ring for one reading: name and value inside, one line of detail below.

    ``blend`` runs from ice to gold, as the load history does. ``open_ring`` is
    for a reading without a fixed end; with ``alarm`` off a high one keeps its
    colour. A missing reading is always an open grey ring.
    """

    RING = 96  # with room for the light around the arc
    _RADIUS = 43
    _STROKE = 6
    _TOP = 4

    def __init__(
        self,
        label: str,
        color: str = C.PRI,
        detail: str = "",
        parent=None,
        *,
        theme_token: str | None = None,
        blend: bool = False,
        open_ring: bool = False,
        alarm: bool = True,
        missing: str = "",
    ):
        super().__init__(parent)
        self._label = label
        self._color = color
        # Preserve semantic token identity so custom-painted gauges can follow
        # live theme changes without losing explicit caller-selected colours.
        self._theme_color_key = (
            theme_token
            if theme_token in _THEME_KEYS
            else next((key for key in _THEME_KEYS if getattr(C, key) == color), None)
        )
        self._detail = detail
        self._blend = blend
        self._open_ring = open_ring
        self._alarm = alarm
        self._missing = missing
        self._value = 0.0
        self._display_value = 0.0
        self._text = "--"
        self._available = False  # no reading yet, or none on this computer
        self.setMinimumWidth(64)  # in a small window the ring shrinks
        self.setFixedHeight(self.sizeHint().height())
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._describe()
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(520)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._set_display_value)

    def sizeHint(self) -> QSize:
        return QSize(112, self._TOP + self.RING + 22)

    def apply_jarvis_theme(self) -> None:
        """Refresh cached semantic colour after a global theme transition."""
        if self._theme_color_key:
            self._color = getattr(C, self._theme_color_key)
        self.update()

    def retranslate_painted(self, translate: Callable[[str], str]) -> None:
        """Change the painted words after a live switch of the language."""
        self._label = translate(self._label)
        self._missing = translate(self._missing)
        self._detail = translate(self._detail)
        self._describe()
        self.update()

    def set_value(self, pct: float, text: str, detail: str | None = None):
        v = max(0.0, min(100.0, float(pct)))
        detail = self._detail if detail is None else detail
        if (self._available, self._value, self._text, self._detail) == (
            True,
            v,
            text,
            detail,
        ):
            return
        self._available = True
        self._value = v
        self._text = text
        self._detail = detail
        self._describe()
        self._animation.stop()
        self._animation.setStartValue(self._display_value)
        self._animation.setEndValue(v)
        self._animation.start()
        self.update()

    def set_unavailable(self) -> None:
        """This computer gives no such reading: neutral, not a warning."""
        if self._text == "N/A" and not self._available:
            return
        self._animation.stop()
        self._value = self._display_value = 0.0
        self._text = "N/A"
        self._available = False
        self._describe()
        self.update()

    def _set_display_value(self, value):
        self._display_value = float(value)
        self.update()

    def _describe(self) -> None:
        self.setAccessibleName(self._label)
        self.setAccessibleDescription(f"{self._text} {self._line_below()}".strip())

    def _line_below(self) -> str:
        return self._missing if self._text == "N/A" else self._detail

    def _arc_brush(self, centre: QPointF, colour: str) -> QBrush:
        if not self._blend or colour != self._color:
            return QBrush(qcol(colour))
        # Clockwise from the top the angle of a conical gradient runs from 1 to
        # 0. The last step keeps the round start of the arc in ice.
        blend = QConicalGradient(centre, 90)
        for place, stop in (
            (1.0, C.PRI),
            (0.68, C.WARM),
            (0.0601, C.WARM),
            (0.06, C.PRI),
            (0.0, C.PRI),
        ):
            blend.setColorAt(place, qcol(stop))
        return QBrush(blend)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        size = min(self.RING, width)
        scale = size / self.RING
        stroke = self._STROKE * scale
        centre = QPointF(width / 2, self._TOP + size / 2)
        radius = self._RADIUS * scale
        ring = QRectF(
            centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius
        )
        is_open = self._open_ring or not self._available

        def pen(brush: QBrush, wide: float) -> QPen:
            return QPen(
                brush, wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
            )

        p.setPen(pen(QBrush(qcol(C.TRACK)), stroke))
        if is_open:
            p.drawArc(ring, -137 * 16, round(-0.74 * 360 * 16))
        else:
            p.drawEllipse(ring)

        progress = max(0.0, min(100.0, self._display_value))
        if progress > 0:
            colour = (
                level_colour(self._value, self._color) if self._alarm else self._color
            )
            span = -round(360 * progress * 16 / 100)
            brush = self._arc_brush(centre, colour)
            for wide, strength in ((15, 0.06), (12, 0.08), (9, 0.12)):
                p.setOpacity(strength)
                p.setPen(pen(brush, wide * scale))
                p.drawArc(ring, 90 * 16, span)
            p.setOpacity(1)
            p.setPen(pen(brush, stroke))
            p.drawArc(ring, 90 * 16, span)

        def centred(font: QFont, colour: str, middle: float, text: str) -> None:
            p.setFont(font)
            p.setPen(qcol(colour))
            p.drawText(
                QRectF(0, middle - 14, width, 28), Qt.AlignmentFlag.AlignCenter, text
            )

        inside = 2 * radius - stroke - 12
        centred(
            _fit(ui_font(TypeScale.SECONDARY), self._label, inside * 0.92, 10),
            C.TEXT_MED,
            centre.y() - 13.5,
            self._label,
        )
        figure = TypeScale.FIGURE if len(self._text) <= 4 else 17
        centred(
            _fit(figure_font(figure, Weights.DEMIBOLD), self._text, inside, 11),
            C.TEXT_DIM if self._text in ("N/A", "--") else C.WHITE,
            centre.y() + 9.5,
            self._text,
        )

        # In a narrow panel a whole fact goes before one is cut in half.
        facts = self._line_below().split(" · ")
        font = figure_font(TypeScale.DATA)
        while True:
            below = " · ".join(facts)
            font = _fit(font, below, width - 2, TypeScale.MICRO)
            metrics = QFontMetricsF(font)
            if len(facts) == 1 or metrics.horizontalAdvance(below) <= width:
                break
            facts.pop()
        below = metrics.elidedText(below, Qt.TextElideMode.ElideRight, width)
        # The gap of an open ring lets the line come closer.
        bottom = self._TOP + size + (7 if is_open else 14)
        centred(font, C.TEXT_DIM, bottom, below)
        p.end()


class MetricTrendChart(QWidget):
    """The last minute as a line whose colour is its height, ice to gold.

    The second series is dashed and grey. With ``load`` off the values are
    traffic, not load: the line stays ice and never warns.
    """

    KEPT = 30  # samples, one every two seconds

    def __init__(
        self,
        title: str,
        empty_text: str,
        memory_label: str,
        parent=None,
        *,
        primary_label: str = "CPU",
        times: tuple[str, str, str] = ("60s", "30s", "Now"),
        load: bool = True,
    ):
        super().__init__(parent)
        self._title = title
        self._empty_text = empty_text
        self._memory_label = memory_label
        self._primary_label = primary_label
        self._times = times
        self._load = load
        self._samples: list[tuple[float, float]] = []
        self.setAccessibleName(title)
        self.setMinimumHeight(96)  # where the window is low
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(200, 128)

    def retranslate_painted(self, translate: Callable[[str], str]) -> None:
        """Change the painted words after a live switch of the language."""
        self._title = translate(self._title)
        self._empty_text = translate(self._empty_text)
        self._primary_label = translate(self._primary_label)
        self._memory_label = translate(self._memory_label)
        self._times = tuple(translate(text) for text in self._times)
        self.setAccessibleName(self._title)
        self.update()

    def set_values(self, cpu: float, memory: float):
        sample = (
            max(0.0, min(100.0, float(cpu))),
            max(0.0, min(100.0, float(memory))),
        )
        self._samples.append(sample)
        del self._samples[: -self.KEPT]
        self.update()

    def averages(self) -> tuple[float, float]:
        """Of the samples shown; zero without any."""
        count = len(self._samples) or 1
        first, second = (sum(sample[i] for sample in self._samples) for i in (0, 1))
        return first / count, second / count

    def _level(self, value: float, normal: str) -> str:
        return level_colour(value, normal) if self._load else normal

    def _paint_head(self, p: QPainter, first: str, second: str) -> float:
        """Title and legend, on two lines if they need it; returns the height."""
        title_font = ui_font(
            TypeScale.PANEL_TITLE, Weights.MEDIUM, Tracking.PANEL_TITLE
        )
        font = ui_font(TypeScale.SECONDARY)
        metrics = QFontMetricsF(font)
        labels = (self._primary_label, self._memory_label)
        legend = sum(19 + metrics.horizontalAdvance(label) for label in labels) + 12
        room = self.width() - QFontMetricsF(title_font).horizontalAdvance(self._title)
        two_lines = room < legend + 12
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        p.setFont(title_font)
        p.setPen(qcol(C.TEXT_MED))
        p.drawText(QRectF(0, 0, self.width(), 16), left, self._title)

        p.setFont(font)
        x = 0.0 if two_lines else self.width() - legend
        middle = 27.0 if two_lines else 8.0
        styles = (Qt.PenStyle.SolidLine, Qt.PenStyle.DashLine)
        for label, colour, style in zip(labels, (first, second), styles):
            swatch = QPen(qcol(colour), 2, style, Qt.PenCapStyle.FlatCap)
            if style == Qt.PenStyle.DashLine:
                swatch.setDashPattern([2.5, 1.5])
            p.setPen(swatch)
            p.drawLine(QPointF(x, middle), QPointF(x + 14, middle))
            advance = metrics.horizontalAdvance(label)
            p.setPen(qcol(C.TEXT_DIM))
            p.drawText(QRectF(x + 19, middle - 8, advance + 2, 16), left, label)
            x += 19 + advance + 12
        return 45.0 if two_lines else 26.0

    def _curve(self, plot: QRectF, index: int) -> list[QPointF]:
        """One point for each sample; the newest stands at the right edge."""
        step = (plot.width() - 6) / (self.KEPT - 1)
        newest = len(self._samples) - 1
        return [
            QPointF(
                plot.right() - 5 - step * (newest - i),
                plot.top() + 4 + (plot.height() - 8) * (1 - sample[index] / 100),
            )
            for i, sample in enumerate(self._samples)
        ]

    @staticmethod
    def _smooth(points: list[QPointF]) -> QPainterPath:
        path = QPainterPath(points[0])
        for before, point in zip(points, points[1:]):
            half = (before.x() + point.x()) / 2
            path.cubicTo(
                QPointF(half, before.y()), QPointF(half, point.y()), point
            )
        return path

    def _height_brush(self, plot: QRectF, colour: str, fades: bool) -> QBrush:
        """Ice at the foot of the plot, gold from the middle; or one colour."""
        blend = QLinearGradient(plot.bottomLeft(), plot.topLeft())
        rising = self._load and colour in (C.PRI, C.WARM)
        low, high = (C.PRI, C.WARM) if rising else (colour, colour)
        for place, stop in ((0, low), (0.38, low), (0.52, high), (1, high)):
            alpha = 0.03 + 0.39 * place if fades else 1
            blend.setColorAt(place, qcol(stop, round(255 * alpha)))
        return QBrush(blend)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now, second_now = self._samples[-1] if self._samples else (0.0, 0.0)
        rest = C.WARM if self._load and now > 45 else C.PRI
        colour = self._level(now, rest)
        second = self._level(second_now, C.TEXT_DIM)
        top = self._paint_head(p, colour, second)

        plot = QRectF(0, top, self.width(), self.height() - top - 21)
        line = qcol(C.BORDER_A)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(line, 1))
        p.drawRect(plot.adjusted(0.5, 0.5, -0.5, -0.5))
        p.setOpacity(0.6)
        for share in (0.25, 0.5, 0.75):
            y = math.floor(plot.top() + plot.height() * share) + 0.5
            p.drawLine(QPointF(plot.left() + 1, y), QPointF(plot.right() - 1, y))
        x = math.floor(plot.center().x()) + 0.5
        p.drawLine(QPointF(x, plot.top() + 1), QPointF(x, plot.bottom() - 1))
        p.setOpacity(1)

        p.setFont(ui_font(TypeScale.DATA))
        p.setPen(qcol(C.TEXT_DIM))
        for text, side in zip(
            self._times,
            (
                Qt.AlignmentFlag.AlignLeft,
                Qt.AlignmentFlag.AlignHCenter,
                Qt.AlignmentFlag.AlignRight,
            ),
        ):
            p.drawText(
                QRectF(0, plot.bottom() + 6, self.width(), 15),
                side | Qt.AlignmentFlag.AlignVCenter,
                text,
            )

        if len(self._samples) < 2:
            p.drawText(
                plot.adjusted(6, 4, -6, -4),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._empty_text,
            )
            p.end()
            return

        points = self._curve(plot, 0)
        curve = self._smooth(points)
        area = QPainterPath(curve)
        area.lineTo(points[-1].x(), plot.bottom() - 1)
        area.lineTo(points[0].x(), plot.bottom() - 1)
        area.closeSubpath()
        p.fillPath(area, self._height_brush(plot, colour, fades=True))

        dashes = QPen(qcol(second), 1.6)
        dashes.setCapStyle(Qt.PenCapStyle.FlatCap)
        dashes.setDashPattern([4 / 1.6, 3 / 1.6])
        p.setPen(dashes)
        p.drawPath(self._smooth(self._curve(plot, 1)))

        p.setPen(
            QPen(
                self._height_brush(plot, colour, fades=False),
                2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
        )
        p.drawPath(curve)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcol(colour))
        p.drawEllipse(points[-1], 4, 4)
        p.end()


class _Value(QLabel):
    """A value at the right edge; a long one is shortened, whole in the tooltip."""

    def __init__(self):
        super().__init__("--")
        self.setFont(figure_font(TypeScale.SECONDARY))
        self.setMinimumWidth(1)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        shown = QFontMetricsF(self.font()).elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width()
        )
        whole = "" if shown == self.text() else self.text()
        if self.toolTip() != whole:
            self.setToolTip(whole)
        p.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            shown,
        )
        p.end()


class DetailRows(QWidget):
    """Facts to read off: the name on the left, the value on the right.

    The rows move together a little where the window is low.
    No style here sets a background: a tooltip would inherit it and have none.
    """

    _ROW, _LOW_ROW = 21, 18

    def __init__(self, rows: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.names: dict[str, QLabel] = {}
        self._values: dict[str, _Value] = {}
        for key, name in rows:
            label = QLabel(name)
            label.setFont(ui_font(TypeScale.SECONDARY))
            label.setStyleSheet(f"color:{C.TEXT_DIM};")
            value = _Value()
            for widget in (label, value):
                widget.setMinimumHeight(self._LOW_ROW)
                widget.setMaximumHeight(self._ROW)
            # Each value takes what its own name leaves.
            line = QHBoxLayout()
            line.setSpacing(12)
            line.addWidget(label)
            line.addWidget(value, 1)
            column.addLayout(line)
            self.names[key] = label
            self._values[key] = value
            self.set_value(key, "--", C.TEXT_DIM)

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), self._ROW * len(self._values))

    def minimumSizeHint(self) -> QSize:
        return QSize(super().minimumSizeHint().width(), self._LOW_ROW * len(self._values))

    def text(self, key: str) -> str:
        return self._values[key].text()

    def set_value(self, key: str, text: str, colour: str | None = None) -> None:
        value = self._values[key]
        value.setText(text)
        style = f"color:{colour or C.TEXT};"
        if value.styleSheet() != style:
            value.setStyleSheet(style)
