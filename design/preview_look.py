"""Render JARVIS's Qt centrepiece and colour tokens to PNG files.

    .venv\\Scripts\\python.exe design\\preview_look.py --out design\\out --name current
    .venv\\Scripts\\python.exe design\\preview_look.py --accent "#ff8a3d" --mode light
    .venv\\Scripts\\python.exe design\\preview_look.py --variant reactor_core --low
    .venv\\Scripts\\python.exe design\\preview_look.py --variant reactor_core --time

One sheet per run: four states of the HUD, sample controls and the palette.
A variant is design/variants/<name>.py with any of
    tokens(C)                              change colours on the token class
    paint(hud, p, cx, cy, r, W, H)         draw the centrepiece instead of the orb
    setup(HudCanvas, styles)               change the card, label or control styles
so ideas can be compared before the app itself is changed.
It uses a temporary profile and never calls apply_ui_theme(), which would save
the theme of the real app. No window is shown.
--time measures how long one picture takes to paint instead of drawing a sheet.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_PROFILE = tempfile.mkdtemp(prefix="jarvis-look-")
os.environ["JARVIS_PROFILE_DIR"] = os.environ["JARVIS_DATA_DIR"] = _PROFILE

STATES = (
    ("LISTENING", 0.25, False),
    ("THINKING", 0.0, False),
    ("SPEAKING", 0.7, False),
    ("LISTENING", 0.0, True),
)
HUD = 440
STRIP = 210
TIME_SIZE = (640, 650)
TIME_FRAMES = 200


def measure(HudCanvas, styles: list[str], low: bool) -> None:
    """Print the painting time per style, state and display scale."""
    from PyQt6.QtGui import QImage

    from gui.components.sphere import START_TIME, START_TURN

    print(f"{TIME_SIZE[0]}x{TIME_SIZE[1]}, {TIME_FRAMES} pictures each, in ms")
    print(f"{'style':<10} {'scale':>5}  {'state':<10} {'median':>7} {'95%':>7}")
    for style in styles:
        for scale in (1.0, 1.5):
            image = QImage(
                *(round(side * scale) for side in TIME_SIZE),
                QImage.Format.Format_ARGB32_Premultiplied,
            )
            image.setDevicePixelRatio(scale)
            for state, level, muted in STATES:
                random.seed(7)
                hud = HudCanvas("", "JARVIS")
                hud.hud_style = "orbital" if style == "variant" else style
                hud._low_resource_visuals = low
                hud.resize(*TIME_SIZE)
                hud.muted = muted
                hud.set_activity_state(state)
                hud._tmr.stop()
                hud._amp_disp = level
                times = []
                for frame in range(TIME_FRAMES + 5):
                    hud._core_phase = START_TIME + frame / 30
                    hud._orb_rot = START_TURN + frame / 60
                    started = time.perf_counter()
                    hud.render(image)
                    times.append((time.perf_counter() - started) * 1000)
                hud.deleteLater()
                times = sorted(times[5:])  # the first pictures fill the caches
                name = "MUTED" if muted else state
                print(
                    f"{style:<10} {scale:>5}  {name:<10} "
                    f"{times[len(times) // 2]:>7.2f} "
                    f"{times[int(len(times) * 0.95)]:>7.2f}"
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "design" / "out")
    parser.add_argument("--name", default="", help="file name; the variant by default")
    parser.add_argument("--variant", default="", help="a file in design/variants")
    parser.add_argument("--style", default="graphite", help="e.g. helix")
    parser.add_argument("--low", action="store_true", help="as in Low-resource mode")
    parser.add_argument("--accent", default="", help="hex colour, e.g. #ff8a3d")
    parser.add_argument("--mode", choices=("dark", "light"), default="dark")
    parser.add_argument("--time", action="store_true", help="measure painting")
    args = parser.parse_args()

    from PyQt6.QtCore import QCoreApplication, QRectF, Qt
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import (
        QApplication,
        QComboBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPushButton,
        QWidget,
    )

    # QtWebEngine, which the main window imports, needs this first.
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication([])
    from gui.themes import tokens
    from gui.themes.typography import load_fonts

    load_fonts()
    tokens.THEME_MODE = args.mode  # in memory only
    if not tokens.apply_ui_accent(args.accent or tokens.DEFAULT_UI_COLOR):
        parser.error(f"not a colour: {args.accent}")

    from gui.app.main_window import HudCanvas
    from gui.themes import styles
    from gui.themes.typography import mono_font, ui_font

    C = tokens.C
    if args.variant:
        path = ROOT / "design" / "variants" / f"{args.variant}.py"
        if not path.is_file():
            parser.error(f"no such variant: {path}")
        sys.path.insert(0, str(path.parent))  # for variants/_kit.py
        spec = importlib.util.spec_from_file_location(f"look_{args.variant}", path)
        variant = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(variant)
        if hasattr(variant, "tokens"):
            variant.tokens(C)
        if hasattr(variant, "paint"):
            HudCanvas._paint_orb3d = variant.paint  # in this process only
        if hasattr(variant, "setup"):
            variant.setup(HudCanvas, styles)
    if args.time:
        shown = ["variant"] if args.variant else ["graphite", "orbital", "core"]
        measure(HudCanvas, ["helix", *shown], args.low)
        return 0
    sheet = QImage(HUD * len(STATES), HUD + STRIP, QImage.Format.Format_ARGB32)
    sheet.fill(QColor(C.BG))
    painter = QPainter(sheet)

    for column, (state, level, muted) in enumerate(STATES):
        random.seed(7)  # the same points every time, so variants compare
        hud = HudCanvas("")
        hud.set_hud_style("orbital" if args.variant else args.style)
        hud._tmr.stop()
        hud._low_resource_visuals = args.low
        hud.resize(HUD, HUD)
        hud.muted = muted
        hud.set_activity_state(state)
        hud._tmr.stop()
        hud._amp_disp = hud._live_amp = level
        painter.drawPixmap(column * HUD, 0, hud.grab())
        hud.deleteLater()

    row = QWidget()
    row.setObjectName("card")
    row.setStyleSheet(styles._card_qss("card"))
    row.resize(HUD * len(STATES) - 32, 76)
    line = QHBoxLayout(row)
    title = QLabel("Panel title")
    title.setFont(ui_font(20))
    title.setStyleSheet(f"color:{C.TEXT}; background:transparent;")
    body = QLabel("Secondary text 0123")
    body.setFont(ui_font(12))
    body.setStyleSheet(f"color:{C.TEXT_MED}; background:transparent;")
    button, chosen = QPushButton("Button"), QPushButton("Selected")
    chosen.setCheckable(True)
    chosen.setChecked(True)
    for item in (button, chosen):
        item.setStyleSheet(styles._ghost_qss())
    field = QLineEdit("Text field")
    field.setStyleSheet(styles._input_qss())
    choice = QComboBox()
    choice.addItem("Choice")
    choice.setStyleSheet(styles._combo_qss())
    for item in (title, body, button, chosen, field, choice):
        line.addWidget(item)
    painter.drawPixmap(16, HUD + 10, row.grab())

    names = (
        "BG PANEL PANEL2 PANEL3 BORDER BORDER_B PRI PRI_DIM PRI_GHO "
        "TEXT TEXT_MED TEXT_DIM WHITE ACC ACC2 GREEN RED"
    ).split()
    width = sheet.width() / len(names)
    painter.setFont(mono_font(11))
    for index, name in enumerate(names):
        value = getattr(C, name)
        box = QRectF(index * width + 4, HUD + 100, width - 8, 50)
        painter.setPen(QColor(C.BORDER_B))
        painter.setBrush(QColor(value))
        painter.drawRect(box)
        painter.setPen(QColor(C.TEXT))
        painter.drawText(
            QRectF(index * width + 4, HUD + 156, width - 8, 40),
            Qt.AlignmentFlag.AlignHCenter,
            f"{name}\n{value}",
        )
    painter.end()

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.name or args.variant or 'current'}.png"
    if not sheet.save(str(target)):
        print(f"could not write {target}")
        return 1
    print(target)
    app.processEvents()
    return 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(_PROFILE, ignore_errors=True)
    sys.stdout.flush()
    os._exit(code)  # no window threads may keep a finished preview alive
