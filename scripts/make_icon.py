"""Draws this app's icon with Pillow (dev-only: pip install pillow). Run: python scripts/make_icon.py"""
import math  # noqa: F401
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
S = 1024


def base(top, bottom):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / (S - 1)
        gd.line([(0, y), (S, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)) + (255,))
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([52, 66, S - 36, S - 26], radius=210, fill=(0, 0, 0, 120))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(20)))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([44, 44, S - 44, S - 44], radius=210, fill=255)
    img.paste(grad, (0, 0), mask)
    return img


def save(img, svg, pkg):
    a = ROOT / "assets"
    a.mkdir(exist_ok=True)
    img.save(a / "icon-1024.png")
    img.resize((512, 512), Image.LANCZOS).save(a / "icon.png")
    img.save(a / "icon.icns")
    img.save(a / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    (a / "icon.svg").write_text(svg)
    static = ROOT / pkg / "static" / "assets"
    static.mkdir(parents=True, exist_ok=True)
    shutil.copy(a / "icon.png", static / "icon.png")

img = base((32, 58, 110), (16, 28, 61))
d = ImageDraw.Draw(img)
# two stacked document pages
for dx, col in ((-70, (180, 198, 228, 255)), (40, (255, 255, 255, 255))):
    x0, y0 = 300 + dx, 210 + (40 if dx > 0 else 0)
    d.rounded_rectangle([x0, y0, x0 + 400, y0 + 520], radius=36, fill=col)
    for i in range(7):
        y = y0 + 80 + i * 58
        w = 300 if i % 3 else 220
        d.rounded_rectangle([x0 + 50, y, x0 + 50 + w, y + 20], radius=10, fill=(150, 165, 195, 255))
# one highlighted changed clause line
d.rounded_rectangle([390, 492, 690, 528], radius=14, fill=(240, 72, 72, 255))
# drift arrow
d.line([(300, 820), (720, 820)], fill=(255, 196, 61, 255), width=46)
d.polygon([(720, 760), (820, 820), (720, 880)], fill=(255, 196, 61, 255))
# magnifier
d.ellipse([600, 560, 860, 820], outline=(255, 196, 61, 255), width=40)
d.line([(830, 790), (910, 870)], fill=(255, 196, 61, 255), width=52)
svg = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1024 1024'><defs><linearGradient id='g' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#203a6e'/><stop offset='1' stop-color='#101c3d'/></linearGradient></defs>
<rect x='44' y='44' width='936' height='936' rx='210' fill='url(#g)'/><rect x='230' y='210' width='400' height='520' rx='36' fill='#b4c6e4'/><rect x='340' y='250' width='400' height='520' rx='36' fill='#fff'/>
<rect x='390' y='492' width='300' height='36' rx='14' fill='#f04848'/><circle cx='730' cy='690' r='110' fill='none' stroke='#ffc43d' stroke-width='40'/><line x1='830' y1='790' x2='910' y2='870' stroke='#ffc43d' stroke-width='52' stroke-linecap='round'/>
<line x1='300' y1='820' x2='720' y2='820' stroke='#ffc43d' stroke-width='46'/><polygon points='720,760 820,820 720,880' fill='#ffc43d'/></svg>"""

save(img, svg, "clausedriftwatch")
print("icons written to", ROOT / "assets")
