"""Draw the papers and lettering inside scene art (Kokkuri-san board, mail, letters, clippings, signs, brush words).

    python -X utf8 tools/gfx_writings.py [NAME ..]     -> gfx/out/writings/NAME.png

The Japanese comes off by inpainting the strokes; English is drawn on a flat canvas four times the size and laid
into the picture through a four-corner perspective, so it follows the slant of the sheet. Ink is either a factor of
the paper under it (shading and light carry through) or a fixed colour. The wording is the DS patch's.
Kept as they are: bg3411 and bg3414 (the hornless demon character), tex4303 and tex4304 (dog and fox charms)."""
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import gfxkit as kit

S = 4
HAND, PRINT = kit.BRUSH, kit.SERIF


# ---------------------------------------------------------------- helpers
def orig(name):
    return np.array(kit.open_art(name))


def save(a, name):
    kit.save(Image.fromarray(a), "writings", name)


def polygon(a, points):
    big = np.zeros((a.shape[0] * S, a.shape[1] * S), np.uint8)
    cv2.fillPoly(big, [np.int32(np.array(points, float) * S)], 255)
    return cv2.resize(big, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA) > 100


def rot_quad(cx, cy, w, h, deg):
    """Corners (TL, TR, BR, BL) of a w x h box turned deg clockwise about its centre."""
    t = np.radians(deg)
    r = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    return [tuple(np.array([cx, cy]) + r @ np.array([dx * w / 2, dy * h / 2]))
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def heal(a, mask, radius=3):
    """Inpaint the masked pixels and give them back some of the paper's grain. They become opaque: the Japanese
    strokes hold see-through pixels."""
    rgb = a[..., :3].copy()
    clean = cv2.inpaint(rgb, mask.astype(np.uint8) * 255, radius, cv2.INPAINT_TELEA).astype(float)
    detail = rgb.astype(float) - cv2.GaussianBlur(rgb, (0, 0), 1.2)
    spread = np.clip(np.std(detail[~mask]), 0, 5) * 0.6
    clean += np.random.default_rng(1).normal(0, spread, mask.shape)[..., None]
    a[..., :3][mask] = np.clip(clean, 0, 255).astype(np.uint8)[mask]
    a[..., 3][mask] = 255


def lift(a, points, thresh=18, k=15, grow=1):
    """Take strokes darker than their surroundings out of the polygon."""
    grey = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2GRAY)
    around = cv2.medianBlur(grey, k).astype(int)
    mask = ((around - grey.astype(int) > thresh) & polygon(a, points)).astype(np.uint8)
    if grow:
        mask = cv2.dilate(mask, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
    heal(a, mask.astype(bool))


def flatten(a, points, thresh=10, grow=1):
    """Paint strokes on a plain surface over with the surface's own shading (a fitted curve) and grain."""
    inside = polygon(a, points) & (a[..., 3] > 0)
    ys, xs = np.nonzero(inside)
    x, y = (xs - xs.mean()) / 64, (ys - ys.mean()) / 64
    basis = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=1)
    values = a[..., :3][inside].astype(float)
    grey = values.mean(axis=1)
    plain = grey > np.percentile(grey, 45)
    for _ in range(6):
        coef = np.linalg.lstsq(basis[plain], values[plain], rcond=None)[0]
        fit = basis @ coef
        plain = np.abs(grey - fit.mean(axis=1)) < thresh
    mask = np.zeros(a.shape[:2], np.uint8)
    mask[ys, xs] = grey < fit.mean(axis=1) - thresh
    if grow:
        mask = cv2.dilate(mask, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
    paint = mask[ys, xs].astype(bool)
    noise = np.random.default_rng(2).normal(0, min(np.std((grey - fit.mean(axis=1))[plain]), 5), len(xs))
    values[paint] = np.clip(fit + noise[:, None], 0, 255)[paint]
    a[ys, xs, :3] = values.astype(np.uint8)


def canvas(size, items):
    """L picture, S times size. items: (text, x, y, points, font, anchor[, widest]); x, y in picture pixels."""
    im = Image.new("L", (int(size[0] * S), int(size[1] * S)), 0)
    for text, x, y, points, font, anchor, *widest in items:
        face = ImageFont.truetype(str(kit.ROOT / "fonts" / font), int(round(points * S)))
        left, top, right, bottom = face.getbbox(text, anchor=anchor)
        limit = (widest[0] if widest else size[0]) * S
        if right - left <= limit:
            ImageDraw.Draw(im).text((x * S, y * S), text, 255, face, anchor)
            continue
        if right - left > limit / 0.8:
            raise ValueError(f"{text!r} would be condensed to {limit / (right - left):.2f}")
        line = Image.new("L", (right - left, bottom - top), 0)  # condense a line that is too wide
        ImageDraw.Draw(line).text((-left, -top), text, 255, face, anchor)
        line = line.resize((int(limit), bottom - top), Image.LANCZOS)
        im.paste(255, (int(x * S + left * limit / (right - left)), int(y * S + top)), line)
    return im


def cover(a, quad, im):
    """Coverage 0..1 of the canvas laid into the quad (TL, TR, BR, BL) of the picture."""
    w, h = im.size
    source = np.float32([(0, 0), (w, 0), (w, h), (0, h)])
    matrix = cv2.getPerspectiveTransform(source, np.float32(quad) * S)
    big = cv2.warpPerspective(np.array(im), matrix, (a.shape[1] * S, a.shape[0] * S), flags=cv2.INTER_LINEAR)
    return cv2.resize(big, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA).astype(float) / 255


def ink(a, c, colour, strength=1.0, gain=1.25):
    """colour: a float (share of the paper's own brightness left) or an RGB."""
    c = np.clip(c * gain, 0, 1)[..., None] * strength
    under = a[..., :3].astype(float)
    top = under * colour if isinstance(colour, float) else np.array(colour, float)
    a[..., :3] = np.clip(under * (1 - c) + top * c, 0, 255).astype(np.uint8)


def write(a, quad, size, items, colour, **kw):
    ink(a, cover(a, quad, canvas(size, items)), colour, **kw)


# ---------------------------------------------------------------- Kokkuri-san board
# grid: the kana block as TL, TR, BR, BL; labels: (English, centre x, y) over 男 女 いいえ はい; angle of the labels
BOARDS = {
    "bg1328": dict(grid=[(121, 123), (369, 141), (362, 222), (114, 202)],
                   labels=[("Man", 146, 57), ("Woman", 193, 61), ("No", 313, 73), ("Yes", 368, 76)],
                   angle=4.5, size=23),
    "bg1329": dict(grid=[(93, 154), (382, 95), (402, 191), (117, 247)],
                   labels=[("Man", 99, 73), ("Woman", 154, 61), ("No", 297, 36), ("Yes", 361, 23)],
                   angle=-10, size=26),
    "tex3313": dict(grid=[(125, 139), (338, 128), (343, 198), (130, 209)],
                    labels=[("Man", 140, 83), ("Woman", 181, 81), ("No", 282, 77), ("Yes", 330, 75)],
                    angle=-3, size=20),
}
SPREAD = {"Man": -8, "Woman": 5}  # the English words are wider than 男 and 女: move them apart
ROOM = {"Man": (26, 1.25), "Woman": (26, 1.25), "No": (46, 1.25), "Yes": (36, 1.25)}  # width, height/size of the kana


def board(name):
    a = orig(name)
    d = BOARDS[name]
    red = a[..., 0].astype(int) - a[..., 1]
    blood = cv2.GaussianBlur(((red > 28) & (a[..., 1] < 45)).astype(np.float32), (0, 0), 1.2)
    if name != "tex3313":
        blood[:] = 0
    tl, tr, br, bl = (np.array(p, float) for p in d["grid"])
    wide, high = np.linalg.norm(tr - tl), np.linalg.norm(bl - tl)
    right, down = (tr - tl) / wide, (bl - tl) / high
    around = [tl - 13 * right - 12 * down, tr + 13 * right - 12 * down,
              br + 13 * right + 13 * down, bl - 13 * right + 13 * down]
    if name == "tex3313":  # the kana that showed through the blood: thin dark strokes on the red
        stained = cv2.morphologyEx((blood > 0.5).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        outside = a.copy()
        lift(a, around, thresh=14, k=21, grow=2)
        keep = stained.astype(bool)
        a[keep] = outside[keep]
        smooth = cv2.medianBlur(a[..., :3].copy(), 9)
        marks = keep & (smooth[..., 0].astype(int) - a[..., 0] > 10) & (a[..., 0] < 45)
        marks = cv2.dilate(marks.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & keep
        a[..., :3][marks] = smooth[marks]
    else:
        lift(a, around, thresh=14, k=21, grow=2)
    for text, x, y in d["labels"]:
        wide_box, tall = ROOM[text]
        lift(a, rot_quad(x, y, wide_box * d["size"] / 22, d["size"] * tall, d["angle"]), thresh=14, k=21, grow=2)
    margin = 14
    size = (wide + 2 * margin, high + 2 * margin)
    jitter = np.random.default_rng(7)
    items = []
    for i, letter in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
        row, col = divmod(i, 9)
        items.append((letter, margin + wide * col / 8 + jitter.uniform(-1, 1),
                      margin + high * (0.08 + 0.43 * row) + jitter.uniform(-1, 1),
                      d["size"] * 1.08, HAND, "mm"))
    # the canvas, margins included, mapped so its inner rectangle falls on the grid corners
    w, h = size
    matrix = cv2.getPerspectiveTransform(
        np.float32([(margin, margin), (w - margin, margin), (w - margin, h - margin), (margin, h - margin)]),
        np.float32(d["grid"]))
    outer = cv2.perspectiveTransform(np.float32([[(0, 0), (w, 0), (w, h), (0, h)]]), matrix)[0]
    ink(a, cover(a, outer, canvas(size, items)) * (1 - 0.7 * blood), 0.18)
    for text, x, y in d["labels"]:
        x += SPREAD.get(text, 0)
        label = cover(a, rot_quad(x, y, 64, 32, d["angle"]),
                      canvas((64, 32), [(text, 32, 16, d["size"], HAND, "mm")]))
        ink(a, label, 0.18)
    save(a, name)


# ---------------------------------------------------------------- mail and letters
# one entry per paragraph of the Japanese
MAIL = ["I witnessed the culprit behind the serial murders happening in Tokyo. I can't go into detail in a mail.",
        "But I want to stop the culprit somehow. If you are willing to help, please reply with your phone number.",
        "If you find it hard to help, please send this mail to 10 friends within 3 days.",
        "If you don't, you may become the next victim of the serial murders...",
        "------END------"]


def mail():
    a = orig("tex3113")
    a[30:455, 4:228] = a[10, 10]
    picture = Image.fromarray(a)
    size, left, room, y = 15, 20, 196, 46
    for paragraph in MAIL:
        lines, line = [], ""
        for word in paragraph.split(" "):
            longer = f"{line} {word}".strip()
            if line and kit.width(longer, PRINT, size) > room:
                lines.append(line)
                line = word
            else:
                line = longer
        for text in lines + [line]:
            box = (left, y, left + room, y + 20)
            kit.text(picture, text, box, (24, 24, 24), size=size, align="center" if text.startswith("--") else "left")
            y += 20
    if y > 455:
        raise ValueError(f"mail too long: {y}")
    kit.save(picture, "writings", "tex3113")


def misfortune():
    a = orig("tex4109")
    lift(a, [(27, 61), (137, 61), (137, 222), (27, 222)], thresh=18, k=17)
    lines = [("This is a letter of", 74), ("misfortune.", 86),
             ("Within 7 days, send a", 102), ("letter with these same", 114), ("words to 5 people.", 126),
             ("If it stops with you,", 143), ("misfortune is certain", 155), ("to visit you.", 167),
             ("This is not a prank.", 184),
             ("* Be sure to copy it", 201), ("out by hand.", 213)]
    write(a, [(0, 0), (176, 0), (176, 272), (0, 272)], (176, 272),
          [(t, 30, y, 13, HAND, "lm", 106) for t, y in lines], 0.15, gain=1.35)
    save(a, "tex4109")


def note():
    a = orig("tex4438")
    paper = [(37, 49), (128, 66), (97, 216), (6, 193), (26, 120)]
    lift(a, paper, thresh=30, k=15)
    lines = ["If my little", "brother is ever", "in trouble,", "please do", "something", "for him."]
    items = [(t, 4, 12 + 15 * i, 16, HAND, "lm", 84) for i, t in enumerate(lines)]
    items += [("Suimei Kirisaki", 86, 112, 16, HAND, "rm", 84)]
    write(a, rot_quad(66, 130, 90, 124, 14), (90, 124), items, 0.15, gain=1.35)
    save(a, "tex4438")


def onee_chan():
    a = orig("bg3422")
    quad = [(108, 27), (374, 44), (357, 246), (92, 228)]  # the writing area of the sheet
    rgb = a[..., :3].astype(int)
    inner = [(116, 46), (368, 60), (354, 224), (100, 212)]
    blue = (rgb[..., 2] - rgb[..., 0] > 45) & polygon(a, inner)  # the ruled lines, upright for Japanese
    # strokes and rules in one pass: inpainting either alone smears the other into the paper
    grey = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2GRAY)
    hat = cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    marks = blue | ((hat > 11) & polygon(a, inner))
    heal(a, cv2.dilate(marks.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool), radius=5)
    body = ["I'm not mad at you, Onee-chan.",
            "Because I still like you, Onee-chan.",
            "You're really bad at games, Onee-chan,",
            "and you didn't know very much about",
            "comics, but it was super fun when you",
            "played with me... I'll tell Mama.",
            "I'll say Onee-chan isn't a bad person.",
            "So let's play together again, okay?",
            "Next time, can I bring my friend?",
            "My friend is better at games than me."]
    size = (266, 202)
    rules = Image.new("L", (size[0] * S, size[1] * S), 0)
    pen = ImageDraw.Draw(rules)
    for i in range(len(body)):
        y = (53 + 14.4 * i) * S
        pen.line([(14 * S, y), (252 * S, y)], 255, 4)
    ink(a, cover(a, quad, rules), (60, 70, 170), strength=0.6)
    items = [("To Onee-chan", 18, 29, 19, HAND, "lm")]
    items += [(t, 18, 46 + 14.4 * i, 15, HAND, "lm", 234) for i, t in enumerate(body)]
    write(a, quad, size, items, 0.12, gain=1.45)
    save(a, "bg3422")


# ---------------------------------------------------------------- clippings, stone, sign, plans, labels
def clipping():
    a = orig("tex3511")
    main = [(102, 41), (113, 218), (93, 219), (82, 42)]
    long = [(102, 41), (114.4, 240), (94.4, 241), (82, 42)]  # the school's full name runs on down the column
    sub = [(80, 85), (90, 236), (75, 237), (65, 86)]
    side = [(55, 117), (55, 186), (32, 187), (32, 118)]
    for quad in (main, sub, side):
        lift(a, quad, thresh=12, k=25)
    write(a, long, (200, 19), [("Girl Spirited Away at Inuyama Girls' School", 100, 10, 12, PRINT, "mm", 199)], 0.15,
          gain=1.35)  # read out in story:2224c8
    write(a, sub, (151, 13), [("Police Consider Foul Play", 75, 6.5, 12.5, PRINT, "mm", 148)], 0.18, gain=1.35)
    write(a, side, (69, 23), [("Science Teacher", 34, 6, 10, PRINT, "mm", 66),
                              ("Missing", 34, 17, 11, PRINT, "mm", 66)], 0.18, gain=1.4)
    save(a, "tex3511")


def rekindled():
    a = orig("tex4439")
    area = [(319, 27), (349, 33), (334, 111), (299, 102)]  # between the rules round the headline
    lift(a, area, thresh=14, k=19)
    quad = [(347, 33), (333, 108), (302, 101), (318, 27)]  # reads downwards
    write(a, quad, (76, 32), [("House Burns", 38, 9, 13.5, PRINT, "mm", 72),
                              ("Down, 2 Dead", 38, 23, 13.5, PRINT, "mm", 74)], 0.18, gain=1.35)
    save(a, "tex4439")


def regrain(a, box, shift):
    """Replace a column (x0, y0, x1, y1) with the grain found shift pixels to either side, at its own brightness."""
    x0, y0, x1, y1 = box
    rgb = a[..., :3].astype(np.float32)
    mask = np.zeros(a.shape[:2], np.float32)
    mask[y0:y1, x0:x1] = 1
    keep = 1 - mask
    level = cv2.GaussianBlur(rgb * keep[..., None], (0, 0), 9.0)
    level /= np.maximum(cv2.GaussianBlur(keep, (0, 0), 9.0), 1e-4)[..., None]
    grain = rgb - cv2.GaussianBlur(rgb, (0, 0), 4.0)
    mid = (x0 + x1) // 2
    donor = np.where((np.arange(a.shape[1]) < mid)[None, :, None],
                     np.roll(grain, shift, axis=1), np.roll(grain, -shift, axis=1))
    soft = cv2.GaussianBlur(mask, (0, 0), 1.0)
    soft = np.maximum(soft, mask * 0.9)[..., None]
    a[..., :3] = np.clip(rgb * (1 - soft) + (level + donor) * soft, 0, 255).astype(np.uint8)


def stone():
    a = orig("tex4612")
    regrain(a, (56, 30, 76, 216), 20)  # the column of the inscription
    # spelled out as in the script: the narrator only later sees that it is 1103
    items = [("One One", 66, 54, 17, PRINT, "mm"), ("Zero Three", 66, 75, 17, PRINT, "mm"),
             ("Died", 66, 125, 17, PRINT, "mm"), ("1948", 66, 147, 18, PRINT, "mm")]
    whole = [(0, 0), (160, 0), (160, 272), (0, 272)]
    c = cover(a, whole, canvas((160, 272), items))
    ink(a, np.roll(c, 1, axis=1), (135, 142, 145), strength=0.75)  # lit edge of the cut
    ink(a, c, (6, 8, 10))
    save(a, "tex4612")


def clinic():
    a = orig("tex4416")
    top = [(137, 26), (216, 44), (214, 70), (137, 56)]
    name = [(212, 62), (308, 76), (304, 130), (211, 118)]
    clinic_line = [(233, 130), (390, 148), (388, 172), (232, 160)]
    for quad in (top, name, clinic_line):
        lift(a, quad, thresh=18, k=25, grow=2)
    lift(a, [(380, 147), (428, 154), (426, 186), (378, 180)], thresh=6, k=31)  # the last kana, black on near black
    heal(a, polygon(a, [(372, 140), (386, 143), (384, 176), (370, 173)]), radius=5)  # a kana stroke in the black
    # the first kanji, in the shade: too faint for lift
    heal(a, polygon(a, [(137, 27), (156, 31), (156, 59), (137, 55)]), radius=5)
    write(a, [(149, 30), (225, 46), (223, 70), (149, 56)], (80, 28),  # right of the shade on the left
          [("Obstetrics &", 40, 8, 13, PRINT, "mm", 78), ("Gynecology", 40, 21, 13, PRINT, "mm", 78)], (8, 10, 10),
          gain=1.5)
    write(a, [(213, 66), (310, 81), (307, 127), (212, 114)], (98, 48),
          [("Granada", 49, 24, 29, PRINT, "mm", 96)], (12, 16, 16), gain=1.35)
    write(a, [(212, 127), (372, 146), (370, 173), (212, 154)], (160, 28),  # ends before the wall goes black
          [("Maternity Clinic", 80, 14, 23, PRINT, "mm", 156)], (6, 8, 8), gain=1.5)
    save(a, "tex4416")


def floor_plan():
    a = orig("tex4505")
    lab = [(121, 33), (163, 29), (167, 57), (126, 62)]
    earth = [(132, 90), (172, 85), (176, 106), (136, 112)]
    music = [(284.5, 17), (326, 11), (329, 31), (287, 37)]
    crafts = [(292.5, 68), (336, 61), (340, 83), (295.5, 89)]
    for area in (lab, earth, music, crafts):
        flatten(a, area, thresh=12)
    flatten(a, [(115.5, 7), (160, 3), (161, 13), (117.5, 18)], thresh=10, grow=0)  # the prep room: between its walls
    # the ruled lines that ran under the Japanese
    ruled = np.zeros((a.shape[0] * S, a.shape[1] * S), np.uint8)
    for x0, x1, y in ((283.5, 328, 28.75), (293, 337, 80)):
        cv2.line(ruled, (int(x0 * S), int((y - 0.15 * (x0 - 272)) * S)), (int(x1 * S), int((y - 0.15 * (x1 - 272)) * S)),
                 255, int(1.6 * S))
    ink(a, cv2.resize(ruled, a.shape[1::-1], interpolation=cv2.INTER_AREA) / 255, 0.55, gain=1.0)
    write(a, rot_quad(139.3, 10.3, 44, 11, -7), (44, 11), [("Prep Room", 22, 5.5, 10, PRINT, "mm", 43)], 0.05,
          gain=1.6)
    for lines, x, y, angle in ((("Science", "Lab"), 146, 46, -9), (("Earth", "Science"), 154.5, 99, -9),
                               (("Music", "Room"), 308, 24, -7), (("Crafts", "Room"), 318, 75, -7)):
        items = [(t, 22, 7 + 12 * i, 12, PRINT, "mm", 40) for i, t in enumerate(lines)]
        write(a, rot_quad(x, y, 44, 26, angle), (44, 26), items, 0.05, gain=1.5)
    save(a, "tex4505")


def pack(a, dx):
    """The brand on Suimei's cigarettes; the packet sits dx pixels further right in one of the two pictures."""
    flatten(a, [(x + dx, y) for x, y in ((38, 63), (76, 68), (71, 112), (27, 112))], thresh=16)
    write(a, [(x + dx, y) for x, y in ((68, 69), (59, 112), (37, 108), (45, 65))], (44, 23),
          [("Shien", 22, 11.5, 18, HAND, "mm", 42)], 0.2)


def case_file(name):
    a = orig(name)
    if name == "tex4711":
        lift(a, [(220, 93), (470, 8), (478, 43), (248, 112), (228, 115)], thresh=18, k=17)
        quad, size = [(216, 92), (472, 4), (480, 45), (228, 119)], (270, 31)
        items = [("Unofficial Metropolitan Police Case File", 8, 8.5, 14.5, PRINT, "lm", 250),
                 ("Subject: Domei Kirisaki", 250, 22.5, 14.5, PRINT, "rm", 190)]
        pack(a, 0)
    else:  # torn: the rest of the title and the name are gone
        lift(a, [(229, 87), (428, 33), (446, 47), (236, 108)], thresh=18, k=17)
        quad, size = [(222, 85), (440, 27), (448, 54), (231, 114)], (226, 29)
        items = [("Unofficial Metropolitan Police", 9, 8.5, 14, PRINT, "lm", 180),
                 ("Subject:", 144, 21.5, 14, PRINT, "rm", 70)]
        pack(a, 23)
    write(a, quad, size, items, 0.12, gain=1.45)
    if name == "tex4710":  # the narration reads this much of the faded name
        write(a, quad, size, [("Kiri", 150, 21.5, 14, PRINT, "lm", 34)], 0.5)
    save(a, name)


def sketch():
    a = orig("tex4712")
    lift(a, [(16, 183), (90, 183), (90, 220), (16, 220)], thresh=6, k=25, grow=2)
    write(a, [(0, 0), (160, 0), (160, 320), (0, 320)], (160, 320),
          [("Very hairy.", 22, 201, 18, HAND, "lm", 80)], (112, 92, 80))
    save(a, "tex4712")


def resume():
    a = orig("bg3423")
    quad = rot_quad(278, 37.5, 54, 17, 23)
    lift(a, quad, thresh=10, k=15)
    write(a, quad, (54, 17), [("Résumé", 27, 8.5, 16, PRINT, "mm", 50)], (30, 16, 10))
    save(a, "bg3423")


def portrait():
    a = orig("bg3418")
    plate = [(241, 261), (317, 213), (321, 236), (265, 271), (243, 271)]  # inside its edge
    flatten(a, plate, thresh=11)
    write(a, rot_quad(279.5, 242, 90, 17, -32), (90, 17),
          [("Kyoko Yukimura", 45, 8.5, 12, PRINT, "mm", 86)], 0.12, gain=1.4)
    save(a, "bg3418")


# ---------------------------------------------------------------- brush words
def brush_cover(a, quad, size, items, rough=3):
    """Coverage of heavy brush lettering with a ragged edge."""
    g = cv2.dilate(np.array(canvas(size, items)), np.ones((rough, rough), np.uint8))
    noise = cv2.GaussianBlur(np.random.default_rng(3).normal(0, 1, g.shape).astype(np.float32), (0, 0), 2.0)
    soft = cv2.GaussianBlur(g.astype(np.float32), (0, 0), 2.0)
    g = np.where(soft + noise * 110 > 128, 255, 0).astype(np.uint8)
    return cover(a, quad, Image.fromarray(g))


def brush_word(name, lines):
    """Replace the big characters, keeping the ink's own shading."""
    a = orig(name)
    rgb = a[..., :3].astype(int)
    pale = name in ("bg3412", "bg3413")  # pale ink on black
    if pale:
        old = rgb.sum(2) > 90
    else:
        area = [(163, 26), (315, 26), (315, 236), (163, 236)] if name == "bg3410" else \
            [(160, 86), (284, 100), (278, 192), (156, 164)]
        # ink: far darker than the paper round it (the sheet itself is in shade at its edges)
        grey = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2GRAY)
        paper = cv2.morphologyEx(grey, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
        old = polygon(a, area) & (grey < 0.66 * paper)
    wide = cv2.dilate(old.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    # the ink's colours, carried on outwards so that new strokes anywhere find one
    solid = cv2.erode(old.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    total = cv2.GaussianBlur(a[..., :3].astype(np.float32) * solid[..., None], (0, 0), 30.0)
    colours = total / np.maximum(cv2.GaussianBlur(solid, (0, 0), 30.0), 1e-6)[..., None]
    colours = np.clip(colours + np.random.default_rng(5).normal(0, 4, old.shape)[..., None], 0, 255)
    if pale:
        a[..., :3] = 0
    else:
        heal(a, wide, radius=6)
    if name == "bg3415":
        quad, size = rot_quad(218, 137, 118, 94, 20), (118, 94)
        items = [("CURSE", 56, 27, 45, HAND, "mm", 108), ("YOU", 60, 68, 50, HAND, "mm", 108)]
    else:
        narrow = name == "bg3410"
        width, middle = (146, 239) if narrow else (260, 245)
        quad = [(middle - width / 2, 26), (middle + width / 2, 26), (middle + width / 2, 236), (middle - width / 2, 236)]
        size = (width, 210)
        first, step, points = (55, 96, 100) if narrow else (55, 104, 122)
        items = [(t, width / 2, first + step * i, points, HAND, "mm", width - 8) for i, t in enumerate(lines)]
    c = brush_cover(a, quad, size, items, rough=3 if name == "bg3415" else 5)[..., None]
    a[..., :3] = np.clip(a[..., :3] * (1 - c) + colours * c, 0, 255).astype(np.uint8)
    save(a, name)


def verse():
    a = orig("bg3421")
    a[..., :3] = 0
    items = [("Demons and women", 240, 55, 44, HAND, "mm", 440), ("are best", 240, 101, 44, HAND, "mm"),
             ("left unseen.", 240, 147, 44, HAND, "mm"),
             ("The Lady Who Loved Insects", 240, 218, 27, HAND, "mm", 420)]
    c = brush_cover(a, [(0, 0), (480, 0), (480, 272), (0, 272)], (480, 272), items, rough=1)
    ink(a, c, (232, 232, 232), gain=1.0)
    save(a, "bg3421")


def overlay():
    """The blood lettering お前だ！！ over the scene (the legend's title)."""
    a = orig("tex4121")
    solid = a[a[..., 3] > 200][:, :3].astype(int)
    level = solid.sum(1)
    dark, body, light = (np.median(solid[(level >= np.percentile(level, lo)) & (level <= np.percentile(level, hi))], 0)
                         for lo, hi in ((0, 12), (40, 60), (90, 100)))
    mask = kit.mask_of("It's You!!", (320, 128), (4, 4, 292, 94), font=HAND, size=88, squeeze=0.8)
    mask = np.array(mask.point(lambda v: 255 if v > 110 else 0))
    mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    rng = np.random.default_rng(4)
    # a rounded, wet surface: lit from the upper left, shaded to the lower right
    height = cv2.GaussianBlur((mask > 0).astype(np.float32), (0, 0), 2.2)
    slope = np.roll(height, (-2, -2), (0, 1)) - np.roll(height, (2, 2), (0, 1))
    clots = cv2.GaussianBlur(rng.normal(0, 1, mask.shape).astype(np.float32), (0, 0), 1.3) * 26
    shine = np.clip(slope * 1.7, -1, 1)[..., None]
    colour = body + np.where(shine > 0, (light - body) * shine, (body - dark) * shine) + clots[..., None]
    out = np.zeros((128, 320, 4), np.uint8)
    shadow = np.roll(cv2.GaussianBlur(mask, (0, 0), 1.0), (3, 2), (0, 1))
    out[..., :3] = np.clip(dark * 0.5, 0, 255)
    out[..., 3] = shadow
    inside = mask > 0
    out[inside, :3] = np.clip(colour, 0, 255)[inside]
    out[inside, 3] = 255
    save(out, "tex4121")


JOBS = {
    **{n: (lambda n=n: board(n)) for n in BOARDS},
    "tex3113": mail, "tex4109": misfortune, "tex4438": note, "bg3422": onee_chan,
    "tex3511": clipping, "tex4439": rekindled, "tex4612": stone, "tex4416": clinic, "tex4505": floor_plan,
    "tex4710": lambda: case_file("tex4710"), "tex4711": lambda: case_file("tex4711"), "tex4712": sketch,
    "bg3423": resume, "bg3418": portrait, "bg3421": verse, "tex4121": overlay,
    "bg3410": lambda: brush_word("bg3410", ["KILL", "YOU"]),
    "bg3413": lambda: brush_word("bg3413", ["KILL", "YOU"]),
    "bg3412": lambda: brush_word("bg3412", ["CURSE", "YOU"]),
    "bg3415": lambda: brush_word("bg3415", ["CURSE", "YOU"]),
}

if __name__ == "__main__":
    for job in sys.argv[1:] or JOBS:
        JOBS[job]()
    print(f"{len(sys.argv[1:] or JOBS)} images")
