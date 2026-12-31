"""The task, reminder, context and activity panels and the lock, in Graphite."""

import os
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QDialog, QPushButton

from gui.app import main_window as implementation
from gui.components.ground import CELL
from gui.components.panel import ShortLabel
from gui.panels.activity import ActivityPanel
from gui.panels.context import ContextPanel
from gui.panels.reminders import RemindersPanel
from gui.panels.tasks import TaskPanel
from gui.themes.tokens import C
from tests.qt_app import qt_app

TASK = {
    "id": "a",
    "title": "Summarise the lease and list every unusual clause in it",
    "status": "failed",
    "used": {"rounds": 2},
    "budget": {"rounds": 40},
}


@pytest.fixture(scope="module")
def app():
    return qt_app()


@pytest.fixture(scope="module")
def window(app):
    window_type = implementation.MainWindow
    with (
        patch.object(implementation, "HAVE_VIDEO", False),
        patch.object(implementation, "_apply_windows_system_cursor"),
        patch.object(implementation, "_restore_windows_system_cursors"),
        patch.object(window_type, "_check_config", return_value=True),
        patch.object(window_type, "_show_country_picker"),
    ):
        built = window_type("")
        yield built
        built.close()
        app.processEvents()


def button(panel, text):
    return next(b for b in panel.findChildren(QPushButton) if b.text() == text)


def test_a_task_row_shows_both_of_its_lines(app):
    panel = TaskPanel()
    try:
        panel.filter_box.setCurrentIndex(panel.filter_box.findData("all"))
        panel.resize(300, 700)
        panel.set_tasks([TASK])
        panel.show()
        app.processEvents()
        item = panel.list_widget.item(0)
        row = panel.list_widget.itemWidget(item)
        assert row.height() >= row.minimumSizeHint().height()
        title, state = row.findChildren(ShortLabel)
        assert title.height() >= title.fontMetrics().height()
        assert state._token == "RED_TEXT"
    finally:
        panel.close()


def test_the_window_keeps_the_looks_of_the_panels_buttons(window):
    """The window's own style pass used to take their outlines away."""
    window._apply_design_system()
    own = [
        button(window._task_panel, "+ New"),
        button(window._reminders_panel, "Refresh"),
        button(window._context_panel, "AI Providers"),
    ]
    assert [b.styleSheet() for b in own] == ["", "", ""]
    assert [b.property("kind") for b in own] == ["primary", "compact", "compact"]


def test_each_panel_has_the_shared_controls(app):
    panels = [
        TaskPanel(),
        RemindersPanel(),
        ContextPanel(lambda: {}, refresh_interval_ms=60000),
        ActivityPanel(),
    ]
    try:
        for panel in panels:
            assert 'QPushButton[kind="compact"]' in panel.styleSheet()
    finally:
        for panel in panels:
            panel.close()


def test_the_lock_stands_on_the_ground_with_its_grid(window):
    dialogs = []
    with patch.object(QDialog, "exec", lambda self: dialogs.append(self)):
        window._show_auth_lock(lambda *_: False)
    lock = window._auth_lock_dialog
    try:
        assert button(lock, "UNLOCK").property("kind") == "primary"
        lock.showNormal()
        lock.resize(720, 560)
        picture = lock.grab().toImage()
        line = (lock.width() - CELL) // 2 % CELL
        assert picture.pixelColor(line, 5) == QColor(C.GRID)
        assert picture.pixelColor(line + 5, 5) == QColor(C.BG)
    finally:
        lock.verified = True
        lock.accept()
        window._auth_lock_dialog = None
        window._auth_lock_active = False
