"""Every window on one sheet, to judge the look with the eyes.

    cd desktop
    WINDOW_PICTURES=/tmp/look cargo test --locked -p jarvis-desktop \\
        pictures_of_every_window -- --ignored
    cd ..
    QT_QPA_PLATFORM=offscreen python design/look_boards.py /tmp/look
    python design/look_sheet.py /tmp/look docs/plans/run/pictures/look-sheet.jpg

With `--before folder` it makes the picture of what changed instead: the same
windows from pictures that were made of an older version, beside the new ones.
All facts in the pictures are made up.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
LOOKS = {"dark": "Dark", "light": "Light", "low": "Low-resource"}
LANGUAGES = ("en", "ru", "uz")
PAPER, INK, SOFT = "#8b8d90", "#ffffff", "#e8e9ea"
WIDE = 340  # of one picture on the sheet
PARTS = {  # the beginning of the names of the pictures: the heading
    "line more answer problem version ball question": "The drop: line, answer, question",
    "card": "Cards beside the drop",
    "copied text list panel lesson": "Texts, lists, panels, lessons",
    "board": "Boards of daily use",
    "settings": "Settings",
    "setup": "First setup",
    "tour": "Tour",
}
CHANGES = (  # picture, look and language, what is better now
    ("ball card plan", "dark-en", "A card beside the folded ball: it was 150 wide and cut its buttons. Now full width."),
    ("question delete", "light-en", "A question that cannot be undone: the red button was hard to read (2.9 : 1). Now 4.5 : 1 or more."),
    ("card plan", "dark-en", "Cards: the same spaces and corners everywhere, the main button first."),
    ("panel weather", "dark-ru", "Weather panel: long words were shortened with dots. Now they go on in a second line."),
    ("list items", "light-uz", "Lists: long lines in Uzbek were cut. Now they are whole."),
    ("settings plugins", "light-en", "Plugins: the letters in the small squares were too pale."),
    ("board disk", "dark-en", "Disk map: letters of 7 to 10 points are now 12 or more; plain colours, no frames."),
    ("board battery", "dark-ru", "Battery: the words ran over the edge of their boxes; no glow; now in three languages."),
    ("board system", "light-ru", "Computer: two numbers ran into each other; no ticks and glow; now in three languages."),
    ("board weather", "light-uz", "Weather: no capitals, no seconds that jump; now in three languages."),
)


def _font(size: int, bold: bool = False):
    name = "Inter-SemiBold.ttf" if bold else "Inter-Regular.ttf"
    found = next((ROOT / "assets").rglob(name), None)
    return ImageFont.truetype(str(found), size) if found else ImageFont.load_default(size)


def _small(path: Path, wide: int, sharp: float = 1.0) -> Image.Image:
    """Never larger than on the screen, where it has half the points."""
    picture = Image.open(path).convert("RGB")
    own = picture.width if path.stem.startswith("board") else picture.width / 2
    width = round(min(wide, own * sharp))
    return picture.resize(
        (width, round(picture.height * width / picture.width)), Image.Resampling.LANCZOS
    )


def sheet(folder: Path) -> Image.Image:
    names = sorted(one.stem for one in (folder / "dark-en").glob("*.png"))
    ways = [(look, language) for look in LOOKS for language in LANGUAGES]
    rows: list = []
    for starts, heading in PARTS.items():
        order = starts.split()
        mine = [one for one in names if one.split()[0] in order]
        mine.sort(key=lambda one: (order.index(one.split()[0]), one))
        rows.append(heading)
        for name in mine:
            rows.append(
                (name, [_small(folder / f"{a}-{b}" / f"{name}.png", WIDE) for a, b in ways])
            )
    gap, first = 14, 150
    high = first + sum(
        70 if isinstance(row, str) else max(one.height for one in row[1]) + gap + 26
        for row in rows
    )
    result = Image.new("RGB", (gap + len(ways) * (WIDE + gap), high), PAPER)
    draw = ImageDraw.Draw(result)
    draw.text((gap, 18), "JARVIS: every window in one look", INK, _font(40, True))
    for i, (look, language) in enumerate(ways):
        x = gap + i * (WIDE + gap)
        draw.text((x, 96), f"{LOOKS[look]}, {language}", INK, _font(26, True))
    y = first
    for row in rows:
        if isinstance(row, str):
            draw.text((gap, y + 22), row, INK, _font(30, True))
            y += 70
            continue
        name, pictures = row
        draw.text((gap, y), name, SOFT, _font(17))
        for i, picture in enumerate(pictures):
            result.paste(picture, (gap + i * (WIDE + gap), y + 26))
        y += max(one.height for one in pictures) + gap + 26
    return result


def changes(before: Path, after: Path) -> Image.Image:
    wide, gap = 700, 24
    rows = [
        (text, *(_small(one / way / f"{name}.png", wide, 1.4) for one in (before, after)))
        for name, way, text in CHANGES
    ]
    high = 130 + sum(max(a.height, b.height) + 80 for _, a, b in rows)
    result = Image.new("RGB", (gap * 3 + wide * 2, high), PAPER)
    draw = ImageDraw.Draw(result)
    draw.text((gap, 18), "What changed", INK, _font(40, True))
    draw.text((gap, 80), "Before", INK, _font(26, True))
    draw.text((gap * 2 + wide, 80), "Now", INK, _font(26, True))
    y = 130
    for text, old, new in rows:
        draw.text((gap, y), text, INK, _font(21))
        result.paste(old, (gap, y + 36))
        result.paste(new, (gap * 2 + wide, y + 36))
        y += max(old.height, new.height) + 80
    return result


if __name__ == "__main__":
    asked = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    asked.add_argument("folder", type=Path)
    asked.add_argument("result", type=Path)
    asked.add_argument("--before", type=Path)
    told = asked.parse_args()
    made = changes(told.before, told.folder) if told.before else sheet(told.folder)
    made.save(told.result, quality=80, optimize=True)
    print(told.result, made.size, told.result.stat().st_size // 1024, "KB")
