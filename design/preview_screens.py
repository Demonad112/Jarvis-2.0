r"""Render the menus, questions, settings pages and small windows to PNG files.

    .venv\Scripts\python.exe design\preview_screens.py
    .venv\Scripts\python.exe design\preview_screens.py confirm palette settings-general
    .venv\Scripts\python.exe design\preview_screens.py --list

It uses a temporary profile and sample data, and shows no window.
preview_window.py is the one for the main window itself.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
import traceback
from pathlib import Path
from unittest.mock import patch

import preview_window as base  # sets the temporary profile and the offscreen screen

SECTIONS = [
    {
        "namespace": "sample",
        "plugin": "Sample printer",
        "title": "Sample printer",
        "fields": [
            {"key": "host", "label": "Printer address", "type": "text",
             "placeholder": "192.0.2.10", "help": "The address on your network."},
            {"key": "code", "label": "Access code", "type": "password"},
            {"key": "model", "label": "Model", "type": "choice",
             "options": ["A1", "P1S", "X1C"]},
            {"key": "notify", "label": "Tell me when a print is done", "type": "bool"},
        ],
    }
]
PLUGINS = [
    {"name": "weather", "description": "The weather now and for the next days.",
     "enabled": True, "valid": True},
    {"name": "Sample printer", "description": "Watches a 3D printer.",
     "enabled": True, "valid": True},
    {"name": "spotify_control", "description": "Plays and stops music in Spotify.",
     "enabled": False, "valid": True},
]
ARTICLE = (
    "# Quiet instruments\n\nA reading that never moves is **not** a reading.\n\n"
    "- One light in the room\n- Thin outlines\n\n[A source](https://example.com)\n"
)
TASKS = [
    {"id": "a", "title": "Summarise the lease and list the unusual clauses",
     "status": "running", "agent": "researcher", "created": 1_790_000_100,
     "started": 1_790_000_100, "used": {"rounds": 6, "seconds": 190},
     "budget": {"rounds": 40, "seconds": 600}},
    {"id": "b", "title": "Sort the Downloads folder", "status": "done",
     "agent": "general", "created": 1_790_000_000, "started": 1_790_000_000,
     "used": {"rounds": 9, "seconds": 120}, "budget": {"rounds": 40, "seconds": 600},
     "result": "Moved 42 files into 5 folders."},
    {"id": "c", "title": "Check the backup", "status": "failed", "agent": "general",
     "created": 1_789_999_000, "used": {"rounds": 2, "seconds": 20},
     "budget": {"rounds": 40, "seconds": 600}, "error": "The drive is not connected."},
]
ACTIVITY = (
    "SYS: JARVIS online",
    "You: Run the build sequence for task #402",
    "TOOL: browser search started",
    "WARN: the weather service answers slowly",
    "ERR: the printer could not be reached",
)
QUESTION = {
    "question": "Which planet has the shortest day?",
    "type": "choice",
    "options": ["Earth", "Jupiter", "Mars", "Venus"],
    "answer": "Jupiter",
}


def _screens(window, module) -> dict:
    """Name of each picture and the function that opens it and returns the widget."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QInputDialog, QMessageBox

    def confirm(trust=""):
        window._hide_confirm_banner()
        banner = module.ConfirmBanner(
            "Run the build sequence for task #402?",
            "Starts build.ps1 in the project folder. It replaces the files in dist.",
            window.centralWidget(),
            trust=trust,
        )
        window._centre_overlay(banner)
        window._confirm_overlay = banner
        base_wait(banner.ARM_MS + 100)
        return window

    def palette():
        window._hide_confirm_banner()
        window._open_command_palette()
        return window

    def close_palette():
        old = getattr(window, "_command_palette", None)
        if old is not None:
            old.hide()

    def menu(button):
        found = button.menu()
        found.aboutToShow.emit()
        found.popup(window.mapToGlobal(window.rect().center()))
        return found

    def settings(category):
        close_palette()
        window._open_settings_center()
        centre = window._settings_center
        centre.resize(1040, 760)
        centre.show_category(category)
        base_wait(250)
        page = centre._category_pages[category].widget()
        centre.resize(1040, min(2600, max(760, page.sizeHint().height() + 110)))
        return centre

    def mini(collapsed=False, muted=False):
        window._muted = muted
        orb = module.MiniOrb(window)
        orb._set_collapsed(collapsed)
        orb._tick()
        orb.show()
        return orb

    def message(kind):
        box = QMessageBox(window)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.setIcon(kind)
        box.setWindowTitle("Delete chat")
        box.setText("Delete this conversation?")
        box.setInformativeText("It is removed from this computer.")
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.show()
        return box

    def ask_text():
        box = QInputDialog(window)
        box.setWindowTitle("New file")
        box.setLabelText("File name:")
        box.show()
        return box

    def clipboard():
        window._clipboard_panel.show_clipboard("def add(a, b):\n    return a + b")
        return window._clipboard_panel

    def radial():
        window._cursor_menu.show_near_cursor()
        return window._cursor_menu

    def answer():
        bubble = module.CursorAnswerBubble()
        bubble.set_ready()
        bubble._question.setText("Explain what is shown here")
        bubble.show()
        window._preview_bubble = bubble
        return bubble

    def answer_done():
        bubble = answer()
        bubble.set_result("The chart shows the load of the last minute.", True)
        return bubble

    def remote():
        overlay = module.RemoteKeyOverlay(
            "http://192.0.2.10:8000", "123 456",
            auto_login_url="http://192.0.2.10:8000/?k=sample",
            manual_url="http://192.0.2.10:8000", expiry_secs=600,
            parent=window.centralWidget(),
        )
        overlay.setFixedSize(overlay._OW, overlay._OH)
        window._centre_overlay(overlay)
        window._preview_remote = overlay
        return overlay

    def plugin_form():
        window._open_plugin_configuration(SECTIONS[0])
        return window._plugin_settings_dialogs["sample"]

    def content():
        window._show_content("Quiet instruments", ARTICLE, "sample")
        window._show_bottom_panel(0)
        return window

    def reader():
        content()
        window._detach_content()
        return window._reader_window

    def quiz():
        window._hide_bottom_panel()
        window._show_quiz("Planets", [QUESTION], None)
        return window

    def review():
        window._hide_quiz()
        window._show_review(
            "Lease", "A normal lease with one unusual clause.",
            [{"severity": "high", "heading": "Notice period",
              "detail": "Six months instead of three.", "quote": "six (6) months"},
             {"severity": "ok", "heading": "Deposit", "detail": "Two months."}],
            ["Who pays for repairs?"],
        )
        return window

    def onboarding(step):
        from gui.onboarding import OnboardingDialog

        dialog = OnboardingDialog(window)
        dialog._step = step
        dialog._show_step()
        dialog.show()
        window._preview_dialog = dialog
        return dialog

    def video():
        window._hud_cam_stack.setCurrentIndex(2)
        window._video_title.setText("▶  A SHORT FILM")
        return window

    def camera():
        window._hud_cam_stack.setCurrentIndex(1)
        return window

    def bottom(index):
        window._hud_cam_stack.setCurrentIndex(0)
        window._hide_quiz()
        window._show_bottom_panel(index)
        return window

    def showcase():
        window._hide_bottom_panel()
        window._toggle_showcase_popover()
        return window

    def side(tabs, index):
        tabs.setCurrentIndex(index)
        return window

    def activity():
        panel = window._activity_panel
        panel.clear()
        for message in ACTIVITY:
            panel.append_event(message)
        return side(window._left_tabs, 2)

    def tasks(selected="b"):
        window._task_subtabs.setCurrentIndex(0)
        panel = window._task_panel
        panel.filter_box.setCurrentIndex(panel.filter_box.findData("all"))
        report = Path(base._PROFILE) / "report.md"
        report.write_text("# Report\n\nMoved 42 files.\n", encoding="utf-8")
        sample = {"report_path": str(report), "workspace": base._PROFILE}
        panel.set_tasks([{**task, **(sample if task["id"] == "b" else {})}
                         for task in TASKS])
        for row in range(panel.list_widget.count()):
            item = panel.list_widget.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == selected:
                panel.list_widget.setCurrentItem(item)
        return side(window._work_tabs, 2)

    def task_details(selected="b"):
        tasks(selected)
        base_wait(100)
        bar = window._task_panel._scroll_area.verticalScrollBar()
        bar.setValue(bar.maximum())
        return window

    def reminders():
        later = time.time() + 3600
        window._reminders_refresh_timer.stop()
        panel = window._reminders_panel
        panel.set_reminders(
            [{"id": "1", "due": later, "message": "Stand up and stretch"},
             {"id": "2", "due": later + 86400, "message": "Send the invoice"}]
        )
        panel.list_widget.setCurrentRow(0)
        window._task_subtabs.setCurrentIndex(1)
        return side(window._work_tabs, 2)

    def calendar():
        reminders()
        popup = window._reminders_panel.when.calendarWidget()
        popup.window().show()
        popup.window().resize(320, 240)
        return popup.window()

    def lock():
        dialogs = []
        with patch.object(module.QDialog, "exec", lambda self: dialogs.append(self)):
            window._show_auth_lock(lambda *_: False)
        found = dialogs[0] if dialogs else window._auth_lock_dialog
        found.resize(720, 560)
        found.show()
        return found

    def lectures():
        dialogs = []
        with patch.object(module.QDialog, "exec", lambda self: dialogs.append(self)):
            window._show_lecture_library()
        dialogs[0].show()
        return dialogs[0]

    def goal():
        dialogs = []
        with patch.object(module.QDialog, "exec", lambda self: dialogs.append(self)):
            window._set_chat_goal()
        dialogs[0].show()
        return dialogs[0]

    def new_task():
        dialogs = []
        panel = window._task_panel
        with patch("gui.panels.tasks.QDialog.exec", lambda self: dialogs.append(self)):
            panel._create_task_dialog()
        dialogs[0].show()
        return dialogs[0]

    def toasts():
        from gui.components.widgets import ToastLayer

        layer = ToastLayer(window.centralWidget())
        layer.setFixedWidth(340)
        for level in ("info", "success", "warning", "error"):
            layer.show_toast(f"This is a message of the kind {level}.", level, duration=0)
        window._preview_toasts = layer
        return layer

    result = {
        "confirm": confirm,
        "confirm-longer": lambda: confirm("every build in this project"),
        "palette": palette,
        "menu-add": lambda: menu(window._chat_add_button),
        "menu-control": lambda: menu(window._access_status_button),
        "menu-view": lambda: (
            window._rebuild_view_menu(),
            menu(window._view_btn),
        )[1],
        "mini": mini,
        "mini-muted": lambda: mini(muted=True),
        "mini-collapsed": lambda: mini(collapsed=True),
        "message": lambda: message(QMessageBox.Icon.Question),
        "input": ask_text,
        "toasts": toasts,
        "clipboard": clipboard,
        "radial": radial,
        "answer": answer,
        "answer-done": answer_done,
        "remote": remote,
        "plugin-form": plugin_form,
        "goal": goal,
        "lectures": lectures,
        "new-task": new_task,
        "lock": lock,
        "activity": activity,
        "tasks": tasks,
        "tasks-running": lambda: tasks("a"),
        "tasks-details": task_details,
        "tasks-details-running": lambda: task_details("a"),
        "reminders": reminders,
        "calendar": calendar,
        "content": content,
        "reader": reader,
        "review": review,
        "quiz": quiz,
        "camera": camera,
        "video": video,
        "debug": lambda: bottom(1),
        "showcase": showcase,
        "tab-files": lambda: side(window._left_tabs, 1),
        "tab-activity": lambda: side(window._left_tabs, 2),
        "tab-context": lambda: side(window._work_tabs, 1),
        "tab-tasks": lambda: side(window._work_tabs, 2),
    }
    for step in range(4):
        result[f"onboarding-{step + 1}"] = lambda step=step: onboarding(step)
    from gui.settings.registry import CATEGORIES

    for category in CATEGORIES:
        result[f"settings-{category.id}"] = lambda key=category.id: settings(key)
    return result


def base_wait(milliseconds: int) -> None:
    from PyQt6.QtTest import QTest

    QTest.qWait(milliseconds)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="which screens; all if empty")
    parser.add_argument("--out", type=Path, default=base.ROOT / "design" / "out")
    parser.add_argument("--accent", default="", help="hex colour, e.g. #ff8a3d")
    parser.add_argument("--list", action="store_true", help="print the names")
    args = parser.parse_args()

    from PyQt6.QtCore import QCoreApplication, Qt

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    from gui.themes import tokens
    from gui.themes.typography import load_fonts

    load_fonts()
    if not tokens.apply_ui_accent(args.accent or tokens.DEFAULT_UI_COLOR):
        parser.error(f"not a colour: {args.accent}")
    from gui.app import main_window as module

    readings = {**module._metrics.snapshot(), **base.READINGS}
    window_type = module.MainWindow
    failed = []
    with (
        patch.object(module._metrics, "snapshot", return_value=readings),
        patch.object(module, "_apply_windows_system_cursor"),
        patch.object(module, "_restore_windows_system_cursors"),
        patch.object(window_type, "_check_config", return_value=True),
        patch.object(window_type, "_show_setup"),
        patch.object(window_type, "_show_country_picker"),
    ):
        window = window_type("")
        window.is_connected = lambda: True
        window.get_plugins = lambda: PLUGINS
        window.get_plugin_settings = lambda: SECTIONS
        window.get_plugin_status = lambda: {"enabled": True, "available": True}
        window.resize(1440, 810)
        window.show()
        for line in base.CONVERSATION:
            window._record_history_line(line)
        window._apply_showcase_state("LISTENING")
        screens = _screens(window, module)
        if args.list:
            print("\n".join(screens))
            return 0
        unknown = sorted(set(args.names) - set(screens))
        if unknown:
            parser.error("no such screen: " + ", ".join(unknown))
        args.out.mkdir(parents=True, exist_ok=True)
        base_wait(600)
        for name in args.names or screens:
            try:
                # An open palette would cover the screens that come after it.
                palette = getattr(window, "_command_palette", None)
                if palette is not None:
                    palette.hide()
                widget = screens[name]()
                base_wait(150)
                target = args.out / f"screen-{name}.png"
                if not widget.grab().save(str(target)):
                    raise OSError(f"could not write {target}")
                print(target)
                if widget is not window:
                    widget.hide()
            except Exception:
                traceback.print_exc()
                failed.append(name)
    if failed:
        print("failed: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(base._PROFILE, ignore_errors=True)
    sys.stdout.flush()
    os._exit(code)  # no window threads may keep a finished preview alive
