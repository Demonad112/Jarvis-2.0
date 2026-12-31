"""The frame of the window in the Graphite look: panels, their tabs, the parts
of the header and of the message field.

The measures come from ``Panel``, ``Tabs``, ``ConnectionTag``, ``IconButton``,
``Header``, ``ControlMode`` and ``Composer`` in design/graphite/components/bundle.js and bundle.css.
Everything painted here reads its colours when it paints, so a change of the
theme or the accent needs no restyling.
"""

from __future__ import annotations

import html
import math
from collections.abc import Sequence

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QCursor,
    QFont,
    QFontMetricsF,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTabBar,
    QTabWidget,
    QWidget,
)

from core.runtime_paths import PATHS
from gui.themes.tokens import C, Focus, Radius, mix, qcol
from gui.themes.typography import Tracking, TypeScale, Weights, ui_font

ICONS = PATHS.resource_root / "assets" / "icons"
HEADER_HEIGHT = 54
FOOTER_HEIGHT = 34
FRAME_PAD, FRAME_PAD_NARROW = 28, 12  # window edge to header, panels, footer words
FRAME_GAP, FRAME_GAP_NARROW = 20, 12  # between header, panels and footer
NARROW = 1200  # below this window width


def tinted(name: str, colour: str, size: int, ratio: float = 1.0) -> QPixmap:
    """A line icon from assets/icons in one colour."""
    picture = QIcon(str(ICONS / name)).pixmap(QSize(size, size), ratio)
    painter = QPainter(picture)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(picture.rect(), qcol(colour))
    painter.end()
    return picture


def surface_qss(selector: str) -> str:
    """Header and panels: ``panel-hi`` to ``panel``, one outline, 14px corners."""
    return (
        f"{selector} {{ background: {C.PANEL}; "  # what the gradient ends in
        f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
        f"stop:0 {C.PANEL_HI}, stop:0.62 {C.PANEL}, stop:1 {C.PANEL}); "
        f"border: 1px solid {C.BORDER}; border-radius: {Radius.LG}px; }}"
    )


# ── The light of the sphere ──────────────────────────────────────────────────

_SIGMA = 9.0  # of the design's 18px blur
_REACH = 20
_STRENGTH = 0.055  # a 3.5px wide line at 34%, spread by that blur


def paint_spill(
    painter: QPainter, x: float, direction: int, top: float, height: float, colour: str
) -> None:
    """The faint light beside a lit edge, from ``x`` to one side (-1 or 1)."""
    for step in range(_REACH):
        alpha = 255 * _STRENGTH * math.exp(-((step / _SIGMA) ** 2) / 2)
        fade = QLinearGradient(0, top - _SIGMA, 0, top + height + _SIGMA)
        for place, share in ((0, 0), (0.08, 1), (0.92, 1), (1, 0)):
            fade.setColorAt(place, qcol(colour, round(alpha * share)))
        left = x + step if direction > 0 else x - step - 1
        painter.fillRect(
            QRectF(left, top - _SIGMA, 1, height + 2 * _SIGMA), fade
        )


class SidePanel(QWidget):
    """A side panel with its tabs on top and light on the edge that faces the
    sphere: gold on the readings, ice on the conversation."""

    MARGINS = (17, 15, 17, 17)  # with the outline
    RULE = 65  # the line under the tabs
    _LIGHT = {"right": "WARM", "left": "PRI_DIM"}

    def __init__(self, name: str, lit: str):
        super().__init__()
        self.setObjectName(name)
        self.lit = lit
        self.line_through: QWidget | None = None  # a row on a line of its own
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.restyle()

    def restyle(self) -> None:
        self.setStyleSheet(surface_qss(f"QWidget#{self.objectName()}"))

    def light(self) -> tuple[float, float, str]:
        """Where the lit part of the edge begins, how long it is, its colour."""
        height = self.height()
        return 0.27 * height, 0.46 * height, getattr(C, self._LIGHT[self.lit])

    def paintEvent(self, _):
        p = QPainter(self)
        width = self.width()
        p.fillRect(QRectF(1, self.RULE, width - 2, 1), qcol(C.BORDER))
        if self.line_through is not None:
            row = self.line_through
            y = row.mapTo(self, row.rect().center()).y()
            p.fillRect(QRectF(1, y, width - 2, 1), qcol(C.BORDER))

        edge = QLinearGradient(0.22 * width, 0, 0.78 * width, 0)
        edge.setColorAt(0, qcol(C.EDGE, 0))
        edge.setColorAt(0.5, qcol(C.EDGE))
        edge.setColorAt(1, qcol(C.EDGE, 0))
        p.fillRect(QRectF(0.22 * width, 0, 0.56 * width, 1), edge)

        top, height, colour = self.light()
        right = self.lit == "right"
        paint_spill(p, width if right else 0, -1 if right else 1, top, height, colour)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        line = QLinearGradient(0, top, 0, top + height)
        line.setColorAt(0, qcol(colour, 0))
        line.setColorAt(0.5, qcol(colour))
        line.setColorAt(1, qcol(colour, 0))
        p.fillRect(QRectF(width - 1.5 if right else 0, top, 1.5, height), line)
        p.end()


# ── Tabs ─────────────────────────────────────────────────────────────────────


class TrayTabs(QTabBar):
    """The tabs of a side panel: short names in a tray that fills its width.

    They are equally wide where the names allow it. The icons go first when
    the names need the room, and after that Qt's scroll buttons appear.
    """

    HEIGHT = 36
    _ICON = 15
    _GAP = 7

    def __init__(self, icons: Sequence[str]):
        super().__init__()
        self._icons = tuple(icons)
        self._pixmaps: dict[tuple[str, str, float], QPixmap] = {}
        self.setDrawBase(False)
        self.setExpanding(True)
        self.setUsesScrollButtons(True)
        # Full names: if the panel gets narrow, Qt shows its scroll buttons
        # instead of replacing the end of a name with an ellipsis.
        self.setElideMode(Qt.TextElideMode.ElideNone)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    @staticmethod
    def _font(selected: bool) -> QFont:
        weight = Weights.DEMIBOLD if selected else Weights.MEDIUM
        return ui_font(TypeScale.TAB, weight, Tracking.TAB)

    def _words(self, index: int) -> float:
        return QFontMetricsF(self._font(True)).horizontalAdvance(self.tabText(index))

    def _needed(self, index: int, icons: bool) -> int:
        """Width of a tab with 8px beside its name and its share of the tray."""
        outer = 2 * int(index == 0) + 2 * int(index == self.count() - 1)
        icon = self._ICON + self._GAP if icons else 0
        return math.ceil(self._words(index)) + icon + 16 + 4 + outer

    def shows_icons(self) -> bool:
        return (
            sum(self._needed(index, True) for index in range(self.count()))
            <= self.width()
        )

    def tabSizeHint(self, index: int) -> QSize:
        return QSize(self._needed(index, self.shows_icons()), self.HEIGHT)

    def sizeHint(self) -> QSize:
        parent = self.parentWidget()
        return QSize(parent.width() if parent else 200, self.HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.HEIGHT)

    def _box(self, index: int) -> QRectF:
        """The raised part of a tab: 3px from the tray, 2px from the next."""
        left = 4 if index == 0 else 1
        right = 4 if index == self.count() - 1 else 1
        return QRectF(self.tabRect(index)).adjusted(left, 4, -right, -4)

    def _pixmap(self, name: str, colour: str) -> QPixmap:
        key = (name, colour, self.devicePixelRatioF())
        if key not in self._pixmaps:
            self._pixmaps[key] = tinted(name, colour, self._ICON, key[2])
        return self._pixmaps[key]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tray = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcol(C.BORDER)))
        p.setBrush(qcol(C.PANEL2))
        p.drawRoundedRect(tray, Radius.MD - 0.5, Radius.MD - 0.5)
        p.setClipRect(tray.adjusted(1, 1, -1, -1))
        hovered = (
            self.tabAt(self.mapFromGlobal(QCursor.pos())) if self.underMouse() else -1
        )
        icons = self.shows_icons()
        for index in range(self.count()):
            box = self._box(index)
            selected = index == self.currentIndex()
            if selected:
                shape = box.adjusted(0.5, 0.5, -0.5, -0.5)
                p.setPen(QPen(qcol(C.BORDER_B)))
                p.setBrush(qcol(C.PANEL3))
                p.drawRoundedRect(shape, Radius.FIELD - 0.5, Radius.FIELD - 0.5)
                if self.hasFocus():
                    p.setPen(QPen(qcol(C.FOCUS), Focus.RING_WIDTH))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(shape, Radius.FIELD - 0.5, Radius.FIELD - 0.5)
            colour = C.WHITE if selected else C.TEXT if index == hovered else C.TEXT_DIM
            font = self._font(selected)
            words = QFontMetricsF(font).horizontalAdvance(self.tabText(index))
            icon = self._ICON + self._GAP if icons and index < len(self._icons) else 0
            x = box.center().x() - (words + icon) / 2
            if icon:
                p.drawPixmap(
                    QPointF(round(x), round(box.center().y() - self._ICON / 2)),
                    self._pixmap(self._icons[index], colour),
                )
            p.setFont(font)
            p.setPen(qcol(colour))
            p.drawText(
                QRectF(x + icon, box.top(), words + 2, box.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.tabText(index),
            )
        p.end()


class PanelTabs(QTabWidget):
    """The pages of a side panel under a ``TrayTabs``."""

    def __init__(self, icons: Sequence[str]):
        super().__init__()
        self.setObjectName("PanelTabs")
        self.setTabBar(TrayTabs(icons))
        self.setUsesScrollButtons(True)
        self.setElideMode(Qt.TextElideMode.ElideNone)

    def qss(self) -> str:
        # Named, because tabs inside a page would inherit the room at the top.
        room = SidePanel.RULE + 1 - SidePanel.MARGINS[1] - TrayTabs.HEIGHT
        return (
            f"QTabWidget#PanelTabs::pane {{ border: 0; background: transparent; "
            f"padding-top: {room}px; }}"
        )


# ── Header and footer ────────────────────────────────────────────────────────


class ShortLabel(QLabel):
    """One line that ends in "…" where the room ends, and then has the whole
    text as its tooltip."""

    def __init__(self, text: str = "", font: QFont | None = None, token: str = "TEXT"):
        super().__init__(text)
        self._token = token
        self._note = ""
        self._cut = False
        if font is not None:
            self.setFont(font)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)

    def set_note(self, note: str) -> None:
        """What the tooltip says besides a shortened text."""
        self._note = note
        self._explain(self._cut)

    def _explain(self, cut: bool) -> None:
        self._cut = cut
        tip = "\n".join(filter(None, (self.text() if cut else "", self._note)))
        if "<" in tip:  # a goal or a file name with tags in it
            tip = f"<qt>{html.escape(tip)}</qt>".replace("\n", "<br>")
        if self.toolTip() != tip:
            self.setToolTip(tip)

    def _room(self) -> QRectF:
        return QRectF(self.contentsRect())

    def _colour(self) -> str:
        return getattr(C, self._token)

    def sizeHint(self) -> QSize:
        words = QFontMetricsF(self.font()).horizontalAdvance(self.text())
        extra = self.width() - self._room().width()
        return QSize(math.ceil(words + extra) + 1, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(min(24, self.sizeHint().width()), self.sizeHint().height())

    def _paint_words(self, p: QPainter) -> None:
        room = self._room()
        shown = QFontMetricsF(self.font()).elidedText(
            self.text(), Qt.TextElideMode.ElideRight, room.width() + 0.5
        )
        self._explain(shown != self.text())
        p.setFont(self.font())
        p.setPen(qcol(self._colour()))
        p.drawText(room, self.alignment() | Qt.AlignmentFlag.AlignVCenter, shown)

    def paintEvent(self, _):
        p = QPainter(self)
        self._paint_words(p)
        p.end()


class Tag(ShortLabel):
    """A dot or an icon and a few words in capitals, on a pill or bare."""

    HEIGHT = 24

    def __init__(self, *, pill: bool = True, icon: str = ""):
        size = TypeScale.DATA if pill else TypeScale.SECONDARY
        weight = Weights.REGULAR if icon or not pill else Weights.MEDIUM
        super().__init__(font=ui_font(size, weight, Tracking.TAB))
        self._pill = pill
        self._icon = icon
        self.dot = "TEXT_DIM"
        self._token = "TEXT_MED"
        self._fill = "PANEL2"
        if pill:
            self.setFixedHeight(self.HEIGHT)

    def show_state(self, text: str, dot: str, words: str, fill: str = "PANEL2") -> None:
        """The words, and the names of the colour tokens they are drawn in."""
        if (text, dot, words, fill) == (self.text(), self.dot, self._token, self._fill):
            return
        self.dot, self._token, self._fill = dot, words, fill
        self.setText(text)
        self.updateGeometry()
        self.update()

    def _room(self) -> QRectF:
        side = 10 if self._pill else 0
        mark = 18 if self._icon else 14 if self._pill else 15
        return QRectF(self.rect()).adjusted(side + mark, 0, -side, 0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle = self.height() / 2
        side = 10 if self._pill else 0
        if self._pill:
            line = (
                C.BORDER_A if self._icon else mix(C.PANEL_HI, getattr(C, self.dot), 0.36)
            )
            p.setPen(QPen(qcol(line)))
            p.setBrush(qcol(getattr(C, self._fill)))
            shape = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            p.drawRoundedRect(shape, shape.height() / 2, shape.height() / 2)
        if self._icon:
            picture = tinted(self._icon, self._colour(), 13, self.devicePixelRatioF())
            p.drawPixmap(QPointF(side, round(middle - 6.5)), picture)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcol(getattr(C, self.dot)))
            p.drawEllipse(QPointF(side + 3.5, middle), 3.5, 3.5)
        self._paint_words(p)
        p.end()


class IconButton(QPushButton):
    """A button that is only a picture: grey, white when pointed at or on.

    ``tone`` names a colour token for a picture that says something, such as
    red for stop. ``danger`` fills the button with red under the pointer.
    """

    def __init__(
        self,
        icon: str,
        name: str,
        *,
        size: tuple[int, int] = (32, 32),
        glyph: int = 16,
        tone: str = "",
        danger: bool = False,
        pill: bool = False,
    ):
        super().__init__()
        self.icon_name = icon
        self.tone = tone
        self._glyph = glyph
        self._danger = danger
        self._pill = pill
        self.setFixedSize(*size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # A click leaves the keyboard where it was, as in the message field.
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.set_name(name)
        self.restyle()

    def set_name(self, name: str, tip: str = "") -> None:
        """What is read out, and the tooltip if it says more."""
        self.setToolTip(tip or name)
        self.setAccessibleName(name)

    def show_icon(self, icon: str, tone: str = "") -> None:
        if (icon, tone) != (self.icon_name, self.tone):
            self.icon_name, self.tone = icon, tone
            self.restyle()
            self.update()

    def restyle(self) -> None:
        radius = self.height() // 2 if self._pill else Radius.FIELD
        fill = C.PANEL2 if self._pill else "transparent"
        line = C.BORDER_A if self._pill else "transparent"
        hover = C.RED if self._danger else C.PANEL3
        toned = getattr(C, self.tone.removesuffix("_TEXT")) if self.tone else C.BORDER_H
        self.setStyleSheet(
            f"QPushButton {{ background: {fill}; border: 1px solid {line}; "
            f"border-radius: {radius}px; padding: 0; }}"
            f"QPushButton:checked {{ background: {C.PANEL3}; border-color: {C.BORDER_B}; }}"
            f"QPushButton:hover {{ background: {hover}; "
            f"border-color: {toned if self._pill else 'transparent'}; }}"
            f"QPushButton:pressed {{ background: {C.RED if self._danger else C.PRI_GHO}; }}"
            f"QPushButton:focus {{ border: {Focus.RING_WIDTH}px solid {C.FOCUS}; }}"
            f"QPushButton::menu-indicator {{ image: none; width: 0; }}"
        )

    def _colour(self) -> str:
        if not self.isEnabled():
            return C.TEXT_DIM
        if self._danger and (self.underMouse() or self.isDown()):
            return C.ON_STATUS
        if self.tone:
            return getattr(C, self.tone)
        if self.underMouse() or self.isChecked() or self.isDown():
            return C.WHITE
        return C.TEXT_MED

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        size = self._glyph
        place = QPointF(
            round((self.width() - size) / 2), round((self.height() - size) / 2)
        )
        p.drawPixmap(
            place, tinted(self.icon_name, self._colour(), size, self.devicePixelRatioF())
        )
        p.end()


# ── Conversation ─────────────────────────────────────────────────────────────


class ModePill(QPushButton):
    """How far JARVIS may use the mouse and keyboard; a click opens its menu.

    In a narrow panel the words before the colon go, never the choice."""

    _MARK = 21  # the lock and its gap

    def __init__(self):
        super().__init__()
        self.setFixedHeight(28)
        self.setFont(ui_font(TypeScale.SECONDARY))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.restyle()

    def restyle(self) -> None:
        self.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0; }")

    def _needs(self, text: str) -> int:
        words = QFontMetricsF(self.font()).horizontalAdvance(text)
        return math.ceil(words) + self._MARK + 26

    def shown_text(self) -> str:
        text = self.text()
        return text if self._needs(text) <= self.width() else text.split(": ")[-1]

    def sizeHint(self) -> QSize:
        return QSize(self._needs(self.text()), 28)

    def minimumSizeHint(self) -> QSize:
        return QSize(self._needs(self.text().split(": ")[-1]), 28)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lively = self.underMouse() or self.isDown()
        text = self.shown_text()
        width = min(self.width(), self._needs(text))
        shape = QRectF((self.width() - width) / 2, 0, width, 28)
        shape.adjust(0.5, 0.5, -0.5, -0.5)
        ring = self.hasFocus()
        p.setPen(
            QPen(qcol(C.FOCUS), Focus.RING_WIDTH)
            if ring
            else QPen(qcol(C.BORDER_H if lively else C.BORDER_A))
        )
        p.setBrush(qcol(C.PANEL2))
        p.drawRoundedRect(shape, shape.height() / 2, shape.height() / 2)
        colour = C.WHITE if lively else C.TEXT_MED
        p.drawPixmap(
            QPointF(round(shape.left() + 12), 7),
            tinted("lock.svg", colour, 14, self.devicePixelRatioF()),
        )
        p.setFont(self.font())
        p.setPen(qcol(colour))
        p.drawText(
            shape.adjusted(12 + self._MARK, 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
        p.end()


class ComposerFrame(QFrame):
    """The frame of the message field; its outline follows the keyboard."""

    def __init__(self):
        super().__init__()
        self.setObjectName("ChatComposer")
        self.setFixedHeight(44)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        inside = self.focusWidget()
        typing = inside is not None and inside.hasFocus()
        p.setPen(QPen(qcol(C.PRI_DIM if typing else C.BORDER_A)))
        p.setBrush(qcol(C.PANEL2))
        shape = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.drawRoundedRect(shape, Radius.FIELD - 0.5, Radius.FIELD - 0.5)
        p.end()


def chip_qss(selector: str) -> str:
    """A fact that goes with the next message: goal, screenshot, file."""
    return (
        f"{selector} {{ background: {C.PRI_GHO}; color: {C.ACCENT_TEXT}; "
        f"border: 1px solid {C.PRI_DIM}; border-radius: {Radius.FIELD}px; }}"
    )
