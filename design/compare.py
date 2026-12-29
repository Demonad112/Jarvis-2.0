"""One picture with the current look and every variant below it.

    .venv\\Scripts\\python.exe design\\compare.py            # dark
    .venv\\Scripts\\python.exe design\\compare.py -light     # the *-light.png sheets
    .venv\\Scripts\\python.exe design\\compare.py stark      # the Iron Man looks
Run preview_look.py for each look first.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent / "out"
LOOKS = (
    ("current", "Current"),
    ("refined", "A  Refined"),
    ("glass", "B  Glass"),
    ("minimal", "C  Minimal"),
    ("telegraph", "D  Telegraph"),
)
STARK = (
    ("current", "Current"),
    ("stark_mind", "1  Mind"),
    ("stark_reactor", "2  Reactor"),
    ("stark_visor", "3  Visor"),
    ("stark_hologram", "4  Hologram"),
    ("stark_face", "5  Face"),
)
HEAD, HUD, STRIP = 54, 440, 90

tail = "-light" if "-light" in sys.argv else ""
stark = "stark" in sys.argv
LOOKS = STARK if stark else LOOKS
paper, ink = ("#dcdcdc", "#111111") if tail == "-light" else ("#2a2a2a", "#ffffff")
font = ImageFont.truetype("segoeuib.ttf", 28)
step = HEAD + HUD + STRIP + 14
sheet = Image.new("RGB", (1760, step * len(LOOKS)), paper)
draw = ImageDraw.Draw(sheet)
for row, (name, title) in enumerate(LOOKS):
    picture = Image.open(OUT / f"{name}{tail}.png").convert("RGB")
    draw.text((14, row * step + 8), title, font=font, fill=ink)
    sheet.paste(picture.crop((0, 0, 1760, HUD + STRIP)), (0, row * step + HEAD))
target = OUT / f"compare{'-stark' if stark else ''}{tail}.png"
sheet.save(target)
print(target)
