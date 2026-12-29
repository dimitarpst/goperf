"""Builds the goperf logo from GoTypeface-Heavy.ttf, the typeface all the go apps share.

Family rule: keep the letters as they are and replace the "o" with a disc whose cut-out says
what the app does. For goperf that is a gauge.

Writes, next to this file:
  goperf_logo.svg       the name, lime "go" and off-white "perf", for dark backgrounds
  goperf_logo_sm.svg    the "go" mark on a transparent square
  goperf_icon.svg       the "go" mark on a lime tile, for any background

Run:  pip install fonttools && python branding/make-logo.py
"""

import math
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
LIME, INK, OFFWHITE = "#C6EA4A", "#1A1D10", "#F4F6EC"

font = TTFont(HERE / "GoTypeface-Heavy.ttf")
cmap = font.getBestCmap()
glyphs = font.getGlyphSet()

# Font units, y up: letters reach 702 above the baseline and "g" goes 231 below it.
TOP, BOTTOM = 702, -231
HEIGHT = TOP - BOTTOM
# The font's own "o" is a disc of radius 276 around (288, 270).
O_X, O_Y, O_R = 288, 270, 276


def width(ch):
    return glyphs[cmap[ord(ch)]].width


def letter(ch, dx):
    pen = SVGPathPen(glyphs)
    glyphs[cmap[ord(ch)]].draw(TransformPen(pen, (1, 0, 0, -1, dx, TOP)))
    return pen.getCommands()


def point(cx, cy, r, degrees):
    a = math.radians(degrees)
    return f"{cx + r * math.cos(a):.1f} {cy + r * math.sin(a):.1f}"


def gauge_o(dx):
    """The disc with a gauge cut out: an open ring and a needle near the top end."""
    cx, cy = O_X + dx, TOP - O_Y
    disc = f"M{cx - O_R} {cy}A{O_R} {O_R} 0 1 0 {cx + O_R} {cy}A{O_R} {O_R} 0 1 0 {cx - O_R} {cy}Z"

    gy, outer, inner, start, end = cy + 26, 196, 138, 155, 385
    cap = (outer - inner) / 2
    ring = (
        f"M{point(cx, gy, outer, start)}A{outer} {outer} 0 1 1 {point(cx, gy, outer, end)}"
        f"A{cap} {cap} 0 0 1 {point(cx, gy, inner, end)}"
        f"A{inner} {inner} 0 1 0 {point(cx, gy, inner, start)}"
        f"A{cap} {cap} 0 0 1 {point(cx, gy, outer, start)}Z"
    )

    angle, length, half = -48, 74, 29
    x, y = cx + length * math.cos(math.radians(angle)), gy + length * math.sin(math.radians(angle))
    needle = (
        f"M{point(cx, gy, half, angle + 90)}A{half} {half} 0 0 1 {point(cx, gy, half, angle - 90)}"
        f"L{point(x, y, half, angle - 90)}A{half} {half} 0 0 1 {point(x, y, half, angle + 90)}Z"
    )
    return disc + ring + needle


def save(name, body, w, h):
    (HERE / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">\n'
        f"  <!-- Made by branding/make-logo.py. -->\n{body}</svg>\n",
        encoding="utf-8",
        newline="\n",
    )


def path(d, fill, extra=""):
    return f'  <path fill="{fill}" fill-rule="evenodd"{extra} d="{d}"/>\n'


go = letter("g", 0) + gauge_o(width("g"))
x, perf = width("g") + width("o"), ""
for ch in "perf":
    perf += letter(ch, x)
    x += width(ch)
save("goperf_logo.svg", path(go, LIME) + path(perf, OFFWHITE), x, HEIGHT)


def mark(size, mark_width, fill):
    """The "go" pair, centred in a square."""
    left, right, top = 12, width("g") + O_X + O_R, TOP - 546
    s = mark_width / (right - left)
    tx, ty = (size - (right + left) * s) / 2, (size - (HEIGHT + top) * s) / 2
    return path(go, fill, f' transform="translate({tx:.2f} {ty:.2f}) scale({s:.5f})"')


tile = f'  <rect width="800" height="800" rx="176" fill="{LIME}"/>\n'
save("goperf_logo_sm.svg", mark(800, 730, LIME), 800, 800)
save("goperf_icon.svg", tile + mark(800, 576, INK), 800, 800)
