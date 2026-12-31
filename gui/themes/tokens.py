"""Colour, space and motion of the Graphite look (design/graphite/tokens.json).

Dark and Light choose the whole palette. A custom accent changes the ice
(``PRI`` and the tokens made from it) and nothing else: surfaces, words and the
colours of the states stay as they are.

A live theme switch replaces colour values in finished stylesheets, so no two
tokens may have the same value; ``_distinct`` sees to that.
"""

from __future__ import annotations

import colorsys

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor


class C:
    """The colours in use now, as hex values; filled by ``_apply_palette``.

    Coloured words use the ``_TEXT`` tokens. The plain colours are for marks,
    lines and fills.
    """

    # Ground and surfaces
    BG: str
    GRID: str  # lines on the ground
    DARK: str  # footer, command palette
    PANEL: str
    PANEL_HI: str  # upper end of a panel
    PANEL2: str  # inside a panel: fields, lists, resting buttons
    PANEL3: str  # raised inside a panel: the selected tab, toasts
    BAR_BG: str  # ground of thin meters
    TRACK: str  # unfilled part of a gauge
    # Outlines, from resting to hovered
    BORDER: str
    BORDER_A: str
    BORDER_B: str
    BORDER_H: str
    EDGE: str  # line of light on the top edge of a panel
    # Ice: structure and data. The accent changes these.
    PRI: str
    PRI_DIM: str
    PRI_GHO: str
    ACCENT_TEXT: str
    FOCUS: str
    ON_PRI: str  # words on primary_fill()
    ACCENT: str  # the accent as chosen
    # Gold: JARVIS is live
    WARM: str
    WARM_DIM: str
    WARM_GHO: str
    WARM_TEXT: str
    AMBER: str
    WIRE: str  # wires of the sphere
    # Words
    TEXT: str
    TEXT_MED: str
    TEXT_DIM: str
    WHITE: str  # strongest ink; near-black in light
    # States
    GREEN: str
    GREEN_D: str
    GREEN_GHO: str
    GREEN_TEXT: str
    ACC: str  # attention
    ACC_TEXT: str
    ACC2: str  # warning
    ACC2_TEXT: str
    RED: str
    RED_TEXT: str
    MUTED_C: str
    MUTED_C_TEXT: str
    ON_STATUS: str  # words on RED and GREEN_D
    # Other names
    SUCCESS: str
    WARNING: str
    DANGER: str
    INFO: str


class Space:
    XS = 4
    SM = 8
    MD = 12
    LG = 16
    XL = 24
    XXL = 32


class Radius:
    SM = 6
    FIELD = 8  # fields, compact buttons, icon buttons, the selected tab
    MD = 10
    LG = 14
    XL = 18
    PILL = 999


class Motion:
    INSTANT = 0
    FAST = 120
    BASE = 180
    SLOW = 260
    OUT_CUBIC = "OutCubic"
    OUT_QUART = "OutQuart"
    IN_OUT_CUBIC = "InOutCubic"


class Focus:
    RING_ALPHA = 170
    RING_WIDTH = 2
    HOVER_ALPHA = 26
    PRESSED_ALPHA = 51
    SELECTED_ALPHA = 64


DEFAULT_UI_COLOR = "#8ccbdb"  # ice; the light theme has its own, darker one
_THEME_SETTINGS = QSettings("JARVIS", "JARVIS")
THEME_MODE = str(_THEME_SETTINGS.value("appearance/theme", "dark") or "dark").lower()
if THEME_MODE not in {"dark", "light"}:
    THEME_MODE = "dark"

_DARK = {
    "BG": "#0d1115",
    "GRID": "#1c242a",
    "DARK": "#12171c",
    "PANEL": "#1c2329",
    "PANEL_HI": "#26303a",
    "PANEL2": "#242d35",
    "PANEL3": "#38434c",
    "BAR_BG": "#171d22",
    "TRACK": "#3f4a53",
    "BORDER": "#343c44",
    "BORDER_A": "#3e4750",
    "BORDER_B": "#515c66",
    "BORDER_H": "#74828e",
    "EDGE": "#a3adba",
    "PRI": "#8ccbdb",
    "PRI_DIM": "#5f8496",
    "PRI_GHO": "#293945",
    "WARM": "#ecc686",
    "WARM_DIM": "#8f7f5b",
    "WARM_GHO": "#38352c",
    "WIRE": "#cfe8f1",
    "TEXT": "#eef2f5",
    "TEXT_MED": "#bdc5cc",
    "TEXT_DIM": "#a6b0b9",
    "WHITE": "#ffffff",
    "GREEN": "#5bd6b0",
    "GREEN_D": "#36a883",
    "GREEN_GHO": "#1e3833",
    "ACC2": "#e9d65f",
    "ACC": "#f39a63",
    "RED": "#f7808a",
    "MUTED_C": "#f590a8",
    "AMBER": "#d3ad74",
    "ACCENT_TEXT": "#8ccbdb",
    "WARM_TEXT": "#f3dca8",
    "FOCUS": "#8ccbdb",
    "ON_PRI": "#12171c",
    "ON_STATUS": "#12171c",
    "GREEN_TEXT": "#8fe3c8",
    "ACC2_TEXT": "#e9d65f",
    "ACC_TEXT": "#f39a63",
    "RED_TEXT": "#fa949c",  # the design's #f7808a has only 4.05:1 on PANEL3
    "MUTED_C_TEXT": "#f590a8",
}
_LIGHT = {
    "BG": "#e9edf0",
    "GRID": "#dbe1e6",
    "DARK": "#f3f6f8",
    "PANEL": "#fdfefe",
    "PANEL_HI": "#f6f8fa",
    "PANEL2": "#eff3f5",
    "PANEL3": "#d9e0e6",
    "BAR_BG": "#e4e9ed",
    "TRACK": "#cfd7de",
    "BORDER": "#d4dbe1",
    "BORDER_A": "#c4cdd5",
    "BORDER_B": "#a9b5bf",
    "BORDER_H": "#8996a2",
    "EDGE": "#ffffff",
    "PRI": "#3491aa",
    "PRI_DIM": "#256f85",
    "PRI_GHO": "#dceef4",
    "WARM": "#c08a2e",
    "WARM_DIM": "#dcbd80",
    "WARM_GHO": "#faefd8",
    "WIRE": "#3f7588",
    "TEXT": "#1b232a",
    "TEXT_MED": "#46515b",
    "TEXT_DIM": "#55616c",
    "WHITE": "#0c1217",
    "GREEN": "#23a47d",
    "GREEN_D": "#4cc49e",
    "GREEN_GHO": "#dbf2ea",
    "ACC2": "#d1b400",
    "ACC": "#dd6f2b",
    "RED": "#e0465c",
    "MUTED_C": "#d9507a",
    "AMBER": "#b98b45",
    "ACCENT_TEXT": "#1c6175",
    "WARM_TEXT": "#7d5414",
    "FOCUS": "#256f86",
    "ON_PRI": "#ffffff",
    "ON_STATUS": "#0c1217",
    "GREEN_TEXT": "#0d6a4e",
    "ACC2_TEXT": "#6d5c00",
    "ACC_TEXT": "#9c4310",
    "RED_TEXT": "#b3263a",
    "MUTED_C_TEXT": "#ab2850",
}
_ACTIVE_ACCENT = DEFAULT_UI_COLOR


def _valid_hex(value: str) -> bool:
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        return False
    try:
        int(value[1:], 16)
        return True
    except ValueError:
        return False


def _channels(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def contrast(first: str, second: str) -> float:
    """Contrast of two hex colours as WCAG defines it, from 1 to 21."""

    def light(value: str) -> float:
        parts = [part / 255 for part in _channels(value)]
        red, green, blue = (
            part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
            for part in parts
        )
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    low, high = sorted((light(first), light(second)))
    return (high + 0.05) / (low + 0.05)


def _readable(colour: str, grounds: tuple[str, ...], ratio: float) -> str:
    """The colour, moved towards white or black until it can be read."""
    goal = "#ffffff" if THEME_MODE == "dark" else "#000000"
    for step in range(51):
        moved = mix(colour, goal, step / 50)
        if min(contrast(moved, ground) for ground in grounds) >= ratio:
            return moved
    return goal


def _accent_palette(accent: str, base: dict[str, str]) -> dict[str, str]:
    """What a custom accent changes. The shares are those of the default ice."""
    dark = THEME_MODE == "dark"
    hue, saturation, value = colorsys.rgb_to_hsv(
        *(part / 255 for part in _channels(accent))
    )
    dim = "#{:02x}{:02x}{:02x}".format(
        *(
            round(part * 255)
            for part in colorsys.hsv_to_rgb(
                hue, saturation, value * (0.68 if dark else 0.78)
            )
        )
    )
    ghost = mix(base["PANEL"], accent, 0.14)
    grounds = (base["PANEL3"], ghost)
    fill = accent if dark else dim
    inks = ("#12171c", "#ffffff") if dark else ("#ffffff", "#12171c")
    return {
        "PRI": accent,
        "PRI_DIM": dim,
        "PRI_GHO": ghost,
        "ACCENT_TEXT": _readable(accent, grounds, 4.5),
        "FOCUS": _readable(accent, grounds, 3.0),
        # Black or white always reaches 4.5:1; the inks of the look go first.
        "ON_PRI": next(
            (ink for ink in inks if contrast(ink, fill) >= 4.5), "#000000"
        ),
    }


def _distinct(palette: dict[str, str]) -> dict[str, str]:
    """Give every token a value of its own, a step of blue apart if need be.

    ``PRI`` keeps its value, so the accent is exactly the chosen colour.
    """
    used: set[str] = set()
    result = dict(palette)
    for key in sorted(palette, key=lambda name: name != "PRI"):
        value = palette[key].lower()
        red, green, blue = _channels(value)
        step = -1 if blue > 127 else 1
        while value in used:
            blue += step
            value = f"#{red:02x}{green:02x}{blue:02x}"
        used.add(value)
        result[key] = value
    return result


def _apply_palette() -> None:
    palette = dict(_DARK if THEME_MODE == "dark" else _LIGHT)
    if _ACTIVE_ACCENT != DEFAULT_UI_COLOR:
        palette.update(_accent_palette(_ACTIVE_ACCENT, palette))
    for key, value in _distinct(palette).items():
        setattr(C, key, value)
    C.ACCENT = _ACTIVE_ACCENT
    C.SUCCESS = C.GREEN
    C.WARNING = C.ACC2
    C.DANGER = C.RED
    C.INFO = C.PRI


def primary_fill() -> str:
    """Fill of the one accent button and of selected text, under ``ON_PRI``."""
    return C.PRI if THEME_MODE == "dark" else C.PRI_DIM


def apply_ui_accent(accent_hex: str) -> bool:
    """Apply an accent without changing Dark or Light."""
    global _ACTIVE_ACCENT
    selected = (accent_hex or "").strip().lower()
    if not _valid_hex(selected):
        return False
    if selected == "#f2f2f2":
        # Written as the default by an earlier version, never chosen.
        selected = DEFAULT_UI_COLOR
    _ACTIVE_ACCENT = selected
    _apply_palette()
    return True


def apply_ui_theme(mode: str) -> bool:
    """Switch between Dark and Light and keep the accent."""
    global THEME_MODE
    selected = str(mode or "").strip().lower()
    if selected in {"black", "dark"}:
        selected = "dark"
    elif selected in {"white", "light"}:
        selected = "light"
    else:
        return False
    THEME_MODE = selected
    _THEME_SETTINGS.setValue("appearance/theme", selected)
    _THEME_SETTINGS.sync()
    _apply_palette()
    return True


def current_theme_mode() -> str:
    """Return the currently active appearance mode."""
    return THEME_MODE


def current_palette() -> dict[str, str]:
    """Every token with its present value, for the live stylesheet switch."""
    return {key: getattr(C, key) for key in _DARK}


def rgba(hex_color: str, alpha: int) -> str:
    color = QColor(hex_color)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha})"


def mix(base: str, overlay: str, ratio: float = 0.5) -> str:
    b, o = QColor(base), QColor(overlay)
    r = max(0.0, min(1.0, ratio))
    return "#{:02x}{:02x}{:02x}".format(
        round(b.red() + (o.red() - b.red()) * r),
        round(b.green() + (o.green() - b.green()) * r),
        round(b.blue() + (o.blue() - b.blue()) * r),
    )


def qcol(hex_color: str, alpha: int = 255) -> QColor:
    color = QColor(hex_color)
    color.setAlpha(alpha)
    return color


_apply_palette()
