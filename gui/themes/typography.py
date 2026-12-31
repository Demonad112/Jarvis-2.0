"""Platform-aware type system for native Qt interfaces."""

import logging
import platform

from PyQt6.QtGui import QFont, QFontDatabase

from core.runtime_paths import PATHS

_OS = platform.system()
_SYSTEM_UI = (
    "Segoe UI"
    if _OS == "Windows"
    else ("Helvetica Neue" if _OS == "Darwin" else "Noto Sans")
)
_SYSTEM_MONO = (
    "Consolas"
    if _OS == "Windows"
    else ("Menlo" if _OS == "Darwin" else "DejaVu Sans Mono")
)
FONT_UI = "Inter"
FONT_MONO = "JetBrains Mono"
R_L, R_S = 16, 8
_fonts_loaded: list[str] | None = None


def load_fonts() -> list[str]:
    """Register the fonts shipped in assets/fonts; needs a QApplication.

    Returns the family names. Runs once: later calls return the same list.
    Without the files the system fonts named above are used.
    """
    global _fonts_loaded
    if _fonts_loaded is None:
        families: set[str] = set()
        for path in sorted((PATHS.resource_root / "assets" / "fonts").glob("*.ttf")):
            number = QFontDatabase.addApplicationFont(str(path))
            if number < 0:
                logging.getLogger(__name__).warning("Font not loaded: %s", path.name)
                continue
            families.update(QFontDatabase.applicationFontFamilies(number))
        _fonts_loaded = sorted(families)
    return _fonts_loaded


class TypeScale:
    """Pixel sizes of the Graphite look (design/graphite/tokens.json, ``type``).

    Everything is set in Inter except ``CONSOLE``, which is for the console,
    the terminal and code.
    """

    # Instrument
    WORDMARK = 44  # the name under the sphere
    FIGURE = 21  # the value in a gauge
    HEADER_NAME = 15
    STATE = 14  # the state chip
    CLOCK = 13
    TAB = 12
    PANEL_TITLE = 12
    DATA = 11  # under a gauge, axes, header and footer
    CONSOLE = 13
    # Reading
    DISPLAY = 28  # onboarding titles, the mark of an empty state
    METRIC = 22  # a large figure outside a gauge
    TITLE = 20  # an empty state or a dialog
    ANSWER = 15  # the conversation, both sides
    BODY = 14
    SECTION = 13  # a card or a settings section
    SECONDARY = 12  # descriptions, detail rows, button labels
    CAPTION = 11  # badges
    MICRO = 10  # dense metadata; the smallest text there is


class Tracking:
    """Space between letters in pixels, where the look asks for it."""

    WORDMARK = 13.0
    STATE = 0.3
    TAB = 0.2
    PANEL_TITLE = 0.2


class Weights:
    """Named QFont weights so call sites read as design intent."""

    REGULAR = QFont.Weight.Normal
    MEDIUM = QFont.Weight.Medium  # clock, tabs, panel titles
    DEMIBOLD = QFont.Weight.DemiBold
    BOLD = QFont.Weight.Bold


def ui_font(
    pixel_size: int = TypeScale.BODY,
    weight=QFont.Weight.Normal,
    tracking: float = 0.0,
) -> QFont:
    font = QFont(FONT_UI)
    font.setFamilies(["Inter", "Geist", _SYSTEM_UI])
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    if tracking:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, tracking)
    return font


def figure_font(pixel_size: int, weight=QFont.Weight.Normal) -> QFont:
    """The same font with figures of equal width, so a reading does not jump."""
    font = ui_font(pixel_size, weight)
    if hasattr(font, "setFeature"):  # Qt 6.7
        font.setFeature(QFont.Tag.fromString("tnum"), 1)
    return font


def mono_font(pixel_size: int = TypeScale.BODY, weight=QFont.Weight.Normal) -> QFont:
    font = QFont(FONT_MONO)
    font.setFamilies(["JetBrains Mono", "Cascadia Code", "Cascadia Mono", _SYSTEM_MONO])
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    return font
