"""The boards of daily use keep the rules of design/LOOK.md: every text can be
read, none is cut off or lies on another, and in low-resource mode nothing moves."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("PyQt6.QtWidgets")

from core.qt.QtCore import QRectF
from core.qt.QtGui import QFontDatabase, QFontMetricsF
from core.qt.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "design"))
import look_boards as made
from plugins import _disk_map_core as disk
from plugins import _live_panels_core as boards

LANGUAGES = ("en", "ru", "uz")
LEAST = 12  # px on the screen, when the window has its first size


@pytest.fixture
def show(monkeypatch):
    app = QApplication.instance() or QApplication([])
    assert QFontDatabase.families(), "without fonts every letter is a box: QT_QPA_FONTDIR"
    shown = []

    def show(kind, theme="dark", language="en", scale=100, low=False):
        made.look(theme, language, scale, low, put=monkeypatch.setattr)
        stage, board = made.show(kind, language, put=monkeypatch.setattr)
        shown.append(stage)
        # As large as the look asks for, also where the screen is small.
        stage.resize(stage.look.px(1100), stage.look.px(720))
        app.processEvents()
        return board

    yield show
    boards._boards.clear()
    boards._watch = None
    boards.wear(None)
    for stage in shown:
        stage.hide()
        stage.deleteLater()


class _Seen:
    """What a board has drawn: its texts with their places, and what is around."""

    def __init__(self, board, monkeypatch):
        self.texts, self.around, self.rings = [], [], []
        self.tooltip = None
        text, panel = board.text, board.panel
        ring, block = board.ring, getattr(board, "block", None)

        def see_text(p, x, y, s, font, col, align="l", valign="top", **more):
            if s:
                size = QFontMetricsF(font)
                ink, up, down = size.tightBoundingRect(s), size.ascent(), size.descent()
                left = x - {"l": 0, "c": 0.5, "r": 1}[align] * size.horizontalAdvance(s)
                base = {
                    "top": y - font.pixelSize() * 0.14 + up,
                    "mid": y + (up - down) / 2,
                }.get(valign, y)
                self.texts.append((s, ink.translated(left, base), font, col))
            return text(p, x, y, s, font, col, align, valign, **more)

        def see_panel(p, r, *rest, **more):
            self.around.append(QRectF(r))
            panel(p, r, *rest, **more)

        def see_block(p, r, *rest):
            self.around.append(QRectF(r))
            block(p, r, *rest)

        def see_ring(p, cx, cy, r, *rest, **more):
            self.rings.append((cx, cy, r - max(10.0, r / 7) / 2))
            ring(p, cx, cy, r, *rest, **more)

        monkeypatch.setattr(board, "text", see_text)
        monkeypatch.setattr(board, "panel", see_panel)
        monkeypatch.setattr(board, "ring", see_ring)
        if block:
            monkeypatch.setattr(board, "block", see_block)
            board._pix.clear()  # the map is kept as a picture
        self.picture = board.grab().toImage()
        monkeypatch.setattr(board, "text", lambda p, x, y, s, f, *_, **__: (
            QFontMetricsF(f).horizontalAdvance(s)
        ))
        if block:
            board._pix.clear()
        self.ground = board.grab().toImage()  # the same without a word
        self.scale, self.left, self.top = board._xf()

    def contrast(self, place, col) -> float:
        """The text against what lies under it, where that is worst but for a few
        points: a thin line may touch a letter."""
        found = []
        for i in range(24):
            for j in range(6):
                x = place.left() + place.width() * (i + 0.5) / 24
                y = place.top() + place.height() * (j + 0.5) / 6
                under = self.ground.pixelColor(
                    int(x * self.scale + self.left), int(y * self.scale + self.top)
                )
                one = boards.lightness(col)
                two = boards.lightness((under.red(), under.green(), under.blue()))
                found.append((max(one, two) + 0.05) / (min(one, two) + 0.05))
        return sorted(found)[len(found) // 10]


def _faults(seen) -> list[str]:
    wrong = []
    for text, place, font, col in seen.texts:
        if "…" in text:
            wrong.append(f"cut off: {text}")
        if not QRectF(0, 0, boards.W, boards.H).contains(place):
            wrong.append(f"outside the board: {text}")
        homes = [r for r in seen.around if r.contains(place.left() + 1, place.center().y())]
        # A smaller one inside a larger one comes later.
        if homes and not homes[-1].adjusted(3, 2, -3, -2).contains(place):
            wrong.append(f"over the edge of its part: {text}")
        for cx, cy, inner in seen.rings:
            if abs(place.center().x() - cx) < 2 and abs(place.center().y() - cy) < inner:
                far = max(
                    (x - cx) ** 2 + (y - cy) ** 2
                    for x in (place.left(), place.right())
                    for y in (place.top(), place.bottom())
                )
                if far**0.5 > inner - 6:
                    wrong.append(f"over its ring: {text}")
        if font.pixelSize() * seen.scale < LEAST * seen.look:
            wrong.append(f"too small: {text}")
        contrast = seen.contrast(place, col)
        if contrast < 4.5:
            wrong.append(f"hard to read, {contrast:.1f}: {text}")
    for i, (text, place, *_) in enumerate(seen.texts):
        for other, there, *_ in seen.texts[i + 1 :]:
            both = place.intersected(there)
            if both.width() > 1 and both.height() > 1:
                wrong.append(f"on another text: {text} / {other}")
    return wrong


# Boards with a small window of words over them, which hides what is under it.
_OVER = ("weather pointed", "disk pointed")


@pytest.mark.parametrize("kind", made.KINDS + tuple(k for k in made.MORE if k not in _OVER))
@pytest.mark.parametrize("theme", ("dark", "light", "contrast"))
def test_every_text_fits_and_can_be_read(show, monkeypatch, kind, theme):
    wrong = []
    for language in LANGUAGES:
        for scale in (100, 150):
            seen = _Seen(show(kind, theme, language, scale), monkeypatch)
            seen.look = scale / 100
            assert len(seen.texts) > 1
            wrong += [f"{language} {scale} %, {one}" for one in _faults(seen)]
    assert not wrong, "\n".join(wrong)


@pytest.mark.parametrize("language", LANGUAGES)
def test_what_the_pointer_tells_is_whole(show, monkeypatch, language):
    for kind, last in (("weather pointed", 1), ("disk pointed", 3)):
        seen = _Seen(show(kind, "light", language), monkeypatch)
        seen.look = 1
        # Its words are drawn last, on a ground of their own.
        words = seen.texts[-last:] if kind.startswith("disk") else [
            one for one in seen.texts if "  ·  " in one[0]
        ][:1]
        seen.texts, seen.around, seen.rings = words, [], []
        assert words and not _faults(seen)


@pytest.mark.parametrize("kind", [k for k in made.KINDS if k != "disk scan"])
def test_in_low_resource_mode_a_board_stands_still(show, kind):
    board = show(kind, low=True)
    assert boards.LOW and board.frame.interval() >= 1000
    first = board.grab().toImage()
    made._Clock.pass_time()
    assert board.grab().toImage() == first


def test_rain_falls_only_where_it_may(show):
    storm = made.weather()
    storm["current"]["weather_code"] = 95
    for low in (False, True):
        board = show("weather", low=low)
        board.set_data(board.place, storm)
        board.grab()
        assert bool(board.particles) is not low


def test_the_old_window_keeps_its_words(monkeypatch):
    from core import i18n

    monkeypatch.setattr(i18n, "current", lambda: "ru")
    boards.wear(None)
    assert boards.head("Humidity") == "HUMIDITY"
    assert boards.say("{size} GB free", size=3) == "3 GB free"
    assert disk.told_size(3 * 1024**3) == "3.0 GB" and disk.number(12345) == "12,345"
