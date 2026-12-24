"""Draws all_speakers/icon.ico: one sound reaching two speakers. Run with: py assets/make_icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024
image = Image.new("RGBA", (S, S), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((32, 32, S - 32, S - 32), 220, fill="#12645a")
for left, top in ((176, 304), (548, 208)):
    bottom = 816
    draw.rounded_rectangle((left, top, left + 300, bottom), 56, fill="#f4f1e8")
    centre = left + 150
    for y, radius in ((bottom - 170, 104), (top + 100, 46)):
        draw.ellipse((centre - radius, y - radius, centre + radius, y + radius), fill="#12645a")
    draw.ellipse((centre - 38, bottom - 208, centre + 38, bottom - 132), fill="#f2a541")
image = image.resize((256, 256), Image.LANCZOS)
image.save(Path(__file__).parents[1] / "all_speakers" / "icon.ico",
           sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
image.save(Path(__file__).parent / "icon.png")
