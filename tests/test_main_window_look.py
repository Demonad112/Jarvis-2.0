"""Faults seen in the running Qt window, kept from coming back."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QCoreApplication, QPoint, QRectF, Qt

QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from PyQt6.QtGui import QFont, QImage, QPalette
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea, QToolTip, QWidget

import ui
from gui.app import main_window as implementation
from gui.components.sphere import Centrepiece
from gui.i18n import retranslate_widget_tree
from gui.panels.system_monitor.widgets import (
    DetailRows,
    MetricGauge,
    MetricTrendChart,
    level_colour,
    level_text,
)
from gui.themes.manager import ThemeManager
from gui.themes.tokens import C, _DARK, _LIGHT, contrast

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    with (
        patch.object(implementation, "_read_full_config", return_value={}),
        patch("memory.config_manager.get_ui_language", return_value="en"),
        patch.object(
            implementation.MainWindow, "_detect_ui_language", return_value="en"
        ),
        patch.object(implementation, "HAVE_VIDEO", False),
        patch.object(implementation, "_apply_windows_system_cursor"),
        patch.object(implementation, "_restore_windows_system_cursors"),
        patch.object(implementation.MainWindow, "_check_config", return_value=True),
        patch.object(implementation.MainWindow, "_show_setup"),
    ):
        made = ui.MainWindow("")
        yield made
        made.close()
        app.processEvents()


def test_tinted_icons_fill_their_button_on_a_scaled_display():
    # The scale is fixed when Qt starts, so this needs a process of its own.
    code = """
from PyQt6.QtCore import QCoreApplication, QSize, Qt
QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication
app = QApplication([])
from gui.app.main_window import _tint_icon
def reach(icon):
    image = icon.pixmap(QSize(16, 16)).toImage()
    return max(x for x in range(image.width()) for y in range(image.height())
               if image.pixelColor(x, y).alpha() > 40)
plain = QIcon("assets/icons/settings.svg")
print("REACH", reach(plain), reach(_tint_icon(plain, "#00d4ff")))
"""
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env={**os.environ, "QT_SCALE_FACTOR": "2", "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    line = next(
        (row for row in done.stdout.splitlines() if row.startswith("REACH")), ""
    )
    assert line, done.stderr[-2000:]
    plain, tinted = map(int, line.split()[1:])
    assert plain > 16, "the display is scaled"
    assert abs(plain - tinted) <= 1


def test_the_update_panel_waits_for_settings(window):
    assert window._update_panel.isHidden()
    page = window._build_updates_settings_page()
    assert not window._update_panel.isHidden()
    page.deleteLater()


def test_the_message_box_shares_its_row_with_nothing_wide(window):
    assert window._access_status_button.parent() is not window._chat_composer


def test_connection_label_follows_the_core(window):
    label = window._connection_lbl
    window._provider = "Gemini Live"
    window.resize(1200, 800)
    for connected, words, colour, token in (
        (None, "OFFLINE", C.ACC2, "ACC2_TEXT"),
        (True, "CONNECTED", C.GREEN, "GREEN_TEXT"),
        (False, "OFFLINE", C.ACC2, "ACC2_TEXT"),
    ):
        window.is_connected = None if connected is None else lambda: connected
        window._refresh_connection()
        assert label.text() == f"{words} · GEMINI LIVE"
        assert label._token == token and colour in _colours(label)
    window.resize(900, 700)
    window._refresh_connection()
    assert label.text() == "OFFLINE"


def test_the_header_names_the_chosen_provider_as_settings_does():
    from memory import config_manager

    label = implementation._provider_label
    with patch.object(config_manager, "get_provider_mode", return_value="gemini"):
        assert label() == "Gemini Live"
    with (
        patch.object(config_manager, "get_provider_mode", return_value="pipeline"),
        patch.object(config_manager, "get_pipeline") as pipeline,
        patch.object(config_manager, "get_provider_config") as config,
    ):
        pipeline.return_value, config.return_value = {}, {}
        assert label() == ""
        pipeline.return_value = {"llm": "openai_compat"}
        assert label() == "OpenAI-compatible"
        config.return_value = {"catalog": "ollama"}
        assert label() == "Ollama"
        pipeline.return_value = {"llm": "gone"}
        assert label() == "gone"


def test_every_switch_of_the_view_menu_reaches_its_panel(window, app):
    window.show()
    app.processEvents()
    pressed = []
    actions = {
        "Left panel": window._left_panel.isVisible,
        "Right panel": window._right_panel.isVisible,
        "Bottom panel": window._content_panel.isVisible,
        "Console": lambda: window._bottom_tabs.isVisible()
        and window._bottom_tabs.currentWidget() is window._debug_panel,
        "Fullscreen": window.isFullScreen,
    }
    for name, shown in actions.items():
        before = shown()
        window._rebuild_view_menu()
        action = next(
            a for a in window._view_menu.actions() if a.text().split("\t")[0] == name
        )
        assert action.isChecked() == before, name
        action.trigger()
        QTest.qWait(300 if name == "Console" else 0)
        assert shown() != before, name
        pressed.append(name)
        window._rebuild_view_menu()
        action = next(
            a for a in window._view_menu.actions() if a.text().split("\t")[0] == name
        )
        assert action.isChecked() != before, name
        action.trigger()
    assert len(pressed) == 5
    window._reading_mode = True  # its own button leads out of it
    window._left_toggle_btn.setEnabled(False)
    window._rebuild_view_menu()
    assert not window._view_menu.actions()[0].isEnabled()
    window._reading_mode = False


def test_the_footer_says_whether_voice_activation_is_on(window):
    label = window._voice_lbl
    window._voice_activation = False
    window._refresh_voice_activation()
    assert label.text() == "VOICE ACTIVATION OFF" and C.GREEN not in _colours(label)
    window._voice_activation = True
    window._refresh_voice_activation()
    assert label.text() == "VOICE ACTIVATION ON" and C.GREEN in _colours(label)
    window._set_muted(True)
    assert label.text() == "VOICE ACTIVATION PAUSED"
    assert C.GREEN not in _colours(label)
    window._set_muted(False)
    assert label.text() == "VOICE ACTIVATION ON"


def test_the_goal_stands_in_the_header_and_leaves_with_the_chat_goal(window):
    window.resize(1440, 860)
    assert window._header_goal.isHidden()
    window._active_chat_goal = "Finish\nthe look"
    window._refresh_composer_context()
    assert window._header_goal.text() == "Finish the look"
    assert not window._header_goal.isHidden()
    window._clear_chat_goal()
    assert window._header_goal.isHidden()


def test_tags_in_a_shortened_goal_are_read_as_text(app):
    from gui.components.panel import ShortLabel

    label = ShortLabel("Make the <h1>heading</h1> bigger", QFont(), "TEXT")
    label.set_note("Goal of this chat")
    label.resize(40, 20)
    label.grab()
    assert "&lt;h1&gt;heading" in label.toolTip()


def test_the_tabs_fill_their_tray_and_drop_the_icons_first(app):
    from gui.components.panel import PanelTabs

    tabs = PanelTabs(("chat.svg", "clock.svg", "list.svg"))
    for name in ("CHAT", "CONTEXT", "TASKS"):
        tabs.addTab(QWidget(), name)
    tabs.setStyleSheet(tabs.qss())
    bar = tabs.tabBar()
    icons = {}
    for width in (296, 268, 210):
        tabs.resize(width, 300)
        tabs.show()
        app.processEvents()
        assert bar.width() == width
        assert bar.tabRect(2).right() == width - 1
        icons[width] = bar.shows_icons()
    assert icons == {296: True, 268: True, 210: False}
    tabs.close()


@pytest.mark.parametrize("size", ((820, 580), (1000, 700), (1440, 860)))
def test_header_panels_and_sphere_stand_side_by_side(window, app, size):
    window.resize(*size)
    window.show()
    QTest.qWait(50)

    def place(widget):
        corner = widget.mapTo(window, QPoint(0, 0))
        return corner.x(), corner.y(), widget.width(), widget.height()

    pad, gap = (28, 20) if size[0] >= 1200 else (12, 12)
    header, left, hud, right = map(
        place,
        (window._header_bar, window._left_panel, window.hud, window._right_panel),
    )
    assert header == (pad, pad, size[0] - 2 * pad, 54)
    assert left[:2] == (pad, pad + 54 + gap)
    assert hud[0] == left[0] + left[2] + gap
    assert right[0] == hud[0] + hud[2] + gap
    assert right[0] + right[2] == size[0] - pad
    assert left[1] + left[3] == right[1] + right[3] == size[1] - 34 - gap
    assert left[2] >= 260 and right[2] >= 300


def test_both_ways_to_stop_are_in_view_on_every_tab(window, app):
    window.resize(820, 580)
    window.show()
    whole = window._right_panel.rect()
    for state in ("LISTENING", "THINKING"):
        window._apply_state(state)
        for tab in range(window._work_tabs.count()):
            window._work_tabs.setCurrentIndex(tab)
            app.processEvents()
            for button in (window._interrupt_btn, window._stop_all_btn):
                assert button.isVisible() and button.isEnabled()
                corner = button.mapTo(window._right_panel, QPoint(0, 0))
                assert whole.contains(button.rect().translated(corner))
        red = "RED_TEXT" if state == "THINKING" else ""
        assert window._interrupt_btn.tone == red
        assert C.RED_TEXT in _colours(window._stop_all_btn)


def test_the_computer_control_pill_holds_the_choices_and_their_settings(window):
    pill = window._access_status_button
    menu = pill.menu()
    menu.aboutToShow.emit()
    words = [action.text() for action in menu.actions() if not action.isSeparator()]
    assert words[:4] == ["Off", "Ask first", "On", "Plan only"]
    assert words[-1] == "Computer control settings…"
    window._refresh_access_status()
    assert pill.menu() is menu, "it may still be open"

    pill.setText("Computer control: Ask first")
    pill.resize(pill.sizeHint())
    assert pill.shown_text() == "Computer control: Ask first"
    pill.resize(pill.minimumSizeHint())
    assert pill.shown_text() == "Ask first"


def test_the_plus_of_the_message_field_holds_file_goal_and_recordings(window):
    menu = window._chat_add_button.menu()
    names = [action.text() for action in menu.actions()]
    assert names == ["File", "Set a goal...", "Lecture recordings"]
    assert "screenshot" in window._chat_add_button.toolTip()


def test_a_lecture_recording_shows_its_time_in_red(window, app):
    window.show()
    assert not window._lecture_time_lbl.isVisible()
    window._lecture_recorder = SimpleNamespace(recording=True)
    window._lecture_started_monotonic = time.monotonic() - 754
    try:
        window._update_lecture_button()
        app.processEvents()
        assert window._lecture_time_lbl.text() == "00:12:34"
        assert window._lecture_time_lbl.isVisible()
        assert C.RED_TEXT in _colours(window._lecture_btn)
    finally:
        window._lecture_recorder = None
    window._update_lecture_button()
    assert not window._lecture_time_lbl.isVisible()


def test_an_attached_file_is_named_above_the_message_field(window, tmp_path):
    assert window._file_hint.isHidden()
    report = tmp_path / "report.pdf"
    report.write_bytes(b"0" * 2048)
    window._on_file_selected(str(report))
    assert not window._file_hint.isHidden()
    assert "report.pdf" in window._file_hint.text()


def test_failed_and_waiting_answers_have_a_colour_of_their_own(window):
    turns = [
        {"id": "a", "request": "One", "result": "It broke", "status": "error"},
        {"id": "b", "request": "Two", "result": "", "status": "pending"},
    ]
    with patch.object(window, "_active_chat_turns", return_value=turns):
        window._refresh_chat()
    document = window._chat_view.document()

    def colour(words):
        return document.find(words).charFormat().foreground().color().name()

    assert colour("It broke") == C.MUTED_C_TEXT.lower()
    assert "Error" in document.toPlainText(), "not by colour alone"
    assert colour("Waiting") == C.TEXT_DIM.lower()
    assert colour("One") == C.TEXT_MED.lower()


def test_every_system_detail_is_in_view_on_a_laptop(window, app):
    window.resize(1440, 810)
    window.show()
    QTest.qWait(50)
    rows = window._left_panel.findChild(DetailRows)
    area = rows.parentWidget()
    while not isinstance(area, QScrollArea):
        area = area.parentWidget()
    assert area.verticalScrollBar().maximum() == 0
    window.resize(1440, 1000)
    QTest.qWait(50)
    assert {label.height() for label in rows.findChildren(QWidget)} == {21}


def _colours(widget) -> set[str]:
    image = widget.grab().toImage()
    return {
        image.pixelColor(x, y).name()
        for x in range(image.width())
        for y in range(image.height())
    }


def test_a_missing_reading_is_not_drawn_as_a_warning(app):
    gauge = MetricGauge("TMP", C.MUTED_C, "THERMAL", theme_token="MUTED_C")
    gauge.set_value(40, "40°C")
    gauge.set_unavailable()
    assert gauge._text == "N/A" and gauge._display_value == 0
    assert C.MUTED_C not in _colours(gauge)
    gauge.set_value(40, "40°C")
    gauge._set_display_value(40)  # where its animation ends
    assert C.MUTED_C in _colours(gauge)


def test_gauge_and_chart_agree_on_what_is_high(app):
    assert level_colour(90, C.WARM) == C.RED
    assert level_colour(70, C.WARM) == C.ACC
    assert level_colour(20, C.WARM) == C.WARM
    assert [level_text(value) for value in (90, 70, 20)] == [
        C.RED_TEXT,
        C.ACC_TEXT,
        C.TEXT,
    ]
    chart = _chart(10, 50)
    assert C.RED not in _colours(chart)
    chart.set_values(10, 95)  # memory: its dashed line, no other mark
    seen = _colours(chart)
    assert C.RED in seen and C.PRI in seen


def _chart(cpu: float, memory: float, **options) -> MetricTrendChart:
    chart = MetricTrendChart("LOAD HISTORY", "COLLECTING", "MEM", **options)
    chart.resize(292, 128)
    for _ in range(chart.KEPT):
        chart.set_values(cpu, memory)
    return chart


def test_the_load_line_is_ice_when_low_and_gold_when_it_rises(app):
    low, high = _colours(_chart(20, 10)), _colours(_chart(60, 10))
    assert C.PRI in low and C.WARM not in low
    assert C.WARM in high and C.ACC not in high


def test_fast_traffic_is_not_drawn_as_a_warning(app):
    gauge = MetricGauge("NET", C.PRI, theme_token="PRI", open_ring=True, alarm=False)
    gauge.set_value(100, "40.0 MB/s")
    gauge._set_display_value(100)
    for widget in (gauge, _chart(100, 100, load=False)):
        seen = _colours(widget)
        assert C.PRI in seen
        assert not seen & {C.ACC, C.RED, C.WARM}


def test_a_short_history_does_not_claim_the_whole_minute(app):
    chart = MetricTrendChart("LOAD HISTORY", "COLLECTING", "MEM")
    plot = QRectF(0, 0, 291, 82)
    for value in (10, 20, 30):
        chart.set_values(value, 0)
    points = chart._curve(plot, 0)
    assert points[-1].x() == plot.right() - 5
    assert points[0].x() > plot.right() - 30
    for _ in range(chart.KEPT):
        chart.set_values(10, 0)
    assert abs(chart._curve(plot, 0)[0].x() - 1) < 0.01


def test_a_ring_says_what_is_missing_and_reads_out_what_is_there(app):
    gauge = MetricGauge("GPU", C.WARM, theme_token="WARM", missing="NO READING")
    gauge.set_unavailable()
    assert gauge.accessibleDescription() == "N/A NO READING"
    gauge.set_value(12, "12%", "3.1 / 8 GB")
    assert gauge.accessibleName() == "GPU"
    assert gauge.accessibleDescription() == "12% 3.1 / 8 GB"


def test_painted_words_follow_a_live_switch_of_the_language(window):
    gauge, chart = window._gauge_gpu, window._trend_chart
    gauge.set_unavailable()
    retranslate_widget_tree(window._left_panel, "en", "ru")
    assert gauge._line_below() == "НЕТ ДАННЫХ"
    assert gauge.accessibleDescription() == "N/A НЕТ ДАННЫХ"
    assert window._gauge_mem._label == window._gauge_mem.accessibleName() == "ПАМ"
    assert (chart._title, chart._memory_label) == ("ИСТОРИЯ ЗАГРУЗКИ", "ПАМ")
    assert chart._times == ("60 с", "30 с", "Сейчас")
    retranslate_widget_tree(window._left_panel, "ru", "en")
    assert gauge._line_below() == "NO READING" and chart._times[2] == "Now"


def test_tooltips_in_the_system_page_have_a_background(window):
    window.show()
    details = window._detail_rows
    value = details._values["user"]
    for widget in (
        window._gauge_cpu,
        window._trend_chart,
        details.names["temperature"],
        value,
    ):
        QToolTip.showText(QPoint(5, 5), "words", widget)
        tips = [
            shown
            for shown in QApplication.topLevelWidgets()
            if shown.inherits("QTipLabel") and shown.isVisible()
        ]
        assert tips
        image = tips[0].grab().toImage()
        assert image.pixelColor(image.width() // 2, 2).alpha() == 255
        QToolTip.hideText()


def test_the_system_page_is_not_cut_in_the_smallest_window(window):
    window.resize(window.minimumSize())
    window.show()
    QTest.qWait(50)
    room = window._system_scroll.viewport().width()
    assert window._system_scroll.widget().width() <= room


def test_a_long_fact_is_shortened_and_kept_whole_in_its_tooltip(app):
    rows = DetailRows([("user", "User")])
    rows.resize(180, 21)
    rows.set_value("user", "a.very.long.account.name.of.a.company / Active")
    rows.grab()
    assert rows._values["user"].toolTip() == rows.text("user")
    rows.set_value("user", "me / Active")
    rows.grab()
    assert rows._values["user"].toolTip() == ""


def test_system_details_hold_every_reading_the_gauges_do_not_show(window):
    readings = {
        **implementation._metrics.snapshot(),
        "tmp": 91.0,
        "gpu": -1.0,
        "process_count": 231,
        "cpu_cores_physical": 16,
        "cpu_cores_logical": 32,
        "cpu_freq_mhz": 3100.0,
        "mem_total_bytes": 32 * 1024**3,
        "mem_available_bytes": 12 * 1024**3,
        "net": 1.5,
        "net_download_bps": 1.3 * 1024**2,
        "net_upload_bps": 0.2 * 1024**2,
    }
    details = window._detail_rows
    with patch.object(implementation._metrics, "snapshot", return_value=readings):
        window._update_metrics()
        assert details.text("temperature") == "91 °C"
        assert C.RED_TEXT in details._values["temperature"].styleSheet()
        assert details.text("threads") == "32"
        assert details.text("processes") == "231"
        assert details.text("memory") == "20.0 / 32.0 GB"
        assert re.fullmatch(r"\d\d+:\d\d:\d\d", details.text("uptime"))
        assert details.text("os") and details.text("user")
        assert window._gauge_cpu._detail == "16 CORES · 3.1 GHz"
        assert window._gauge_mem._detail == "20.0 / 32 GB"
        assert window._gauge_net._detail == "DL 1.3 / UL 0.2"
        assert window._gauge_gpu._text == "N/A"
        readings.update(tmp=-1.0, mem_total_bytes=0, cpu_cores_physical=0)
        readings["cpu_freq_mhz"] = -1.0
        window._update_metrics()
    assert details.text("temperature") == details.text("memory") == "N/A"
    assert window._gauge_cpu._detail == "LOAD" and window._gauge_mem._detail == ""


def test_tooltips_use_the_theme(app):
    ThemeManager.for_app(app)._apply_native_palette()
    palette = QToolTip.palette()
    assert palette.color(QPalette.ColorRole.ToolTipBase).name() == C.PANEL
    assert palette.color(QPalette.ColorRole.ToolTipText).name() == C.TEXT.lower()


@pytest.mark.parametrize("palette", (_DARK, _LIGHT), ids=("dark", "light"))
def test_dim_text_can_be_read_on_every_panel(palette):
    words = [name for name in palette if name.endswith("_TEXT")]
    for word in ("TEXT", "TEXT_MED", "TEXT_DIM", "WHITE", *words):
        for ground in ("BG", "DARK", "PANEL", "PANEL_HI", "PANEL2", "PANEL3"):
            ratio = contrast(palette[word], palette[ground])
            assert ratio >= 4.5, (word, ground, round(ratio, 2))
    for fill in ("RED", "GREEN_D"):
        assert contrast(palette["ON_STATUS"], palette[fill]) >= 4.5, fill


def test_a_new_centrepiece_and_the_showcase_reach_the_real_window(window):
    # Both looked for an attribute that only the stand-in of a test had.
    with patch("memory.config_manager.save_hud_style"):
        window._set_hud_style("orbital")
        assert window.hud.hud_style == "orbital"
        window._set_hud_style("helix")
        assert window.hud.hud_style == "helix"
    window._apply_showcase_state("SPEAKING")
    assert window.hud.speaking
    window._apply_showcase_state("MUTED")
    assert window.hud.muted and not window._muted
    window._reset_showcase_state()
    assert not window.hud.muted and not window.hud.speaking


@pytest.fixture
def hud(app):
    canvas = implementation.HudCanvas("", "JARVIS")
    canvas.set_hud_style("graphite")
    canvas.resize(640, 650)
    yield canvas
    canvas._tmr.stop()
    canvas.close()


def test_a_double_click_on_the_sphere_mutes_and_beside_it_does_not(hud):
    hud.grab()
    x, y, radius = Centrepiece.place(640, 650)
    asked = []
    hud.muteToggleRequested.connect(lambda: asked.append(1))
    left = Qt.MouseButton.LeftButton
    QTest.mouseDClick(hud, left, pos=QPoint(round(x + radius), round(y)))
    assert asked == [1]
    QTest.mouseDClick(hud, left, pos=QPoint(round(x + 1.4 * radius), round(y)))
    assert asked == [1]


@pytest.mark.parametrize(
    "state, shape",
    [
        ("SLEEPING", "resting"),
        ("INITIALISING", "resting"),
        ("IDLE", "resting"),
        ("LISTENING", "listening"),
        ("PROCESSING", "thinking"),
        ("THINKING", "thinking"),
        ("SPEAKING", "speaking"),
    ],
)
def test_the_sphere_only_claims_to_listen_when_it_does(hud, state, shape):
    hud.set_activity_state(state)
    assert hud._shown_state()[:2] == (shape, state)
    hud.muted = True
    assert hud._shown_state()[0] == "muted"


def test_every_word_of_the_centrepiece_is_translated(hud):
    from memory.translations import translate

    states = ("LISTENING", "THINKING", "PROCESSING", "SPEAKING", "SLEEPING")
    for muted, hud.talk_keys in ((False, ""), (False, "Ctrl+Space"), (True, "")):
        hud.muted = muted
        for state in (*states, "INITIALISING", "IDLE"):
            hud.set_activity_state(state)
            for text in filter(None, hud._shown_state()[1:]):
                for language in ("ru", "uz"):
                    assert translate(text, language) != text, (language, text)


def test_the_hint_names_the_keys_while_push_to_talk_is_on(window):
    from core.hotkey import chord_label
    from memory import config_manager

    window._muted = window.hud.muted = False
    window._apply_state("LISTENING")
    hints = []
    paint = window.hud._centrepiece.paint
    with patch.object(
        window.hud._centrepiece,
        "paint",
        lambda *a, **k: (hints.append(k["hint"]), paint(*a, **k)),
    ):
        assert not config_manager.get_push_to_talk_enabled()
        window._toggle_ptt()
        window.hud.grab()
        window._toggle_ptt()
        window.hud.grab()
    assert hints[0] == f"Hold [{chord_label()}] to speak"
    assert "speak now" in hints[-1]


def test_a_quiet_change_of_state_is_drawn_in_low_resource_mode(app, hud):
    hud.show()
    app.processEvents()
    hud.set_low_resource_visuals(True)
    app.processEvents()
    assert not hud._tmr.isActive()
    before = hud.grab().toImage()
    painted = []
    paint = hud._centrepiece.paint
    with patch.object(
        hud._centrepiece, "paint", lambda *a, **k: (painted.append(a[4]), paint(*a, **k))
    ):
        hud.set_activity_state("SLEEPING")
        app.processEvents()
        hud.muted = True
        hud.set_activity_state("MUTED")
        app.processEvents()
    assert painted == ["resting", "muted"]
    assert hud.grab().toImage() != before


def test_the_grid_runs_on_from_the_window_into_the_centrepiece(window, app):
    window.resize(1200, 800)
    window.show()
    app.processEvents()
    central, hud = window.centralWidget(), window.hud
    corner = hud.mapTo(window, QPoint(0, 0))
    assert corner.x() > 0 and corner.y() > 0
    # The ground alone, as it is behind the canvas.
    ground = QImage(central.size(), QImage.Format.Format_RGB32)
    central.render(ground, flags=QWidget.RenderFlag.DrawWindowBackground)
    canvas = hud.grab().toImage()
    lines = {C.GRID}
    top = hud.height() - 1  # below the hint, where nothing else is drawn
    row = [x for x in range(hud.width()) if canvas.pixelColor(x, top).name() in lines]
    y = corner.y() + top
    behind = [
        x
        for x in range(hud.width())
        if ground.pixelColor(corner.x() + x, y).name() in lines
    ]
    assert row and row == behind
    assert {b - a for a, b in zip(row, row[1:])} == {45}


def test_the_fonts_of_the_window_come_with_jarvis(app):
    from PyQt6.QtGui import QFontInfo

    from gui.themes.typography import load_fonts, mono_font, ui_font

    families = load_fonts()
    assert "Inter" in families and "JetBrains Mono" in families
    assert QFontInfo(ui_font(14)).family() == "Inter"
    assert QFontInfo(mono_font(14)).family() == "JetBrains Mono"
