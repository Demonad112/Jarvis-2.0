"""The Qt window is in English only; the saved language belongs to the other one."""

import json
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QComboBox, QLabel, QPushButton

import main
import ui
from core import briefing, i18n
from gui.app import main_window as implementation
from gui.onboarding import OnboardingDialog
from gui.settings.registry import ENTRIES
from memory import config_manager
from tests.qt_app import qt_app


@pytest.fixture
def config(tmp_path, monkeypatch):
    """A profile that was set to Russian in the other window."""
    path = tmp_path / "api_keys.json"
    path.write_text(
        json.dumps({"config_schema_version": 1, "ui_language": "ru"}), "utf-8"
    )
    monkeypatch.setattr(config_manager, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config_manager, "CONFIG_FILE", path)
    monkeypatch.setattr(implementation, "API_FILE", path)
    monkeypatch.setattr(i18n, "_window_language", "")
    assert config_manager.get_ui_language() == "ru"
    return path


def _words(widget) -> str:
    found = widget.findChildren(QLabel) + widget.findChildren(QPushButton)
    return " ".join(one.text() + one.toolTip() for one in found)


def test_the_window_is_english_whatever_is_saved(config):
    app = qt_app()
    window_type = implementation.MainWindow
    with (
        patch.object(implementation, "HAVE_VIDEO", False),
        patch.object(implementation, "_apply_windows_system_cursor"),
        patch.object(implementation, "_restore_windows_system_cursors"),
        patch.object(window_type, "_check_config", return_value=True),
        patch.object(window_type, "_show_country_picker"),
    ):
        window = ui.MainWindow("")
        window._open_settings_center()
        settings = window._settings_center
        try:
            for part in (window, settings):
                assert not any("\u0400" <= letter <= "\u04ff" for letter in _words(part))
            assert settings._category_rows["integrations"].text() == "AI Providers"
            assert settings.show_category("general")
            assert settings.findChild(QComboBox, "country_code")
            assert not settings.findChild(QComboBox, "app_language")
        finally:
            settings.close()
            window.close()
            app.processEvents()
    assert not [one for one in ENTRIES if one.id == "app_language"]
    assert json.loads(config.read_text("utf-8"))["ui_language"] == "ru"


def test_the_setup_asks_for_no_language_and_keeps_the_saved_one(config):
    qt_app()
    dialog = OnboardingDialog()
    given = []
    dialog.completed.connect(given.append)
    try:
        assert "Country or region" in _words(dialog)
        assert dialog.findChildren(QComboBox) == [dialog._country_combo]
        dialog._country_combo.setCurrentIndex(dialog._country_combo.findData("CA"))
        dialog._agreement_check.setChecked(True)
        dialog._cloud_voice_check.setChecked(True)
        dialog._api_input.setText("a key")
        dialog._worker = SimpleNamespace(ok=True, message="", deleteLater=lambda: None)
        dialog._on_key_check_finished()
    finally:
        dialog.close()
    assert given and "ui_language" not in given[0]
    window = SimpleNamespace(
        _apply_state=lambda _state: None,
        _log=SimpleNamespace(append_log=lambda _text: None),
        _tr=lambda text, **_: text,
    )
    implementation.MainWindow._on_setup_done(window, given[0])
    assert window._ready
    saved = json.loads(config.read_text("utf-8"))
    assert (saved["ui_language"], saved["country_code"]) == ("ru", "CA")


def test_the_core_writes_english_there_and_speaks_as_before(config, monkeypatch):
    class Shown(Exception):
        pass

    def window(_face):
        raise Shown(i18n.t("Settings"))

    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(main, "initialize_user_data", lambda: None)
    monkeypatch.setattr(
        "core.single_instance.SingleInstance",
        lambda: SimpleNamespace(is_primary=True, close=lambda: None),
    )
    monkeypatch.setattr(ui, "JarvisUI", window)
    assert i18n.t("Settings") != "Settings"
    with pytest.raises(Shown, match="^Settings$"):
        main.main()
    assert (i18n.current(), i18n.saved()) == ("en", "ru")
    assert "ru" in briefing.language({})
