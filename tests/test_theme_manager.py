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
    apply_ui_theme,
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
    apply_ui_theme("dark")
    apply_ui_accent(DEFAULT_UI_COLOR)
    widget = QWidget()
    widget.setStyleSheet(
        f"QWidget {{ background:{C.PANEL}; color:{C.TEXT}; "
        f"border:1px solid {C.BORDER}; }}"
    )
    manager = ThemeManager.for_app(app)
    manager._capture_widget(widget)

    transitions = (
        ("dark", "#ff3355"),
        ("light", "#000000"),
        ("dark", "#ffffff"),
        ("dark", "#2764ff"),
        ("light", "#f05ac8"),
    )
    try:
        for mode, accent in transitions:
            assert manager.apply(mode=mode, accent=accent)
            style = widget.styleSheet().lower()
            assert C.PANEL.lower() in style
            assert C.TEXT.lower() in style
            assert C.BORDER.lower() in style
            assert app.palette().color(QPalette.ColorRole.Window).name() == C.BG
    finally:
        manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
        widget.close()
        widget.deleteLater()


def test_theme_manager_rejects_invalid_state_without_mutating_palette():
    app = _app()
    manager = ThemeManager.for_app(app)
    before = current_palette()
    assert not manager.apply(accent="not-a-colour")
    assert not manager.apply(mode="sepia")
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
            mode="dark",
            refresh_callbacks=(lambda: calls.append("owner"),),
        )
        assert calls == ["owner"]
        assert widget.refresh_count >= 1
    finally:
        manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
        widget.close()
        widget.deleteLater()


def test_custom_painted_controls_refresh_cached_semantic_colours():
    app = _app()
    apply_ui_theme("dark")
    apply_ui_accent(DEFAULT_UI_COLOR)
    manager = ThemeManager.for_app(app)
    primary_gauge = MetricGauge("NET", C.PRI, theme_token="PRI")
    status_gauge = MetricGauge("CPU", C.GREEN, theme_token="GREEN")
    spinner = BusySpinner(color=C.PRI)
    try:
        assert manager.apply(mode="dark", accent="#e34b72")
        assert primary_gauge._color == C.PRI
        assert status_gauge._color == C.GREEN
        assert spinner._color.name() == C.PRI
    finally:
        manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
        primary_gauge.close()
        status_gauge.close()
        spinner.close()


def _specification() -> dict[str, dict[str, str]]:
    listed = json.loads(TOKENS.read_text("utf-8"))["color"]["tokens"]
    found = {item["name"]: item["value"] for item in listed}

    def solve(name: str, mode: str) -> str:
        value = found[name][mode]
        return solve(value.strip("{}"), mode) if value.startswith("{") else value

    # The design forbids the cyan of the logo in the interface.
    return {
        mode: {
            name.upper().replace("-", "_"): solve(name, mode)
            for name in found
            if name != "logo-cyan"
        }
        for mode in ("dark", "light")
    }


def test_palettes_are_those_of_the_design():
    try:
        for mode, expected in _specification().items():
            apply_ui_theme(mode)
            apply_ui_accent(DEFAULT_UI_COLOR)
            if mode == "dark":
                # The design's own value has 4.05:1 on PANEL3, below its rule.
                expected["RED_TEXT"] = "#fa949c"
            seen = current_palette()
            assert seen.keys() == expected.keys() and len(seen) == 43
            for name, value in expected.items():
                assert seen[name][:5] == value[:5], (mode, name)
                step = abs(int(seen[name][5:], 16) - int(value[5:], 16))
                assert step <= 3, (mode, name)
    finally:
        apply_ui_theme("dark")


@pytest.mark.parametrize("mode", ("dark", "light"))
@pytest.mark.parametrize("accent", (DEFAULT_UI_COLOR, *ACCENTS))
def test_every_token_has_a_value_of_its_own(mode, accent):
    try:
        apply_ui_theme(mode)
        apply_ui_accent(accent)
        palette = current_palette()
        assert len(set(palette.values())) == len(palette)
    finally:
        apply_ui_theme("dark")
        apply_ui_accent(DEFAULT_UI_COLOR)


def test_dark_light_dark_returns_the_same_stylesheet():
    app = _app()
    manager = ThemeManager.for_app(app)
    manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)

    def sheet() -> str:
        return "".join(
            f"QWidget#{name} {{ color:{value}; }}"
            for name, value in current_palette().items()
        )

    widget = QWidget()
    widget.setStyleSheet(sheet())
    manager._capture_widget(widget)
    dark = widget.styleSheet()
    try:
        for mode, accent in (
            ("light", None),
            ("light", "#2764ff"),
            ("dark", "#ffffff"),
            ("light", "#000000"),
        ):
            assert manager.apply(mode=mode, accent=accent)
            assert widget.styleSheet() == sheet(), "every value names one token"
        assert manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
        assert widget.styleSheet() == dark
    finally:
        manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
        widget.close()
        widget.deleteLater()


def test_default_accent_restores_the_ice_of_each_theme():
    app = _app()
    manager = ThemeManager.for_app(app)
    try:
        for mode, ice, panel in (
            ("dark", "#8ccbdb", "#1c2329"),
            ("light", "#3491aa", "#fdfefe"),
        ):
            assert manager.apply(mode=mode, accent="#20a0d0")
            assert C.PRI == "#20a0d0" and C.PANEL == panel
            assert manager.apply(accent=DEFAULT_UI_COLOR)
            assert C.PRI == ice and C.PANEL == panel
    finally:
        manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)


def test_kit_widgets_follow_a_theme_switch():
    app = _app()
    manager = ThemeManager.for_app(app)
    manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
    button = styled_button("Go", "primary")
    badge, toast = Badge("Late", "warning"), Toast("Saved", "success", duration=0)
    try:
        assert f"background:{C.PRI}; color:{C.ON_PRI}" in button.styleSheet()
        manager.apply(mode="light")
        # White words on the lighter ice would have 3.6:1.
        assert f"background:{C.PRI_DIM}; color:{C.ON_PRI}" in button.styleSheet()
        assert C.ACC2_TEXT in badge.styleSheet()
        assert C.GREEN in toast.styleSheet() and C.PANEL3 in toast.styleSheet()
        assert C.TEXT in toast.message_label.styleSheet()
    finally:
        manager.apply(mode="dark", accent=DEFAULT_UI_COLOR)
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
