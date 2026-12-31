"""The one theme, and what a custom accent may and may not change."""

import importlib.util

import pytest
from PyQt6.QtWidgets import QPushButton

from gui.app.main_window import CustomizeOverlay
from gui.themes import tokens
from gui.themes.tokens import (
    C,
    DEFAULT_UI_COLOR,
    apply_ui_accent,
    contrast,
    current_palette,
    primary_fill,
)
from tests.qt_app import qt_app


@pytest.fixture(autouse=True)
def _restore_look():
    yield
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
    assert (C.BG, C.PANEL, C.PANEL2) == ("#0d1115", "#1c2329", "#242d35")
    assert C.PRI == DEFAULT_UI_COLOR == "#8ccbdb"
    assert C.WARM == "#ecc686"


def test_legacy_neutral_default_migrates_to_original_jarvis_accent():
    assert apply_ui_accent("#f2f2f2")
    assert C.PRI == DEFAULT_UI_COLOR
    assert C.BORDER != "#ffffff"
    assert C.TEXT != "#ffffff"
    # The cyan is only forgotten in the settings (migrate_qt_look), never
    # here: it can be chosen again.
    assert apply_ui_accent("#00d4ff")
    assert C.PRI == "#00d4ff"


@pytest.mark.parametrize("accent", ACCENTS)
def test_an_accent_changes_ice_only(accent):
    assert apply_ui_accent(DEFAULT_UI_COLOR)
    before = _surfaces_and_words()
    assert apply_ui_accent(accent)
    assert C.PRI == C.ACCENT == accent
    assert _same(before, _surfaces_and_words())


@pytest.mark.parametrize("accent", (DEFAULT_UI_COLOR, *ACCENTS))
def test_what_is_made_from_the_accent_can_be_read(accent):
    assert apply_ui_accent(accent)
    for ground in (C.BG, C.DARK, C.PANEL, C.PANEL_HI, C.PANEL2, C.PANEL3, C.PRI_GHO):
        assert contrast(C.ACCENT_TEXT, ground) >= 4.49, ground
        assert contrast(C.FOCUS, ground) >= 2.99, ground
    assert contrast(C.ON_PRI, primary_fill()) >= 4.49


def test_the_appearance_page_offers_an_accent_and_no_theme():
    qt_app()
    panel = CustomizeOverlay(ui_color="#7c5cff", embedded=True, appearance_only=True)
    colours = []
    panel.on_preview = colours.append
    presets = [
        button
        for button in panel.findChildren(QPushButton)
        if button.objectName().endswith("Preset")
    ]
    try:
        assert [one.objectName() for one in presets] == ["AppearanceDefaultPreset"]
        presets[0].click()
        assert colours == [DEFAULT_UI_COLOR]
        panel._cancel()
        assert colours[-1] == "#7c5cff"
    finally:
        panel.close()


def test_a_light_theme_saved_by_an_earlier_version_is_dark(monkeypatch):
    class Saved:
        """What the registry held under appearance/theme."""

        def __init__(self, *_):
            pass

        def value(self, *_):
            return "light"

    monkeypatch.setattr("PyQt6.QtCore.QSettings", Saved)
    spec = importlib.util.spec_from_file_location("tokens_anew", tokens.__file__)
    started = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(started)
    assert started.C.BG == "#0d1115"
