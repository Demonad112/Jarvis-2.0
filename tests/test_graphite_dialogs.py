"""Phase 7 of the Graphite look: menus, questions, settings and small windows."""

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QCheckBox, QPushButton, QWidget

from gui.app.main_window import CommandPalette, ConfirmBanner, MiniOrb
from gui.components.controls import controls_qss, dialog_qss, set_kind
from gui.components.settings import SettingRow, SettingsSection
from gui.themes.tokens import C


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def ground(widget, x, y):
    return widget.grab().toImage().pixelColor(x, y)


def owner():
    return SimpleNamespace(
        _muted=False,
        _dispatch_text=lambda _text: None,
        **{
            name: lambda *_: None
            for name in (
                "_tap_wake_manual _toggle_mute _open_customize _open_audio_devices "
                "_open_providers _open_plugin_manager _open_memory_panel _open_remote "
                "_restore_full_window _do_interrupt _on_file_selected"
            ).split()
        },
    )


def test_the_command_palette_has_a_ground_and_shows_whole_names(app):
    behind = QWidget()
    behind.setStyleSheet("background: #ff00ff;")
    palette = CommandPalette(owner(), behind)
    palette.adjustSize()
    assert ground(palette, palette.width() // 2, 4) == QColor(C.DARK)
    names = [button.text() for button in palette.findChildren(QPushButton)]
    assert "Voice && Audio settings" in names, "a single & would be swallowed"


def test_a_question_still_starts_on_cancel_with_confirm_locked(app):
    banner = ConfirmBanner("Delete 3 files?", "From Downloads.")
    buttons = {button.text(): button for button in banner.findChildren(QPushButton)}
    assert buttons["Cancel"].isDefault() and not buttons["Confirm"].isEnabled()


def test_a_settings_section_keeps_its_card_under_any_name(app):
    section = SettingsSection("Workspace panels")
    section.setObjectName("panel_visibility")
    section.add_row(SettingRow("Console", "", QCheckBox()))
    section.resize(400, section.sizeHint().height())
    height = section.height()
    assert ground(section, 200, height - 5) == QColor(C.PANEL)


def test_the_kind_of_a_button_wins_over_the_answer_of_enter(app):
    window = QWidget()
    window.setStyleSheet(controls_qss())
    button = set_kind(QPushButton("", window), "primary")
    button.setDefault(True)
    button.resize(80, 34)
    assert ground(button, 40, 17) == QColor(C.PRI)


def test_the_sheets_keep_to_values_a_theme_switch_can_replace():
    assert "rgba(" not in controls_qss() + dialog_qss()


def test_the_mini_orb_shows_the_microphone(app):
    mini = MiniOrb(owner())
    try:
        assert mini.mic.toolTip() == "Mute microphone"
        mini.owner._muted = True
        mini._tick()
        assert mini.mic.toolTip() == "Unmute microphone"
        assert mini.mic.tone == "MUTED_C_TEXT"
    finally:
        mini._timer.stop()
        mini.deleteLater()
