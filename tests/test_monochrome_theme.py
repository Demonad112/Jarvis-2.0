"""The two themes, and what a custom accent may and may not change."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QPushButton

from gui.app.main_window import CustomizeOverlay, MainWindow
from gui.themes.tokens import (
    C,
    DEFAULT_UI_COLOR,
    apply_ui_accent,
    apply_ui_theme,
    contrast,
    current_palette,
    current_theme_mode,
    primary_fill,
)
from tests.qt_app import qt_app


@pytest.fixture(autouse=True)
def _restore_look():
    yield
    apply_ui_theme("dark")
    apply_ui_accent(DEFAULT_UI_COLOR)


ACCENTS = ("#ff3355", "#7c5cff", "#2764ff", "#ffcc00", "#ffffff", "#000000")
ICE = {"PRI", "PRI_DIM", "PRI_GHO", "ACCENT_TEXT", "FOCUS", "ON_PRI"}


def _surfaces_and_words() -> dict[str, str]:
    return {key: value for key, value in current_palette().items() if key not in ICE}


def _same(first: dict[str, str], second: dict[str, str]) -> bool:
    """Equal but for the step of blue that keeps two tokens apart."""
    return first.keys() == second.keys() and all(
        first[key][:5] == second[key][:5]
        and abs(int(first[key][5:], 16) - int(second[key][5:], 16)) <= 2
        for key in first
    )


def test_dark_theme_is_graphite_with_ice():
    assert apply_ui_accent(DEFAULT_UI_COLOR)
    assert apply_ui_theme("dark")
    assert (C.BG, C.PANEL, C.PANEL2) == ("#0d1115", "#1c2329", "#242d35")
    assert C.PRI == DEFAULT_UI_COLOR == "#8ccbdb"
    assert C.WARM == "#ecc686"


def test_light_theme_has_its_own_ice_and_dark_words():
    assert apply_ui_accent(DEFAULT_UI_COLOR)
    assert apply_ui_theme("light")
    assert (C.BG, C.PANEL, C.PRI) == ("#e9edf0", "#fdfefe", "#3491aa")
    assert C.TEXT == "#1b232a"
    assert contrast(C.WHITE, C.PANEL) > 15


def test_legacy_neutral_default_migrates_to_original_jarvis_accent():
    assert apply_ui_theme("dark")
    assert apply_ui_accent("#f2f2f2")
    assert C.PRI == DEFAULT_UI_COLOR
    assert C.BORDER != "#ffffff"
    assert C.TEXT != "#ffffff"
    # The cyan is only forgotten in the settings (migrate_qt_look), never
    # here: it can be chosen again.
    assert apply_ui_accent("#00d4ff")
    assert C.PRI == "#00d4ff"


@pytest.mark.parametrize("mode", ("dark", "light"))
@pytest.mark.parametrize("accent", ACCENTS)
def test_an_accent_changes_ice_only(mode, accent):
    assert apply_ui_theme(mode)
    assert apply_ui_accent(DEFAULT_UI_COLOR)
    before = _surfaces_and_words()
    assert apply_ui_accent(accent)
    assert C.PRI == C.ACCENT == accent
    assert _same(before, _surfaces_and_words())
    assert current_theme_mode() == mode


@pytest.mark.parametrize("mode", ("dark", "light"))
@pytest.mark.parametrize("accent", (DEFAULT_UI_COLOR, *ACCENTS))
def test_what_is_made_from_the_accent_can_be_read(mode, accent):
    assert apply_ui_theme(mode)
    assert apply_ui_accent(accent)
    for ground in (C.BG, C.DARK, C.PANEL, C.PANEL_HI, C.PANEL2, C.PANEL3, C.PRI_GHO):
        assert contrast(C.ACCENT_TEXT, ground) >= 4.49, ground
        assert contrast(C.FOCUS, ground) >= 2.99, ground
    assert contrast(C.ON_PRI, primary_fill()) >= 4.49


def test_custom_accent_is_preserved_when_switching_theme():
    assert apply_ui_accent("#ff3355")
    assert apply_ui_theme("light")
    assert (C.PRI, C.BG) == ("#ff3355", "#e9edf0")
    assert apply_ui_theme("dark")
    assert (C.PRI, C.BG) == ("#ff3355", "#0d1115")


def test_dark_and_light_buttons_keep_the_accent():
    qt_app()
    apply_ui_theme("dark")
    panel = CustomizeOverlay(ui_color="#7c5cff", embedded=True, appearance_only=True)
    modes, colours = [], []
    panel.on_theme_preview = modes.append
    panel.on_preview = colours.append
    dark, light, default = (
        panel.findChild(QPushButton, f"Appearance{name}Preset")
        for name in ("Dark", "Light", "Default")
    )
    try:
        assert dark.isChecked() and not light.isChecked()
        light.click()
        assert modes == ["light"] and colours == []
        assert light.isChecked() and not dark.isChecked()
        assert panel._sel_color == "#7c5cff"
        light.click()  # a second click must not switch it off
        assert light.isChecked()
        default.click()
        assert colours == [DEFAULT_UI_COLOR]
        assert light.isChecked()
        panel._cancel()
        assert modes[-1] == "dark" and colours[-1] == "#7c5cff"
        assert dark.isChecked()
    finally:
        panel.close()


def test_window_passes_the_mode_on_without_an_accent():
    asked = []
    window = SimpleNamespace(_apply_theme_state=lambda **state: asked.append(state))
    MainWindow._preview_ui_theme(window, "light")
    assert asked == [{"mode": "light"}]


def test_theme_mode_is_persisted_independently(monkeypatch, tmp_path):
    assert apply_ui_accent(DEFAULT_UI_COLOR)
    import gui.themes.tokens as theme_tokens

    # Keep the test isolated from the host registry or user-level QSettings.
    settings = QSettings(
        str(tmp_path / "jarvis.ini"), QSettings.Format.IniFormat
    )
    monkeypatch.setattr(theme_tokens, "_THEME_SETTINGS", settings)
    try:
        assert apply_ui_theme("light")
        settings.sync()
        assert settings.value("appearance/theme") == "light"
        assert apply_ui_theme("dark")
        settings.sync()
        assert settings.value("appearance/theme") == "dark"
    finally:
        settings.remove("appearance/theme")
        settings.sync()
        apply_ui_theme("dark")
        apply_ui_accent(DEFAULT_UI_COLOR)
