"""Draw the menu textures (title menu, system sheet, menu backgrounds, audio drama titles and player) into
gfx/out/menu/. On sys1, the sheet of the running game, only the round stamp is Japanese.

    python -X utf8 tools/gfx_menu.py [NAME ..]

Backgrounds: only the lettering and its dark rim are inpainted, with grain put back; Latin already there ("Option
SetUp", "Key Config SetUp", BGM, SE) stays. Wording follows the DS patch where it has the same picture."""
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

import gfxkit as kit

GROUP = "menu"
WHITE, BLACK = (255, 255, 255), (0, 0, 0)

# --- title menu (bg5569): ten cells of 96 x 80 in two columns, grey (plain) and orange with blood (highlighted)
TITLE = ["New\nGame", "Continue", "Game\nSharing", "Extras", "Options", "Prologue", "Scenario\nSelect",
         "Trial\nVersion", "Special\nTrailer", "Audio\nDrama"]
TITLE_SIZE, LEADING = 29, 29
GREY, ORANGE, CREAM, BLOOD = (142, 142, 142), (228, 104, 36), (242, 234, 222), (127, 0, 1)

# --- system sheet (sys2): the orange headings, the chip, the three data bars
HEADINGS = [("New Game", (1, 1, 85, 24)), ("Continue", (88, 1, 172, 24)), ("Game Sharing", (0, 25, 178, 48)),
            ("Options", (64, 93, 202, 117))]
BARS = [("Load Play Data", 121), ("Save Play Data", 145), ("Save System Data", 169)]
CHIP = "Answer"

# --- the running game's sheet (sys1): the seal, 済 in the original
STAMP, SEAL, SEAL_DARK = (0, 160, 24, 184), (222, 44, 44), (184, 14, 14)

# --- backgrounds: (words, rect of the Japanese, box of the English, size, align)
FOOTER = [("OK", (108, 247, 150, 266), (111, 247, 180, 266), 16, "left"),
          ("Cancel", (211, 247, 290, 266), (214, 247, 300, 266), 16, "left"),
          ("Reset", (349, 247, 405, 266), (352, 247, 430, 266), 16, "left")]
SCREENS = {
    "bg5557": [("Key Config", (144, 3, 338, 29), (140, 4, 340, 28), 25, "center")] + FOOTER,
    "bg5558": [
        ("Total Read", (311, 10, 388, 29), (300, 11, 398, 28), 14, "center"),
        ("Select a scenario to play.", (75, 61, 406, 86), (60, 62, 420, 85), 19, "center"),
        ("Best Rating", (111, 157, 208, 182), (94, 158, 224, 181), 19, "center"),
        ("Read", (283, 157, 358, 182), (266, 158, 376, 181), 19, "center"),
        ("Main Menu", (344, 246, 466, 267), (346, 247, 466, 266), 16, "left"),
    ],
    "bg5560": [
        ("Options", (224, 4, 476, 37), (230, 5, 470, 36), 30, "right"),
        ("Sound", (70, 52, 154, 76), (73, 54, 200, 75), 19, "left"),
        ("Volume", (145, 77, 217, 95), (146, 77, 230, 94), 15, "left"),
        ("Volume", (145, 99, 217, 116), (146, 99, 230, 115), 15, "left"),
        ("Fast Skip", (70, 133, 196, 157), (73, 135, 230, 156), 19, "left"),
        ("Include Unread", (123, 163, 209, 182), (101, 164, 231, 181), 15, "center"),
        ("Exclude Unread", (251, 163, 369, 182), (245, 164, 375, 181), 15, "center"),
        ("Key Config", (70, 202, 216, 225), (73, 204, 260, 224), 19, "left"),
    ] + FOOTER,
    "bg5564": [("Select", (99, 239, 140, 261), (103, 240, 190, 260), 16, "left"),
               ("Play", (239, 239, 278, 261), (242, 240, 320, 260), 16, "left"),
               ("Back", (382, 239, 420, 261), (385, 240, 460, 260), 16, "left")],
    "ofbg0": [("Found", (338, 10, 388, 30), (320, 11, 383, 29), 14, "right"),
              ("Back", (322, 246, 358, 264), (325, 246, 390, 264), 15, "left"),
              ("Details", (410, 246, 450, 264), (413, 246, 478, 264), 15, "left")],
}
DATABASE = "F.O.A.F. File Database"
# bg5557: the thin rules the game writes "Deduction Logic" on, lengthened to 122 px away from the PSP: row, x0, x1
RULES = [(176, 179, 301), (241, 179, 301), (208, 38, 160), (208, 320, 442)]
RULE_GREY = (133, 133, 133, 255)

# --- audio drama: titles (trtx, 80 px a block) with the letter that is red; the player overlay (trplay)
DRAMAS = [("The Smiling Man", "M"), ("Unfortunately", "f"), ("Atonement Mail", "A"), ("Class Reunion", "R"),
          ("Cause of Death", "D"), ("Meat", "M")]
PLAYER = [("Playing", (200, 8, 280, 30), (180, 9, 300, 29), "center"),
          ("Stop", (242, 76, 285, 99), (246, 78, 320, 98), "left")]


def scrub(picture, rect, over=13, grow=2, seed=1):
    """Inpaint what is brighter than its surroundings inside rect, with its dark rim, and put grain back. Returns the
    colour of the lettering taken off."""
    a = np.array(picture)
    x0, y0, x1, y1 = rect
    lum = a[..., :3].mean(2).astype(np.uint8)
    ground = cv2.medianBlur(lum, 31).astype(int)
    off = lum[y0:y1, x0:x1].astype(int) - ground[y0:y1, x0:x1]
    bright = off > over
    colour = np.percentile(a[y0:y1, x0:x1, :3][bright], 70, axis=0) if bright.any() else np.array(WHITE)
    near = cv2.dilate(bright.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    ink = (bright | near & (off < -7)).astype(np.uint8)
    full = np.zeros(lum.shape, np.uint8)
    full[y0:y1, x0:x1] = cv2.dilate(ink, np.ones((2 * grow + 1,) * 2, np.uint8))
    filled = cv2.inpaint(a[..., :3].copy(), full, 4, cv2.INPAINT_TELEA).astype(int)
    noise = np.random.default_rng(seed).integers(-4, 5, int(full.sum()))[:, None]
    a[full > 0, :3] = np.clip(filled[full > 0] + noise, 0, 255)
    picture.paste(Image.fromarray(a))
    return tuple(int(v) for v in colour)


def screen(name):
    picture = kit.open_art(name)
    colours = [scrub(picture, rect) for _, rect, _, _, _ in SCREENS[name]]
    if name == "bg5560":  # the double rule under the heading stays as it was
        picture.paste(kit.open_art(name).crop((200, 38, 480, 46)), (200, 38))
    if name == "ofbg0":
        head = picture.crop((0, 0, 480, 33))  # so that nothing of the grid below is drawn up into the heading
        scrub(head, (8, 4, 334, 33), over=7, grow=4)
        picture.paste(head, (0, 0))
    if name == "bg5557":
        for y, x0, x1 in RULES:
            picture.paste(RULE_GREY, (x0, y, x1, y + 1))
    for (words, _, box, size, align), colour in zip(SCREENS[name], colours):
        kit.text(picture, words, box, colour, edge=(12, 12, 12), size=size, align=align,
                 shadow=(BLACK, 1, 1))
    if name == "ofbg0":
        kit.text(picture, DATABASE, (12, 8, 330, 34), (250, 248, 240), size=24, align="left",
                 glow=(214, 200, 172), glow_width=2)
    return picture


def blood(cell):
    """The alpha of a highlighted cell's splatter: the red pixels as they are, carried across the places where the
    Japanese letters covered it."""
    r, g, b, alpha = (cell[..., k].astype(int) for k in range(4))
    red = (r > 60) & (g < 0.36 * r) & (b < 0.36 * r) & (alpha > 0)
    covered = ((alpha > 0) & ~red).astype(np.uint8)
    return cv2.inpaint(np.where(red, alpha, 0).astype(np.uint8), covered, 3, cv2.INPAINT_TELEA)


def title_letters(words, top):
    """L mask of one label over the whole sheet's cell (96 x 80); two lines are staggered like the Japanese."""
    lines = words.split("\n")
    size, canvas = TITLE_SIZE, (96, 80)
    widths = [kit.width(t, kit.BRUSH, size) for t in lines]
    whole = np.zeros((80, 96), np.uint8)
    for n, (line, wide) in enumerate(zip(lines, widths)):
        shift = 0 if len(lines) == 1 else min(8, max(0, (90 - wide) / 2)) * (-1 if n == 0 else 1)
        y = top + (n - (len(lines) - 1) / 2) * LEADING
        box = (48 + shift - wide / 2, y - 12, 48 + shift + wide / 2, y + 12)
        box = tuple(round(v) for v in box)
        box = (box[0], box[1], box[2] + 1, box[3])
        whole = np.maximum(whole, np.array(kit.mask_of(line, canvas, box, kit.BRUSH, size)))
    return Image.fromarray(whole)


def title():
    original = np.array(kit.open_art("bg5569"))
    picture = Image.new("RGBA", (192, 800), (0, 0, 0, 0))
    for row, words in enumerate(TITLE):
        letters = title_letters(words, 40)
        plain = Image.new("RGBA", (96, 80), (0, 0, 0, 0))
        kit.blend(plain, GREY, letters)
        picture.paste(plain, (0, row * 80))

        splat = blood(original[row * 80:row * 80 + 80, 96:])
        lit = Image.new("RGBA", (96, 80), (0, 0, 0, 0))
        kit.blend(lit, BLOOD, Image.fromarray(splat))
        kit.blend(lit, CREAM, kit.grown(letters, 3).point(lambda v: v * 2 // 5))
        kit.blend(lit, CREAM, kit.grown(letters, 2))
        kit.blend(lit, ORANGE, letters)
        ink = np.array(letters) > 0
        kit.blend(lit, BLOOD, Image.fromarray((splat * ink * 0.35).astype(np.uint8)))
        picture.paste(lit, (96, row * 80))
    return picture


def system():
    picture = kit.open_art("sys2")
    size = min(kit.largest(words, box[2] - box[0] - 6, range(19, 11, -1)) for words, box in HEADINGS)
    kit.clear(picture, (64, 93, 202, 121))  # the last heading with its glow, down to the first bar
    for words, box in HEADINGS:
        kit.clear(picture, box)
        kit.text(picture, words, box, (222, 204, 184), edge=(232, 130, 24), size=size,
                 glow=(255, 146, 4), glow_width=2)
    a = np.array(picture)
    for _, top in BARS:  # every row of a bar is one colour
        a[top:top + 22, 2:191] = a[top:top + 22, 1:2]
    for x in range(8, 40):  # the chip's face, carried over from the clean columns at its sides
        t = (x - 7) / 33
        a[101:116, x] = np.round(a[101:116, 7] * (1 - t) + a[101:116, 40] * t)
    picture = Image.fromarray(a)
    for words, top in BARS:
        kit.text(picture, words, (4, top, 189, top + 20), BLACK, edge=WHITE, size=17)
    kit.text(picture, CHIP, (7, 101, 40, 115), (232, 228, 220), size=12, squeeze=0.78, shadow=(BLACK, 1, 1))
    return picture


def stamp():
    """sys1: the red seal over what is finished. The word stands across its ring, which breaks off around it."""
    picture = kit.open_art("sys1")
    kit.clear(picture, STAMP)
    x0, y0, x1, y1 = STAMP
    big = 8
    ring = Image.new("L", ((x1 - x0) * big, (y1 - y0) * big), 0)
    draw = ImageDraw.Draw(ring)
    draw.ellipse((big // 2, big // 2, ring.width - big // 2 - 1, ring.height - big // 2 - 1), outline=255, width=big * 3 // 2)
    draw.rectangle((0, 6 * big, ring.width, 18 * big), fill=0)
    layer = Image.new("L", picture.size, 0)
    layer.paste(ring.resize((x1 - x0, y1 - y0), Image.LANCZOS), (x0, y0))
    kit.blend(picture, SEAL_DARK, layer)
    word = kit.mask_of("Done", picture.size, (x0 + 1, y0 + 6, x1, y0 + 18), kit.BRUSH, 15, squeeze=0.75)
    kit.blend(picture, SEAL, word.point(lambda v: min(255, v * 3 // 2)))
    return picture


def dramas():
    picture = kit.open_art("trtx")
    for n, (words, red) in enumerate(DRAMAS):
        top = n * 80
        kit.clear(picture, (0, top, 272, top + 42))  # title
        kit.clear(picture, (0, top + 56, 272, top + 74))  # the kana reading
        line, size = f"\u201c{words}\u201d", 25
        wide = kit.width(line, size=size)
        box = (20, top + 8, 20 + round(wide) + 2, top + 39)
        mask = kit.text(picture, line, box, WHITE, edge=BLACK, edge_width=2, size=size, align="left")
        at = line.index(red)
        x0 = box[0] - 1 + kit.width(line[:at + 1], size=size) - kit.width(red, size=size)
        x1 = box[0] - 1 + kit.width(line[:at + 1], size=size)
        cut = np.array(mask)
        cut[:, :max(0, round(x0))] = 0
        cut[:, round(x1) + 1:] = 0
        kit.blend(picture, (236, 0, 0), Image.fromarray(cut))
    return picture


def player():
    picture = kit.open_art("trplay")
    for words, old, box, align in PLAYER:
        picture.paste((0, 0, 0, 255), old)
        kit.text(picture, words, box, (208, 208, 208), size=16, align=align)
    return picture


def main():
    makers = {"bg5569": title, "sys1": stamp, "sys2": system, "trtx": dramas, "trplay": player}
    for name in sys.argv[1:] or [*makers, *SCREENS]:
        kit.save(makers[name]() if name in makers else screen(name), GROUP, name)


if __name__ == "__main__":
    main()
