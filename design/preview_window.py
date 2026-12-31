r"""Render the whole Qt window with sample data to a PNG file.

    .venv\Scripts\python.exe design\preview_window.py --state listening
    .venv\Scripts\python.exe design\preview_window.py --state muted --mode light
    .venv\Scripts\python.exe design\preview_window.py --lang ru --size 1000x760

It uses a temporary profile, sample readings and a sample conversation, and it
never calls apply_ui_theme(), which would save the theme of the real app.
No window is shown. preview_look.py is the one for the centrepiece alone.
--time measures how long the window takes to repaint its centrepiece.
"""

from __future__ import annotations

import argparse
import os
import random
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_PROFILE = tempfile.mkdtemp(prefix="jarvis-window-")
os.environ["JARVIS_PROFILE_DIR"] = os.environ["JARVIS_DATA_DIR"] = _PROFILE
os.environ["QT_QPA_PLATFORM"] = "offscreen"

GB = 1024**3
READINGS = {
    "cpu": 42.0,
    "mem": 61.0,
    "net": 2.0,
    "gpu": -1.0,
    "tmp": 48.0,
    "process_count": 231,
    "cpu_freq_mhz": 3100.0,
    "cpu_cores_physical": 16,
    "cpu_cores_logical": 32,
    "mem_total_bytes": 32 * GB,
    "mem_available_bytes": int(12.5 * GB),
    "net_download_bps": 1.6 * 1024**2,
    "net_upload_bps": 0.4 * 1024**2,
}
CONVERSATION = (
    "You: Show the weather in Tashkent",
    "JARVIS: It is 7 degrees and clear. It stays dry until the evening.",
    "You: Run the build sequence for task #402",
    "JARVIS: The dependencies are ready. Build #402 waits for your confirmation.",
)
LEVELS = {"listening": 0.35, "thinking": 0.0, "speaking": 0.72, "muted": 0.0}


def _size(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)x(\d+)", text)
    if not match:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, e.g. 1440x810")
    return int(match[1]), int(match[2])


def measure(window, style: str, state: str) -> None:
    """Print the time of one repaint of the centrepiece inside the window."""
    hud, ground = window.hud, window.centralWidget()
    redrawn = []
    painted = type(ground).paintEvent
    with patch.object(
        type(ground),
        "paintEvent",
        lambda self, event: (redrawn.append(1), painted(self, event))[1],
    ):
        times = []
        for frame in range(205):
            hud._core_phase += 1 / 30
            hud._orb_rot += 1 / 60
            started = time.perf_counter()
            hud.repaint()
            times.append((time.perf_counter() - started) * 1000)
    times = sorted(times[5:])  # the first pictures fill the caches
    print(
        f"{style} {state}, {hud.width()}x{hud.height()}: median "
        f"{times[100]:.2f} ms, 95% {times[190]:.2f} ms; "
        f"the ground behind it was redrawn {len(redrawn)} times"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "design" / "out")
    parser.add_argument("--name", default="", help="file name; window-<state> if empty")
    parser.add_argument("--state", choices=tuple(LEVELS), default="listening")
    parser.add_argument("--mode", choices=("dark", "light"), default="dark")
    parser.add_argument("--accent", default="", help="hex colour, e.g. #ff8a3d")
    parser.add_argument("--style", default="", help="centrepiece, e.g. helix")
    parser.add_argument("--lang", choices=("en", "ru", "uz"), default="en")
    parser.add_argument("--size", type=_size, default=(1440, 810))
    parser.add_argument("--left", type=int, default=0, help="width of the left panel")
    parser.add_argument("--time", action="store_true", help="measure painting")
    args = parser.parse_args()

    from PyQt6.QtCore import QCoreApplication, Qt

    # QtWebEngine, which the main window imports, needs this first.
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    from gui.themes import tokens
    from gui.themes.typography import load_fonts

    load_fonts()
    tokens.THEME_MODE = args.mode  # in memory only
    if not tokens.apply_ui_accent(args.accent or tokens.DEFAULT_UI_COLOR):
        parser.error(f"not a colour: {args.accent}")

    from gui.app import main_window as implementation
    from gui.components.sphere import START_TIME, START_TURN

    readings = {**implementation._metrics.snapshot(), **READINGS}
    random.seed(7)  # the same picture every time
    window_type = implementation.MainWindow
    build_header = window_type._build_header

    def windows_header(window):
        """The header as on Windows, where it holds the window's buttons."""
        real = window._custom_chrome_enabled
        window._custom_chrome_enabled = True
        try:
            return build_header(window)
        finally:
            window._custom_chrome_enabled = real

    with (
        patch.object(implementation._metrics, "snapshot", return_value=readings),
        patch.object(implementation, "_apply_windows_system_cursor"),
        patch.object(implementation, "_restore_windows_system_cursors"),
        patch("memory.config_manager.get_ui_language", return_value=args.lang),
        patch.object(window_type, "_detect_ui_language", return_value=args.lang),
        patch.object(window_type, "_build_header", windows_header),
        patch.object(window_type, "_check_config", return_value=True),
        patch.object(window_type, "_show_setup"),
        patch.object(window_type, "_show_initial_language_picker"),
    ):
        window = window_type("")
        window.is_connected = lambda: True
        window.resize(*args.size)
        window.show()
        for line in CONVERSATION:
            window._record_history_line(line)
        for step in range(60):
            readings["cpu"] = 32.0 + 14.0 * random.random() + step / 6
            readings["mem"] = 60.0 + random.random()
            window._update_metrics()
        readings.update(cpu=READINGS["cpu"], mem=READINGS["mem"])
        window._update_metrics()
        if args.style:
            window.hud.set_hud_style(args.style)
        if args.left:
            rest = sum(window._main_splitter.sizes()) - args.left
            window._main_splitter.setSizes([args.left, rest])
            window._update_advanced_telemetry_visibility()
        window._apply_showcase_state(args.state.upper())
        QTest.qWait(900)  # layout and the gauges' animation
        hud = window.hud
        hud._tmr.stop()
        hud._live_amp = hud._amp_disp = LEVELS[args.state]
        hud._core_phase, hud._orb_rot = START_TIME, START_TURN
        if args.time:
            measure(window, args.style or "default style", args.state)
            return 0
        picture = window.grab()

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.name or 'window-' + args.state}.png"
    if not picture.save(str(target)):
        print(f"could not write {target}")
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(_PROFILE, ignore_errors=True)
    sys.stdout.flush()
    os._exit(code)  # no window threads may keep a finished preview alive
