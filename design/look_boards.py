"""The boards of daily use as the new interface shows them, with made-up facts.

For tests/test_board_look.py and for design/look_sheet.py. Nothing is measured
on this computer and nothing is fetched.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "design")]

from look_data import NOW, TOLD, Computer, weather  # noqa: E402

KINDS = ("weather", "system", "battery", "battery none", "disk", "disk scan")
# The same boards after a click or with the pointer on them.
MORE = (
    "weather day",
    "weather pointed",
    "system cores",
    "battery low",
    "battery charging",
    "disk inside",
    "disk pointed",
)
GB = 1024**3


def _node(name: str, size: float, files: int, kind: int, inside=(), what: int = 0):
    """As _disk_map_core.py keeps a folder (0) or a file (1)."""
    return [name, int(size * GB), what, files, kind, list(inside)]


def _disk(running: bool):
    """A drive that was read, or is being read."""
    import threading

    tree = _node(
        "C:\\",
        412,
        918_000,
        7,
        (
            _node(
                "Users",
                201,
                412_000,
                0,
                (
                    _node("Videos", 96, 210, 0),
                    _node("Pictures", 41, 18_400, 1),
                    _node("Downloads", 33, 920, 3),
                    _node("Documents", 9, 5_300, 5),
                ),
            ),
            _node("Program Files", 88, 210_000, 4),
            _node("Windows", 47, 180_000, 4),
            _node("ProgramData", 21, 61_000, 7),
            _node("hiberfil.sys", 12, 1, 7, what=1),
            ["", 43 * GB, 3, 0, 7, None],
        ),
    )
    cats = [96, 41, 12, 33, 135, 9, 24, 19]
    done = {
        "root": "C:\\",
        "scanned": 369 * GB,
        "files": 918_231,
        "dirs": 143_870,
        "errors": 214,
        "cloud": 18 * GB,
        "used": 412 * GB,
        "total": 476 * GB,
        "free": 64 * GB,
        "gap": 43 * GB,
        "mount": True,
        "cats": [one * GB for one in cats],
        "secs": 41.7,
    }
    tops = [[one[0], one[1], one[4], True] for one in tree[5][:3]]
    return SimpleNamespace(
        root="C:\\",
        lock=threading.Lock(),
        state="running" if running else "done",
        prog={
            "files": 402_118,
            "bytes": 214 * GB,
            "dirs": 61_204,
            "cur": "C:\\Users\\Mark\\AppData\\Local\\Packages",
            "tops": tops,
        },
        tree=None if running else tree,
        sum={} if running else done,
        error="",
        used=412 * GB,
        t0=NOW.timestamp() - 14,
    )


def look(theme: str, language: str, scale: int = 100, low: bool = False, put=setattr):
    """The look and language, without the person's own settings."""
    from memory import config_manager as config

    chosen = config.LOOK_DEFAULTS | {"theme": theme, "scale": scale}
    put(config, "get_look", lambda: chosen)
    put(config, "get_low_resource", lambda: low)
    put(config, "get_ui_language", lambda: language)


def show(kind: str, language: str, put=setattr):
    """The window with this board in it, and the board."""
    from core.qt.QtCore import QPointF
    from core.qt.QtWidgets import QApplication
    from gui.stage import Stage
    from plugins import _battery_board, _disk_map_core
    from plugins import _live_panels_core as boards

    for module in (boards, _battery_board, _disk_map_core):
        put(module, "time", _Clock)
    stage = Stage(lambda _: None, lambda _: None)
    player = SimpleNamespace(
        _win=SimpleNamespace(_hud_cam_stack=stage._hud_cam_stack), stop_video=lambda: 0
    )
    kind, _, more = kind.partition(" ")
    if kind == "weather":
        name, country = TOLD[language]["city"]
        place = {"name": name, "country": country}
        made, facts = boards.WeatherBoard, None
        fill = lambda board: board.set_data(place, weather())  # noqa: E731
    elif kind == "disk":
        made, facts = _disk_map_core.DiskBoard, None
        fill = lambda board: board.set_scan(_disk(more == "scan"))  # noqa: E731
    else:
        made, facts = boards.SystemBoard, Computer.load
        if kind == "battery":
            made, facts = _battery_board.BatteryBoard, Computer.battery
        if more == "none":
            facts = {"present": False}
        if more == "charging":
            facts = facts | {"plugged": True, "percent": 41.0}
        if more == "low":
            facts = facts | {"percent": 9.0, "secsleft": 840, "health": 61.0}
        fill = lambda board: setattr(board, "sampler", Computer(facts))  # noqa: E731
    boards._boards.clear()
    boards._watch = None  # this window is another one
    assert boards._open(player, kind, made, fill)
    board = boards._boards[kind]
    stage.show()
    QApplication.processEvents()

    def settle():
        for _ in range(60):
            board.grab()
            _Clock.pass_time()
            if board.fade == 1 and not board.animating():
                break

    settle()
    if more == "day":
        board.clicked("day:2")
    elif more == "cores":
        board.clicked("tab:cores")
        board.proc_sel = 11
        board.proc_info = {"threads": 38, "since": "07:52", "status": "running"}
    elif more == "inside":
        board.clicked("t:0")
    elif more == "pointed":
        board.mouse = QPointF(800, 640) if kind == "weather" else QPointF(300, 500)
    if more:
        settle()
    board.last_input = 0.0
    board.grab()
    return stage, board


class _Clock:
    """Stands in for the module `time`: always the same day."""

    now = NOW.timestamp()

    import time as _real

    strftime, localtime, gmtime = _real.strftime, _real.localtime, _real.gmtime
    strptime, monotonic, sleep = _real.strptime, _real.monotonic, _real.sleep

    @classmethod
    def time(cls) -> float:
        return cls.now

    @classmethod
    def pass_time(cls) -> None:
        cls.now += 0.1


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from core.qt.QtWidgets import QApplication

    app = QApplication([])
    for name, theme, low in (
        ("dark", "dark", False),
        ("light", "light", False),
        ("low", "dark", True),
    ):
        for language in TOLD:
            look(theme, language, low=low)
            (folder / f"{name}-{language}").mkdir(exist_ok=True)
            for kind in KINDS:
                stage, _board = show(kind, language)
                stage.grab().save(str(folder / f"{name}-{language}" / f"board {kind}.png"))
                stage.deleteLater()
