"""Regression tests for the centralized live theme controller."""

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QWidget

from gui.themes.manager import ThemeManager
from gui.components.widgets import Badge, BusySpinner, Toast, styled_button
from gui.panels.system_monitor.widgets import MetricGauge

from gui.themes.tokens import (
    C,
    DEFAULT_UI_COLOR,
    apply_ui_accent,
    current_palette,
)
from gui.themes.typography import Tracking, TypeScale
from tests.qt_app import qt_app

TOKENS = Path(__file__).resolve().parents[1] / "design" / "graphite" / "tokens.json"
ACCENTS = ("#ff3355", "#7c5cff", "#2764ff", "#ffcc00", "#ffffff", "#5bd6b0")


def _app():
    return qt_app()


def test_theme_manager_renders_styles_from_each_current_palette_without_drift():
    app = _app()
    apply_ui_accent(DEFAULT_UI_COLOR)
    widget = QWidget()
    widget.setStyleSheet(
        f"QWidget {{ background:{C.PANEL}; color:{C.TEXT}; "
        f"border:1px solid {C.BORDER}; }}"
    )
    manager = ThemeManager.for_app(app)
    manager._capture_widget(widget)

    try:
        for accent in ("#ff3355", "#000000", "#ffffff", "#2764ff", "#f05ac8"):
            assert manager.apply(accent=accent)
            style = widget.styleSheet().lower()
            assert C.PANEL.lower() in style
            assert C.TEXT.lower() in style
            assert C.BORDER.lower() in style
            assert app.palette().color(QPalette.ColorRole.Window).name() == C.BG
    finally:
        manager.apply(accent=DEFAULT_UI_COLOR)
        widget.close()
        widget.deleteLater()


def test_theme_manager_rejects_invalid_state_without_mutating_palette():
    app = _app()
    manager = ThemeManager.for_app(app)
    before = current_palette()
    assert not manager.apply(accent="not-a-colour")
    assert current_palette() == before


def test_theme_manager_runs_owner_refresh_and_custom_widget_hooks():
    app = _app()
    manager = ThemeManager.for_app(app)

    class ThemeAwareWidget(QWidget):
        def __init__(self):
            super().__init__()
            self.refresh_count = 0

        def apply_jarvis_theme(self):
            self.refresh_count += 1

    widget = ThemeAwareWidget()
    calls = []
    try:
        assert manager.apply(
            accent="#20a0d0",
            refresh_callbacks=(lambda: calls.append("owner"),),
        )
        assert calls == ["owner"]
        assert widget.refresh_count >= 1
    finally:
        manager.apply(accent=DEFAULT_UI_COLOR)
        widget.close()
        widget.deleteLater()


def test_custom_painted_controls_refresh_cached_semantic_colours():
    app = _app()
    apply_ui_accent(DEFAULT_UI_COLOR)
    manager = ThemeManager.for_app(app)
    primary_gauge = MetricGauge("NET", C.PRI, theme_token="PRI")
    status_gauge = MetricGauge("CPU", C.GREEN, theme_token="GREEN")
    spinner = BusySpinner(color=C.PRI)
    try:
        assert manager.apply(accent="#e34b72")
        assert primary_gauge._color == C.PRI
        assert status_gauge._color == C.GREEN
        assert spinner._color.name() == C.PRI
    finally:
        manager.apply(accent=DEFAULT_UI_COLOR)
        primary_gauge.close()
        status_gauge.close()
        spinner.close()


def _specification() -> dict[str, str]:
    listed = json.loads(TOKENS.read_text("utf-8"))["color"]["tokens"]
    found = {item["name"]: item["value"]["dark"] for item in listed}

    def solve(name: str) -> str:
        value = found[name]
        return solve(value.strip("{}")) if value.startswith("{") else value

    # The design forbids the cyan of the logo in the interface.
    return {
        name.upper().replace("-", "_"): solve(name)
        for name in found
        if name != "logo-cyan"
    }


def test_the_palette_is_that_of_the_design():
    apply_ui_accent(DEFAULT_UI_COLOR)
    # The design's own RED_TEXT has 4.05:1 on PANEL3, below its rule.
    expected = _specification() | {"RED_TEXT": "#fa949c"}
    seen = current_palette()
    assert seen.keys() == expected.keys() and len(seen) == 43
    for name, value in expected.items():
        assert seen[name][:5] == value[:5], name
        assert abs(int(seen[name][5:], 16) - int(value[5:], 16)) <= 3, name


@pytest.mark.parametrize("accent", (DEFAULT_UI_COLOR, *ACCENTS))
def test_every_token_has_a_value_of_its_own(accent):
    try:
        apply_ui_accent(accent)
        palette = current_palette()
        assert len(set(palette.values())) == len(palette)
    finally:
        apply_ui_accent(DEFAULT_UI_COLOR)


def test_another_accent_and_back_returns_the_same_stylesheet():
    app = _app()
    manager = ThemeManager.for_app(app)
    manager.apply(accent=DEFAULT_UI_COLOR)

    def sheet() -> str:
        return "".join(
            f"QWidget#{name} {{ color:{value}; }}"
            for name, value in current_palette().items()
        )

    widget = QWidget()
    widget.setStyleSheet(sheet())
    manager._capture_widget(widget)
    first = widget.styleSheet()
    try:
        for accent in ("#2764ff", "#ffffff", "#000000"):
            assert manager.apply(accent=accent)
            assert widget.styleSheet() == sheet(), "every value names one token"
        assert manager.apply(accent=DEFAULT_UI_COLOR)
        assert widget.styleSheet() == first
    finally:
        manager.apply(accent=DEFAULT_UI_COLOR)
        widget.close()
        widget.deleteLater()


def test_kit_widgets_follow_a_new_accent():
    app = _app()
    manager = ThemeManager.for_app(app)
    manager.apply(accent=DEFAULT_UI_COLOR)
    button = styled_button("Go", "primary")
    badge, toast = Badge("Late", "warning"), Toast("Saved", "success", duration=0)
    try:
        assert f"background:{C.PRI}; color:{C.ON_PRI}" in button.styleSheet()
        manager.apply(accent="#2764ff")
        assert C.PRI == "#2764ff"
        assert f"background:{C.PRI}; color:{C.ON_PRI}" in button.styleSheet()
        assert C.ACC2_TEXT in badge.styleSheet()
        assert C.GREEN in toast.styleSheet() and C.PANEL3 in toast.styleSheet()
        assert C.TEXT in toast.message_label.styleSheet()
    finally:
        manager.apply(accent=DEFAULT_UI_COLOR)
        for widget in (button, badge, toast):
            widget.close()


def test_type_scale_is_that_of_the_design():
    groups = json.loads(TOKENS.read_text("utf-8"))["type"]["groups"]
    for style in (style for group in groups for style in group["styles"]):
        name = style["name"].upper().replace("-", "_")
        assert getattr(TypeScale, name) == int(style["fontSize"].removesuffix("px"))
        spacing = style.get("letterSpacing")
        if spacing:
            assert getattr(Tracking, name) == float(spacing.removesuffix("px"))
