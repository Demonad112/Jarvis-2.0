"""One style sheet for the controls inside dialogs, settings pages and the
small windows, after ``Button``, ``CompactButton``, ``Input``, ``Select``,
``Menu`` and ``ConfirmBanner`` in design/graphite/components/bundle.css.

A window sets ``controls_qss()`` once and its buttons, fields, lists and
switches follow. A button that is more than a plain one says so with ``set_kind``.
"""

from __future__ import annotations

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QLabel, QPushButton, QWidget

from core.runtime_paths import PATHS
from gui.themes.styles import glass_rgba
from gui.themes.tokens import C, Focus, Radius, mix, primary_fill
from gui.themes.typography import FONT_UI, Tracking, TypeScale, Weights, ui_font

_ICONS = PATHS.resource_root / "assets" / "icons"


def _picture(name: str) -> str:
    return f"url('{(_ICONS / name).as_posix()}')"


def set_kind(button: QPushButton, name: str) -> QPushButton:
    """What a button is: ``primary`` (one in view), ``ghost`` (the way out),
    ``danger``, ``success``, ``quiet-danger`` (red words only), ``link`` or
    ``compact`` (the small one of panels and toolbars)."""
    button.setProperty("kind", name)
    style = button.style()
    if style is not None:
        style.unpolish(button)
        style.polish(button)
    return button


def surface(opacity: int = 100) -> str:
    """``panel-hi`` to ``panel``, the ground of cards, as a QSS value."""
    if opacity >= 100:
        top, end = C.PANEL_HI, C.PANEL
    else:
        top, end = glass_rgba(C.PANEL_HI, opacity), glass_rgba(C.PANEL, opacity)
    return (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1, "
        f"stop:0 {top}, stop:0.62 {end}, stop:1 {end})"
    )


def card_qss(selector: str, opacity: int = 100) -> str:
    """A surface for one subject. No card inside a card: use ``part_qss``."""
    return (
        f"{selector} {{ background:{surface(opacity)}; border:1px solid {C.BORDER};"
        f" border-radius:{Radius.LG}px; }}"
    )


def part_qss(selector: str) -> str:
    """A part of a card, separated by a line above it."""
    return (
        f"{selector} {{ background:transparent; border:0;"
        f" border-top:1px solid {C.BORDER}; border-radius:0; }}"
    )


def float_qss(selector: str, line: str = "BORDER_B", radius: int = Radius.LG) -> str:
    """A solid surface that floats over the window or over other programs."""
    return (
        f"{selector} {{ background:{C.PANEL}; border:1px solid {getattr(C, line)};"
        f" border-radius:{radius}px; }}"
    )


def note_qss(selector: str = "QLabel") -> str:
    """A quiet box with a hint in it."""
    return (
        f"{selector} {{ background:{C.PANEL2}; color:{C.TEXT_MED};"
        f" border:1px solid {C.BORDER}; border-radius:{Radius.FIELD}px;"
        f" padding:8px 12px; }}"
    )


def _rules() -> list[tuple[str, str]]:
    field = (
        f"background:{C.PANEL2}; color:{C.WHITE}; border:1px solid {C.BORDER_A};"
        f" border-radius:{Radius.FIELD}px; selection-background-color:{C.PRI_GHO};"
        f" selection-color:{C.WHITE}; placeholder-text-color:{C.TEXT_DIM};"
    )
    steppers = "QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit, QDateTimeEdit"
    texts = "QTextEdit, QPlainTextEdit, QTextBrowser"
    lists = "QListWidget, QTreeWidget, QTableWidget"

    def button(name: str, fill: str, words: str, line: str, over: str) -> list:
        selector = f'QPushButton[kind="{name}"]'
        return [
            (selector, f"background:{fill}; color:{words}; border-color:{line};"),
            (f"{selector}:hover", over),
            (
                f"{selector}:disabled",
                f"background:{C.PANEL}; color:{C.TEXT_DIM}; border-color:{C.BORDER};",
            ),
            (f"{selector}:focus", f"border:{Focus.RING_WIDTH}px solid {C.WHITE};"),
        ]

    fill = primary_fill()
    rules = [
        # Buttons
        (
            "QPushButton",
            f"background:{C.PANEL2}; color:{C.TEXT}; border:1px solid {C.BORDER_B};"
            f" border-radius:{Radius.MD}px; padding:8px 16px;"
            f" font-family:'{FONT_UI}'; font-size:{TypeScale.SECONDARY}px; font-weight:600;",
        ),
        ("QPushButton:hover", f"background:{C.PANEL3}; border-color:{C.PRI_DIM};"),
        ("QPushButton:pressed", f"background:{C.PRI_GHO}; color:{C.TEXT};"),
        (
            "QPushButton:checked",
            f"background:{C.PRI_GHO}; color:{C.ACCENT_TEXT}; border-color:{C.PRI};",
        ),
        (
            "QPushButton:disabled",
            f"background:{C.PANEL}; color:{C.TEXT_DIM}; border-color:{C.BORDER};",
        ),
        # In a dialog: the answer that Enter gives.
        ("QPushButton:default", f"background:{C.PANEL3}; color:{C.WHITE};"),
        ("QPushButton:focus", f"border:{Focus.RING_WIDTH}px solid {C.FOCUS};"),
        *button(
            "primary", fill, C.ON_PRI, C.PRI_DIM,
            f"background:{mix(fill, C.WHITE, 0.18)}; border-color:{C.PRI};",
        ),
        *button(
            "danger", C.RED, C.ON_STATUS, C.RED,
            f"background:{C.RED}; border-color:{C.WHITE};",
        ),
        *button(
            "success", C.GREEN_D, C.ON_STATUS, C.GREEN,
            f"background:{C.GREEN_D}; border-color:{C.WHITE};",
        ),
        *button(
            "ghost", "transparent", C.TEXT_MED, "transparent",
            f"background:{C.PRI_GHO}; color:{C.TEXT};",
        ),
        *button(
            "quiet-danger", "transparent", C.RED_TEXT, C.BORDER_B,
            f"background:{C.PANEL2}; border-color:{C.RED};",
        ),
        *button(
            "link", "transparent", C.ACCENT_TEXT, "transparent",
            f"background:transparent; color:{C.WHITE};",
        ),
        ('QPushButton[kind="link"]', "padding:7px 4px; text-align:left;"),
        *button(
            "compact", C.PANEL2, C.TEXT_MED, C.BORDER,
            f"background:{C.DARK}; color:{C.ACCENT_TEXT}; border-color:{C.PRI_DIM};",
        ),
        (
            'QPushButton[kind="compact"]',
            f"padding:3px 12px; border-radius:{Radius.FIELD}px; font-weight:400;",
        ),
        (
            'QPushButton[kind="compact"]:checked',
            f"background:{C.PRI_GHO}; color:{C.ACCENT_TEXT}; border-color:{C.PRI};",
        ),
        # Fields
        ("QLineEdit", field + " padding:7px 10px;"),
        (texts, field + " padding:8px;"),
        (steppers, field + " padding:7px 8px;"),
        (
            "QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, "
            "QDoubleSpinBox:focus, QTimeEdit:focus, QDateEdit:focus, "
            "QDateTimeEdit:focus, QComboBox:focus",
            f"border-color:{C.FOCUS};",
        ),
        (
            "QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled, "
            "QSpinBox:disabled, QDoubleSpinBox:disabled, QTimeEdit:disabled, "
            "QDateEdit:disabled, QDateTimeEdit:disabled",
            f"background:{C.PANEL}; color:{C.TEXT_DIM}; border-color:{C.BORDER};",
        ),
        (
            "QDateEdit::drop-down, QDateTimeEdit::drop-down",
            "subcontrol-origin:padding; subcontrol-position:center right;"
            " width:26px; border:0; background:transparent;",
        ),
        (
            "QDateEdit::down-arrow, QDateTimeEdit::down-arrow",
            f"image:{_picture('select.svg')}; width:14px; height:14px;",
        ),
        # Choices
        (
            "QComboBox",
            f"background:{C.PANEL2}; color:{C.TEXT}; border:1px solid {C.BORDER_A};"
            f" border-radius:{Radius.FIELD}px; padding:7px 30px 7px 10px;",
        ),
        ("QComboBox:hover", f"border-color:{C.BORDER_H};"),
        (
            "QComboBox:disabled",
            f"background:{C.PANEL}; color:{C.TEXT_DIM}; border-color:{C.BORDER};",
        ),
        (
            "QComboBox::drop-down",
            "subcontrol-origin:padding; subcontrol-position:center right;"
            " width:26px; border:0; background:transparent;",
        ),
        ("QComboBox::down-arrow", f"image:{_picture('select.svg')}; width:14px; height:14px;"),
        (
            "QComboBox QAbstractItemView",
            f"background:{C.PANEL}; color:{C.TEXT}; border:1px solid {C.BORDER_B};"
            f" outline:0; padding:4px; selection-background-color:{C.PRI_GHO};"
            f" selection-color:{C.ACCENT_TEXT};",
        ),
        (
            "QComboBox QAbstractItemView::item",
            f"min-height:28px; padding:0 8px; border:0; border-radius:{Radius.SM}px;",
        ),
        (
            "QComboBox QAbstractItemView::item:hover, "
            "QComboBox QAbstractItemView::item:selected",
            f"background:{C.PRI_GHO}; color:{C.ACCENT_TEXT};",
        ),
        (
            "QCheckBox, QRadioButton",
            f"background:transparent; color:{C.TEXT}; spacing:8px;"
            f" border:1px solid transparent; border-radius:{Radius.SM}px; padding:1px;",
        ),
        ("QCheckBox:disabled, QRadioButton:disabled", f"color:{C.TEXT_DIM};"),
        ("QCheckBox:focus, QRadioButton:focus", f"border-color:{C.FOCUS};"),
        (
            "QCheckBox::indicator, QRadioButton::indicator",
            f"width:16px; height:16px; background:{C.PANEL2}; border:1px solid {C.BORDER_H};",
        ),
        ("QCheckBox::indicator", "border-radius:5px;"),
        ("QRadioButton::indicator", "border-radius:9px;"),
        (
            "QCheckBox::indicator:hover, QRadioButton::indicator:hover",
            f"border-color:{C.PRI};",
        ),
        (
            "QCheckBox::indicator:checked",
            f"background:{C.PRI}; border-color:{C.PRI}; image:{_picture('check.svg')};",
        ),
        (
            "QRadioButton::indicator:checked",
            "background:qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,"
            f" stop:0 {C.PRI}, stop:0.52 {C.PRI}, stop:0.6 {C.PANEL2}, stop:1 {C.PANEL2});"
            f" border-color:{C.PRI};",
        ),
        (
            "QCheckBox::indicator:disabled, QRadioButton::indicator:disabled",
            f"background:{C.PANEL}; border-color:{C.BORDER};",
        ),
        # Lists
        (
            lists,
            f"background:{C.PANEL2}; color:{C.TEXT}; border:1px solid {C.BORDER};"
            f" border-radius:{Radius.MD}px; padding:4px; outline:0;"
            f" alternate-background-color:{C.PANEL2}; gridline-color:{C.BORDER};",
        ),
        (
            "QListWidget::item, QTreeWidget::item",
            f"padding:6px 8px; border:0; border-radius:{Radius.SM}px;",
        ),
        (
            "QListWidget::item:hover, QTreeWidget::item:hover",
            f"background:{C.PRI_GHO}; color:{C.TEXT};",
        ),
        (
            "QListWidget::item:selected, QTreeWidget::item:selected",
            f"background:{C.PANEL3}; color:{C.WHITE};",
        ),
        (
            "QHeaderView::section",
            f"background:{C.PANEL}; color:{C.TEXT_MED}; border:0;"
            f" border-bottom:1px solid {C.BORDER}; padding:5px 8px;",
        ),
        # Tabs, bars and sliders
        ("QTabWidget::pane", "border:0; background:transparent;"),
        (
            "QTabBar::tab",
            f"background:transparent; color:{C.TEXT_DIM}; border:1px solid transparent;"
            f" border-radius:{Radius.FIELD}px; padding:6px 12px; margin-right:2px;",
        ),
        ("QTabBar::tab:hover", f"color:{C.TEXT};"),
        (
            "QTabBar::tab:selected",
            f"background:{C.PANEL3}; color:{C.WHITE}; border-color:{C.BORDER_B};",
        ),
        (
            "QProgressBar",
            f"background:{C.BAR_BG}; color:{C.TEXT_MED}; border:0; border-radius:3px;"
            " text-align:center;",
        ),
        ("QProgressBar::chunk", f"background:{C.PRI}; border-radius:3px;"),
        (
            "QSlider::groove:horizontal",
            f"height:4px; background:{C.TRACK}; border-radius:2px;",
        ),
        ("QSlider::sub-page:horizontal", f"background:{C.PRI}; border-radius:2px;"),
        (
            "QSlider::handle:horizontal",
            f"width:14px; height:14px; margin:-6px 0; background:{C.TEXT};"
            f" border:1px solid {C.PRI_DIM}; border-radius:8px;",
        ),
        ("QSlider::handle:horizontal:hover", f"background:{C.WHITE}; border-color:{C.PRI};"),
        # Scrolling
        ("QScrollArea", "background:transparent; border:0;"),
        ("QScrollBar:vertical", "background:transparent; width:8px; margin:2px; border:0;"),
        ("QScrollBar:horizontal", "background:transparent; height:8px; margin:2px; border:0;"),
        (
            "QScrollBar::handle:vertical",
            f"background:{C.BORDER_B}; border-radius:2px; min-height:28px;",
        ),
        (
            "QScrollBar::handle:horizontal",
            f"background:{C.BORDER_B}; border-radius:2px; min-width:28px;",
        ),
        ("QScrollBar::handle:hover", f"background:{C.BORDER_H};"),
        (
            "QScrollBar::add-line, QScrollBar::sub-line",
            "width:0; height:0; border:0; background:none;",
        ),
        ("QScrollBar::add-page, QScrollBar::sub-page", "background:none;"),
    ]
    return rules


def controls_qss(scope: str = "") -> str:
    """The rules above, for everything inside ``scope`` (a selector)."""
    before = f"{scope} " if scope else ""
    return "\n".join(
        ", ".join(before + part.strip() for part in selector.split(","))
        + f" {{ {body} }}"
        for selector, body in _rules()
    )


def dialog_qss() -> str:
    """For the main window: every question, input box and dialog it opens."""
    return (
        f"QDialog, QMessageBox, QInputDialog {{ background:{C.PANEL}; color:{C.TEXT}; }}\n"
        f"QDialog QLabel {{ background:transparent; color:{C.TEXT}; }}\n"
        + controls_qss("QDialog")
    )


def words(
    text: str,
    size: int = TypeScale.SECONDARY,
    token: str = "TEXT_MED",
    weight=QFont.Weight.Normal,
    *,
    wrap: bool = True,
) -> QLabel:
    """A label in one of the look's sizes and colours."""
    label = QLabel(text)
    label.setFont(ui_font(size, weight))
    label.setStyleSheet(
        f"color:{getattr(C, token)}; background:transparent; border:0;"
    )
    label.setWordWrap(wrap)
    return label


def heading(text: str) -> QLabel:
    """The title of a dialog or a card."""
    return words(text, TypeScale.SECTION, "WHITE", Weights.DEMIBOLD)


def overline(text: str, token: str = "TEXT_MED") -> QLabel:
    """A short title in capitals, as over a part of a panel."""
    label = words(text, TypeScale.PANEL_TITLE, token, Weights.MEDIUM)
    label.setFont(ui_font(TypeScale.PANEL_TITLE, Weights.MEDIUM, Tracking.PANEL_TITLE))
    return label


def solid(widget: QWidget) -> None:
    """Let a plain QWidget paint the ground its style sheet names."""
    from PyQt6.QtCore import Qt

    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
