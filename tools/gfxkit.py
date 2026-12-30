"""Drawing helpers for the graphics-text generators (tools/gfx_*.py). Pictures are RGBA arrays wrapped in PIL images.

    picture = open_art("tex6100")                    # the original texture
    clear(picture, (0, 120, 140, 140))               # make a rect see-through (labels without a background)
    erase(picture, (30, 4, 88, 18))                  # inpaint the lettering of a rect from the art around it
    text(picture, "Skip", (30, 4, 88, 18), fill=(255, 255, 255), edge=(40, 0, 0), size=14)
    text(picture, "New Game", (0, 0, 96, 80), font=BRUSH, size=26, fill=.., edge=.., edge_width=2, glow=(255, 200, 0))
    save(picture, "menu", "tex6100")                 # gfx/out/menu/tex6100.png
"""
import functools
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.path.append(str(Path(__file__).resolve().parent))
import gfx  # noqa: E402

ROOT = gfx.ROOT
SERIF, BRUSH = "OldStandard-Bold.ttf", "CaveatBrush.ttf"
SCALE = 4  # letters are drawn this much larger and reduced, for even strokes


def open_art(name):
    return gfx.decode(gfx.original(name))


def save(picture, group, name):
    out = gfx.ART / group
    out.mkdir(parents=True, exist_ok=True)
    picture.save(out / f"{name}.png")


def clear(picture, rect):
    x0, y0, x1, y1 = rect
    picture.paste(Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0)), (x0, y0))


def ground_ink(rgb, tolerance=90):
    """The pixels far from a rect's commonest colour."""
    colours, counts = np.unique(rgb.reshape(-1, 3), axis=0, return_counts=True)
    return np.abs(rgb.astype(int) - colours[counts.argmax()].astype(int)).sum(2) > tolerance


def erase(picture, rect, mask=None, grow=1, radius=3):
    """Inpaint the lettering inside rect (x0, y0, x1, y1); alpha stays. mask: a function of the rect's RGB int array
    giving the lettering as booleans (default: the pixels far from the rect's commonest colour)."""
    x0, y0, x1, y1 = rect
    a = np.array(picture)
    part = a[y0:y1, x0:x1, :3]
    ink = (mask or ground_ink)(part.astype(int) if mask else part)
    ink = cv2.dilate(ink.astype(np.uint8), np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
    full = np.zeros(a.shape[:2], np.uint8)
    full[y0:y1, x0:x1] = ink
    filled = cv2.inpaint(a[..., :3].copy(), full, radius, cv2.INPAINT_TELEA)
    a[full > 0, :3] = filled[full > 0]
    picture.paste(Image.fromarray(a))


@functools.cache
def face(font, size):
    return ImageFont.truetype(str(ROOT / "fonts" / font), size * SCALE)


def cap_height(font, size):
    return -face(font, size).getbbox("H", anchor="ls")[1] / SCALE


def width(string, font=SERIF, size=20, track=0):
    """Pixels one line takes, without its edge."""
    left, _, right, _ = face(font, size).getbbox(string, anchor="ls")
    return (right - left) / SCALE + track * (len(string) - 1)


def largest(string, room, sizes, font=SERIF, track=0):
    """The first of sizes (large to small) at which every line of string fits in room pixels; None if none does."""
    return next((s for s in sizes if all(width(t, font, s, track) <= room for t in string.split("\n"))), None)


def mask_of(string, canvas, box, font=SERIF, size=20, align="center", leading=None, squeeze=1.0, track=0, valign="center"):
    """L mask of the size canvas with string (lines split at \\n) set inside box, centred on its capitals."""
    x0, y0, x1, y1 = box
    lines = string.split("\n")
    cap = cap_height(font, size)
    leading = leading or round(size * 1.15)
    tall = cap + leading * (len(lines) - 1)
    y = {"center": y0 + (y1 - y0 - tall) / 2, "top": y0, "bottom": y1 - tall}[valign] + cap
    whole = Image.new("L", canvas, 0)
    for line in lines:
        wide = width(line, font, size, track)
        room = x1 - x0
        fit = min(1.0, room / wide) if wide else 1.0
        if fit < squeeze:
            raise ValueError(f"{line!r} is {wide:.0f} px wide at size {size}, the box {room}")
        big = Image.new("L", (int(wide * SCALE) + 8, int(size * SCALE * 2)), 0)
        draw, pen = ImageDraw.Draw(big), 4 - face(font, size).getbbox(line, anchor="ls")[0]
        base = int(size * SCALE * 1.3)
        if track:
            for char in line:
                draw.text((pen, base), char, 255, face(font, size), "ls")
                pen += face(font, size).getlength(char) + track * SCALE
        else:
            draw.text((pen, base), line, 255, face(font, size), "ls")
        small = big.resize((max(1, round(big.width * fit / SCALE)), round(big.height / SCALE)), Image.LANCZOS)
        shown = wide * fit
        x = {"left": x0, "center": x0 + (room - shown) / 2, "right": x1 - shown}[align] - 1
        layer = Image.new("L", canvas, 0)
        layer.paste(small, (round(x), round(y - base / SCALE)))
        whole = ImageChops.lighter(whole, layer)
        y += leading
    return whole


def grown(mask, pixels):
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pixels + 1, 2 * pixels + 1))
    return Image.fromarray(cv2.dilate(np.array(mask), kernel))


def blend(picture, colour, mask):
    """Ink over the picture. Where it was see-through the ink brings its own alpha."""
    over = Image.new("RGBA", picture.size, (*colour[:3], 0))
    over.putalpha(mask)
    picture.alpha_composite(over)


def text(picture, string, box, fill, edge=None, edge_width=1, font=SERIF, size=20, align="center", leading=None,
         squeeze=1.0, track=0, valign="center", glow=None, glow_width=3, shadow=None):
    """Draw string. edge: outline colour. glow: colour of a soft halo. shadow: (colour, dx, dy). squeeze: how far a line
    that is too wide may be condensed (0.85), 1 raises instead. Returns the letters' mask."""
    mask = mask_of(string, picture.size, box, font, size, align, leading, squeeze, track, valign)
    body = grown(mask, edge_width) if edge is not None else mask
    if glow is not None:
        halo = grown(body, glow_width).filter(ImageFilter.GaussianBlur(glow_width / 1.5))
        blend(picture, glow, halo)
    if shadow is not None:
        colour, dx, dy = shadow
        blend(picture, colour, ImageChops.offset(body, dx, dy).filter(ImageFilter.GaussianBlur(0.8)))
    if edge is not None:
        blend(picture, edge, body)
    blend(picture, fill, mask)
    return mask
