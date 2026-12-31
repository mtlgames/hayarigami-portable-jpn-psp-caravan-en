"""Draw the signs, papers and brush cards inside the scene art (group places).

    python -X utf8 tools/gfx_places.py [NAME ..]     -> gfx/out/places/NAME.png

The wording is the DS patch's (its gfx_places.py, gfx_signs.py and the title card of gfx_banners.py). Small print that
cannot be read at 1:1 stays as it is, as do the charm of tex4905 and the icon of tex5106."""
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

import gfxkit as kit

HAND, PRINT = kit.BRUSH, kit.SERIF
S = 8  # lettering is drawn this much larger and reduced

ENGLISH = {
    "hospital": ("Kamone University", "Hospital"),
    "school": "Hanamine High School",
    "ward": "Ward 2",
    "bus": ("Mount", "Kohiko"),
    "tag": "History",
    "gate": "Sumino University",
    "board": ("Children\u2019s", "Woods"),
    "door": ("Police History", "Compilation Office"),
    "lamp": "IN SURGERY",
    "graffiti": ("Do you", "need your", "right", "leg?"),
    "book": ("Forensic", "Medicine"),
    "wake": "Wake",
    "kin": "Kin",
    "keep": ("KEEP", "OUT"),
}
HAIKU = {"tex5918": "The stone\u2019s reek\u2014", "tex5919": "the summer grass red,", "tex5920": "the dew hot",
         "tex5921": "\u2014Matsuo Basho"}
# the exorcist's title card, one chunk a texture: (chunk, where it stands: flush to the neighbouring card)
EXORCIST = {"tex5909": ("Exo", "right"), "tex5910": ("rci", "center"), "tex5911": ("st", "left")}
NAME = {"tex5912": ("Ran", "right"), "tex5913": ("ko", "left"), "tex5914": ("In", "right"), "tex5915": ("dou", "left")}


# ---------------------------------------------------------------- helpers
def orig(name):
    return np.array(kit.open_art(name))


def save(a, name):
    kit.save(Image.fromarray(a), "places", name)


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def polygon(a, points):
    big = np.zeros((a.shape[0] * 4, a.shape[1] * 4), np.uint8)
    cv2.fillPoly(big, [np.int32(np.round(np.array(points, float) * 4))], 255)
    return cv2.resize(big, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA) > 100


def noise(n, sigma, seed=3):
    return np.random.default_rng(seed).normal(0, sigma, (n, 1))


def paint(a, mask, colour, sigma=2.0, seed=3):
    a[..., :3][mask] = np.clip(np.array(colour, float) + noise(int(mask.sum()), sigma, seed), 0, 255).astype(np.uint8)


def heal(a, mask, grow=1, radius=3):
    mask = cv2.dilate(mask.astype(np.uint8), np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
    a[..., :3] = cv2.inpaint(a[..., :3].copy(), mask * 255, radius, cv2.INPAINT_TELEA)


def smooth(a, mask, keep, sigma=1.5):
    """Repaint a plain panel with a quadratic shading fitted to its own ground. keep: (low, high) percentiles of
    brightness that are ground rather than lettering."""
    ys, xs = np.nonzero(mask)
    rgb = a[ys, xs, :3].astype(float)
    lum = rgb.sum(1)
    used = (lum >= np.percentile(lum, keep[0])) & (lum <= np.percentile(lum, keep[1]))
    u, v = (xs - xs.mean()) / 64, (ys - ys.mean()) / 64
    terms = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], 1)
    for _ in range(3):
        weights = np.linalg.lstsq(terms[used], rgb[used], rcond=None)[0]
        miss = np.abs(terms @ weights - rgb).sum(1)
        used = miss <= max(np.percentile(miss[used], 85), 12)
    paint(a, mask, terms @ weights, sigma)


def canvas(size, items):
    """L picture, S times size. items: (text, x, y, points, font, widest), (x, y) the middle of the line's capitals and
    small letters in canvas pixels; a line wider than widest is condensed."""
    out = Image.new("L", (round(size[0] * S), round(size[1] * S)), 0)
    for text, x, y, points, font, widest in items:
        face = kit.ImageFont.truetype(str(kit.ROOT / "fonts" / font), round(points * S))
        left, top, right, bottom = face.getbbox(text, anchor="ls")
        line = Image.new("L", (right - left + 2 * S, bottom - top + 2 * S), 0)
        ImageDraw.Draw(line).text((S - left, S - top), text, 255, face, "ls")
        cap = -face.getbbox("H", anchor="ls")[1]
        wide = min(line.width, round(widest * S))
        line = line.resize((wide, line.height), Image.LANCZOS)
        at = (round(x * S - wide / 2), round(y * S + cap / 2 + top - S))
        out.paste(255, at, line)
    return out


def cover(a, quad, im):
    """Coverage 0..1 of the canvas laid into the quad (TL, TR, BR, BL) of the picture."""
    w, h = im.size
    source = np.float32([(0, 0), (w, 0), (w, h), (0, h)])
    matrix = cv2.getPerspectiveTransform(source, np.float32(quad) * S)
    big = cv2.warpPerspective(np.array(im), matrix, (a.shape[1] * S, a.shape[0] * S), flags=cv2.INTER_LINEAR)
    return cv2.resize(big, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA).astype(float) / 255


def ink(a, c, colour, strength=1.0, gain=1.2):
    c = np.clip(c * gain, 0, 1)[..., None] * strength
    under = a[..., :3].astype(float)
    a[..., :3] = np.clip(under * (1 - c) + np.array(colour, float) * c, 0, 255).astype(np.uint8)


def write(a, quad, size, items, colour, **kw):
    ink(a, cover(a, quad, canvas(size, items)), colour, **kw)


def percent(a, mask, low, high):
    """Mean colour of the masked pixels between two percentiles of brightness."""
    rgb = a[..., :3][mask].astype(float)
    lum = rgb.sum(1)
    return rgb[(lum >= np.percentile(lum, low)) & (lum <= np.percentile(lum, high))].mean(0)


# ---------------------------------------------------------------- the hospital's fascia
# per picture: the lettering's quad, and the quad of the fascia that is repainted
HOSPITAL = {
    "bg0901": ([(29, 88.5), (100, 68.5), (100, 86.5), (29, 99.8)], [(29, 85.5), (101, 64.5), (101, 87.3), (29, 100.3)]),
    "bg1005": ([(41, 119.5), (137, 90.5), (137, 119), (41, 135)], [(41, 116), (137, 87.5), (137, 119.5), (41, 135.5)]),
    "bg1320": ([(36, 130), (136, 100), (136, 130), (36, 147)], [(36, 126.5), (136, 97), (136, 131), (36, 147.5)]),
}


def hospital(name):
    a = orig(name)
    letters, plate = HOSPITAL[name]
    (x0, t0), (x1, t1), (_, b1), (_, b0) = plate
    source = a.copy()

    def edges(x):
        f = (x - x0) / (x1 - x0)
        return t0 + (t1 - t0) * f, b0 + (b1 - b0) * f

    def sample(columns, v):
        found = []
        for x in columns:
            top, bottom = edges(x)
            found.append(source[int(round(top + v * (bottom - top))), x, :3].astype(float))
        return np.median(found, axis=0)

    left, right = range(x0 - 3, x0), range(x1 + 1, x1 + 5)
    rng = np.random.default_rng(4)
    mask = polygon(a, plate)
    for y, x in zip(*np.nonzero(mask)):
        top, bottom = edges(x)
        v = float(np.clip((y - top) / (bottom - top), 0.1, 0.9))
        f = (x - x0) / (x1 - x0)
        colour = sample(left, v) * (1 - f) + sample(right, v) * f
        a[y, x, :3] = np.clip(colour + rng.normal(0, 2.5), 0, 255)
    width = x1 - x0
    height = ((b0 - t0) + (b1 - t1)) / 2
    points = height * 0.54
    items = [(text, width / 2, height * at, points, PRINT, width - 3)
             for text, at in zip(ENGLISH["hospital"], (0.29, 0.74))]
    c = cover(a, letters, canvas((width, height), items))
    ink(a, np.roll(np.roll(c, 1, 0), 1, 1), (26, 26, 28), strength=0.85, gain=1.4)  # the raised letters' shadow
    ink(a, c, (222, 220, 214), gain=1.35)
    save(a, name)


# ---------------------------------------------------------------- the school's gate plate
def school(name):
    a = orig(name)
    face = polygon(a, box(193, 97, 278, 114))
    letters = percent(a, face, 88, 100)
    ground = percent(a, face, 5, 50)
    paint(a, face, ground, 2.5)
    write(a, box(193, 97, 278, 114), (85, 17), [(ENGLISH["school"], 42.5, 8.7, 11, PRINT, 81)],
          np.clip(letters * 1.5 + 25, 0, 255), gain=1.35)
    save(a, name)


# ---------------------------------------------------------------- the ward's name over the desk
# per picture: the lettering's rect, clean columns right of it, the text's middle
WARD = {
    "bg1310": ((370, 88, 405, 100), range(408, 424), (389, 94)),
    "bg1311": ((391, 86, 431, 99), range(432, 440), (412, 93)),
    "bg1806": ((391, 86, 428, 99), range(430, 444), (410, 93)),
}


def ward(name):
    a = orig(name)
    (x0, y0, x1, y1), columns, (cx, cy) = WARD[name]
    for y in range(y0, y1):
        colour = np.median(a[y, columns, :3].astype(float), axis=0)
        a[y, x0:x1, :3] = np.clip(colour + noise(x1 - x0, 1.5, y), 0, 255).astype(np.uint8)
    dark = name != "bg1310"
    if dark:  # the plate a little lighter, so that the sign can be read
        a[..., :3][y0:y1, x0:x1] = np.clip(a[..., :3][y0:y1, x0:x1].astype(int) + 7, 0, 255)
    write(a, box(cx - 21, cy - 7, cx + 21, cy + 7), (42, 14), [(ENGLISH["ward"], 21, 7, 13, PRINT, 40)],
          (2, 2, 3) if dark else (18, 18, 20), gain=1.35)
    save(a, name)


# ---------------------------------------------------------------- the bus stop
def bus_stop(name):
    a = orig(name)
    disc = np.zeros(a.shape[:2], bool)
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    disc[(xx - 280.3) ** 2 + (yy - 65) ** 2 <= 18.3 ** 2] = True
    top = disc & (yy >= 47) & (yy <= 57)
    middle = disc & (yy >= 59) & (yy <= 71)
    bottom = disc & (yy >= 73) & (yy <= 83)
    top_ground = percent(a, top, 20, 65)
    white = percent(a, middle, 65, 95)
    dark = percent(a, middle, 0, 8)
    paint(a, top, top_ground, 3)
    paint(a, middle, white, 3, 5)
    paint(a, bottom, top_ground, 3, 7)
    first, second = ENGLISH["bus"]
    light = np.clip(white * 1.2 + 15, 0, 255)
    write(a, box(262, 46.5, 298, 58.5), (36, 12), [(first, 18, 6.5, 10, PRINT, 28)], light, gain=1.3)
    write(a, box(262, 59, 298, 71.5), (36, 12.5), [(second, 18, 6.3, 12, PRINT, 34)], dark * 0.7, gain=1.3)
    save(a, name)


# ---------------------------------------------------------------- the library's shelf tags
def tag(name):
    a = orig(name)
    plate = [(116, 23.3), (149, 26.6), (149, 36.3), (116, 33)]
    old = polygon(a, [(118, 24.5), (143, 27), (143, 34), (118, 32)])
    face = percent(a, old, 65, 92)
    dark = percent(a, old, 0, 6)
    paint(a, polygon(a, plate), face * 0.8, 2)
    paint(a, polygon(a, [(117, 24.4), (148, 27.5), (148, 35.2), (117, 32.1)]), face, 2)
    write(a, plate, (33, 9.7), [(ENGLISH["tag"], 16.5, 4.9, 10, PRINT, 31)], dark * 0.6, gain=1.4)
    # the tag behind the nearer shelf shows the end of the same word
    back = polygon(a, [(71, 46), (86.5, 46), (86.5, 54.5), (71, 54.5)])
    face, dark = percent(a, back, 65, 92), percent(a, back, 0, 8)
    paint(a, back, face, 3)
    c = cover(a, box(59, 45.5, 87, 55), canvas((28, 9.5), [(ENGLISH["tag"], 14, 4.9, 9.5, PRINT, 27)]))
    ink(a, c * back, dark * 0.6, gain=1.4)
    save(a, name)


# ---------------------------------------------------------------- the university's gate
def gate(name):
    a = orig(name)
    field = polygon(a, box(179.5, 85, 195, 165))
    light = percent(a, field, 96, 100)
    smooth(a, field, (2, 65), sigma=2.5)
    # read downwards: the canvas's top left corner is the inset's top right
    quad = [(195, 85), (195, 165), (179.5, 165), (179.5, 85)]
    c = cover(a, quad, canvas((80, 15.5), [(ENGLISH["gate"], 40, 7.8, 11.5, PRINT, 77)]))
    ink(a, np.roll(c, 1, 1), (8, 10, 10), strength=0.8)
    ink(a, c, np.clip(light * 1.35 + 25, 0, 255), gain=1.3)
    save(a, name)


# ---------------------------------------------------------------- the board at the park's edge
def board(name):
    a = orig(name)
    old = polygon(a, box(520, 139, 560, 150))
    wood = percent(a, old, 5, 35)
    paint_ = percent(a, old, 92, 100)
    plate = polygon(a, box(507, 134, 563, 158))
    paint(a, plate, wood, 6, 7)
    paint(a, polygon(a, box(507, 134, 563, 135)), wood * 1.35, 3)
    paint(a, polygon(a, box(507, 157, 563, 158)), wood * 0.6, 3)
    paint(a, polygon(a, box(507, 134, 508, 158)), wood * 0.65, 3)
    items = [(text, 28, at, 11.5, PRINT, 52) for text, at in zip(ENGLISH["board"], (7, 17.5))]
    write(a, box(507, 134, 563, 158), (56, 24), items, np.clip(paint_ * 1.1 + 10, 0, 255), gain=1.3)
    save(a, name)


# ---------------------------------------------------------------- the office door
def door():
    a = orig("bg4312")
    face = polygon(a, box(299, 498, 426, 520))
    dark = percent(a, face, 0, 6)
    smooth(a, face, (45, 97), sigma=2.0)
    items = [(text, 64, at, 12.5, PRINT, 124) for text, at in zip(ENGLISH["door"], (6, 17.5))]
    write(a, [(298, 497), (427, 498.5), (427, 521.5), (298, 520)], (129, 23), items, dark * 0.6, gain=1.35)
    save(a, "bg4312")


# ---------------------------------------------------------------- funeral, vacant lot
def funeral():
    a = orig("bg1702")
    rgb = a[..., :3].astype(int)
    leaves = (rgb[..., 1] - rgb[..., 0] > 20) & (rgb[..., 1] - rgb[..., 2] > 0) | (rgb.sum(2) < 150)
    for x0, x1, y0, y1 in ((1, 8, 32, 63), (33, 42, 32, 60), (66, 76, 33, 62), (95, 105, 35, 59)):
        card = np.zeros(a.shape[:2], bool)
        card[y0:y0 + 10, x0:x1] = True
        white = percent(a, card, 55, 100)
        mask = np.zeros(a.shape[:2], bool)
        for x in range(x0, x1):
            for y in range(y0, y1):
                # the flowers stand in front of the card's foot
                if y >= 55 and leaves[y, x] and (rgb[y, x, 1] - rgb[y, x, 0] > 20 or y >= 60):
                    break
                mask[y, x] = True
        paint(a, mask, white, 2, x0)
        cx = (x0 + x1) / 2
        write(a, [(cx + 6, 34), (cx + 6, 58), (cx - 6, 58), (cx - 6, 34)], (24, 12),
              [(ENGLISH["kin"], 11, 6.2, 13, PRINT, 22)], (28, 30, 40), gain=1.3)
    # the lanterns: lettering's rect, the text's quad read downwards
    for (x0, y0, x1, y1), quad in (((163, 61, 180, 98), [(179.5, 62), (179.5, 97), (162.5, 97), (162.5, 62)]),
                                   ((323, 60, 337, 94), [(337, 59), (337, 93), (322, 93), (322, 59)])):
        part = a[y0 - 4:y1 + 4, x0 - 4:x1 + 4, :3]
        grey = cv2.cvtColor(part, cv2.COLOR_RGB2GRAY)
        around = cv2.morphologyEx(grey, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(int)
        mask = np.zeros(a.shape[:2], bool)
        mask[y0:y1, x0:x1] = (around - grey.astype(int) > 18)[4:-4, 4:-4]
        heal(a, mask)
        height = quad[0][0] - quad[3][0]
        write(a, quad, (35, height), [(ENGLISH["wake"], 17.5, height / 2, 18, HAND, 33)], (4, 6, 14), gain=1.35)
    save(a, "bg1702")


def vacant_lot():
    a = orig("bg1712")
    face = polygon(a, box(337, 154, 375, 180))
    white = percent(a, polygon(a, box(340, 177, 372, 184)), 20, 80)
    paint(a, face, white, 5, 2)
    items = [(text, 20, at, size, PRINT, 37) for text, at, size in zip(ENGLISH["keep"], (7.5, 21), (15, 16))]
    write(a, box(336, 154, 376, 182), (40, 28), items, (188, 92, 42), gain=1.35)
    save(a, "bg1712")


# ---------------------------------------------------------------- lamp, graffiti, book
def lamp(name):
    a = orig(name)
    face = polygon(a, [(179, 56.5), (270, 11), (301, -3), (302, 38.5), (179, 96)])
    rgb = a[..., :3].astype(int)
    bright = (rgb.sum(2) > np.percentile(rgb[face].sum(1), 86)) & face
    letters = percent(a, bright, 50, 95)
    smooth(a, face, (0, 70), sigma=2.0)
    quad = [(178, 57), (301, -2), (303, 40), (178, 97)]
    c = cover(a, quad, canvas((135, 41), [(ENGLISH["lamp"], 67, 21, 25, PRINT, 122)]))
    ink(a, np.roll(np.roll(c, 2, 0), 1, 1), (14, 6, 8), strength=0.75)
    ink(a, c, letters, gain=1.25)
    save(a, name)


def graffiti():
    a = orig("tex4808")
    rgb = a[..., :3].astype(int)
    area = polygon(a, box(2, 55, 106, 232))
    chalk = (rgb[..., 0] - rgb[..., 1] > 30) & (rgb[..., 0] > 55) & area
    # whole strokes only: the wall's red speckle is left
    count, labels, stats, _ = cv2.connectedComponentsWithStats(chalk.astype(np.uint8))
    strokes = np.isin(labels, [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= 7])
    colour = percent(a, strokes, 55, 100)
    # the first character's thinner, darker strokes, traced
    traced = np.zeros(a.shape[:2], np.uint8)
    for line in (((57, 84), (68, 83), (82, 78), (95, 74)), ((82, 73), (74, 95), (60, 122), (46, 139)),
                 ((73, 98), (77, 108), (83, 114)), ((74, 101), (86, 106), (97, 103), (99, 108), (90, 115), (80, 116)),
                 ((29, 212), (32, 219), (38, 222))):
        cv2.polylines(traced, [np.int32(line)], False, 1, 7)
    # filled from a despeckled copy, so that the red speckle does not smear into the strokes' places
    gone = cv2.dilate((strokes | traced.astype(bool)).astype(np.uint8), np.ones((3, 3), np.uint8))
    clean = cv2.inpaint(cv2.medianBlur(a[..., :3].copy(), 7), gone * 255, 4, cv2.INPAINT_TELEA)
    grain = noise(int(gone.sum()), 2.0, 9)
    a[..., :3][gone > 0] = np.clip(clean[gone > 0] + grain, 0, 255).astype(np.uint8)
    lines = [(text, x, y, size, HAND, 100) for text, x, y, size in zip(
        ENGLISH["graffiti"], (55, 53, 55, 52), (28, 66, 108, 150), (32, 30, 37, 42))]
    turn = cv2.getRotationMatrix2D((55, 90), 4, 1)
    quad = [tuple(turn @ (x, y, 1) + (0, 55)) for x, y in ((0, 0), (110, 0), (110, 180), (0, 180))]
    write(a, quad, (110, 180), lines, np.clip(colour * 1.25, 0, 255), gain=1.35)
    save(a, "tex4808")


def book():
    a = orig("tex4809")
    face = polygon(a, [(90.5, 130), (121.5, 137.5), (93, 192.5), (58, 180)])
    smooth(a, face, (50, 100), sigma=3)
    # read from the lower left to the upper right, between the two rules
    items = [(text, 32, at, 15.5, PRINT, 58) for text, at in zip(ENGLISH["book"], (10.5, 27.5))]
    write(a, [(55.5, 180), (89, 129), (123, 137.5), (93.5, 193)], (64, 37), items, (14, 16, 22), gain=1.3)
    save(a, "tex4809")


# ---------------------------------------------------------------- the haiku, one column a texture
def turned(string, points, track=0.6):
    """L picture of a line of brush lettering, reading downwards; drawn at 4 S."""
    face = kit.ImageFont.truetype(str(kit.ROOT / "fonts" / HAND), points * S)
    steps = [face.getlength(c) + track * S for c in string]
    big = Image.new("L", (int(sum(steps)) + 4 * S, points * S * 2), 0)
    draw, at = ImageDraw.Draw(big), 2 * S
    for char, step in zip(string, steps):
        draw.text((at, round(points * S * 1.3)), char, 255, face, "ls")
        at += step
    big = big.crop(big.getbbox())
    big = big.resize((round(big.width / S), round(big.height / S)), Image.LANCZOS)
    return big.rotate(-90, expand=True)


def haiku():
    pictures = {name: orig(name) for name in HAIKU}
    rooms = {}
    for name, a in pictures.items():
        ys, xs = np.nonzero(a[..., 3] > 40)
        rooms[name] = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)

    def fits(points):
        for name, string in HAIKU.items():
            word = turned(string, points)
            x0, y0, x1, y1 = rooms[name]
            if word.width + 2 > x1 - x0 or word.height + 2 > y1 - y0:
                return False
        return True

    points = next(p for p in range(30, 11, -1) if fits(p))
    for name, a in pictures.items():
        x0, y0, x1, y1 = rooms[name]
        solid = a[..., 3] > 200
        fill = np.median(a[..., :3][solid], axis=0).astype(np.uint8)
        word = turned(HAIKU[name], points)
        mask = Image.new("L", (a.shape[1], a.shape[0]), 0)
        mask.paste(word, ((x0 + x1 - word.width) // 2, (y0 + y1 - word.height) // 2))
        out = Image.new("RGBA", mask.size, (0, 0, 0, 0))
        rim = kit.grown(mask, 1).point(lambda v: v * 3 // 8)
        kit.blend(out, (118, 112, 108), rim)
        kit.blend(out, tuple(int(v) for v in fill), mask.point(lambda v: min(255, v * 5 // 4)))
        kit.save(out, "places", name)
    print(f"haiku at {points} pt")


# ---------------------------------------------------------------- the exorcist's title card
def brush(string, points):
    """L picture of brush lettering at picture size, cut to its ink sideways; the baseline stands at points * 1.2."""
    face = kit.ImageFont.truetype(str(kit.ROOT / "fonts" / HAND), points * S)
    big = Image.new("L", (int(face.getlength(string)) + points * S, points * S * 8 // 5), 0)
    ImageDraw.Draw(big).text((points * S // 2, points * S * 6 // 5), string, 255, face, "ls")
    left, _, right, _ = big.getbbox()
    big = big.crop((left, 0, right, big.height))
    return big.resize((max(1, round(big.width / S)), round(big.height / S)), Image.LANCZOS)


def cards(table, margin):
    """One brush size and one baseline for the cards of a row."""
    pictures = {name: orig(name) for name in table}
    height = min(a.shape[0] for a in pictures.values())

    def fits(points):
        for name, (string, _) in table.items():
            word = brush(string, points)
            _, top, _, bottom = word.getbbox()
            if word.width > pictures[name].shape[1] - 2 * margin or bottom - top > height - 2 * margin:
                return False
        return True

    points = next(p for p in range(120, 20, -1) if fits(p))
    words = {name: brush(string, points) for name, (string, _) in table.items()}
    top = min(w.getbbox()[1] for w in words.values())
    bottom = max(w.getbbox()[3] for w in words.values())
    for name, (string, side) in table.items():
        h, w = pictures[name].shape[:2]
        word = words[name]
        x = {"left": margin, "center": (w - word.width) // 2, "right": w - margin - word.width}[side]
        mask = Image.new("L", (w, h), 0)
        mask.paste(word, (x, (h - (bottom - top)) // 2 - top))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        kit.blend(out, (0, 0, 0), mask.point(lambda v: min(255, v * 6 // 5)))
        kit.save(out, "places", name)
    print(f"{'|'.join(s for s, _ in table.values())} at {points} pt")


JOBS = {
    **{n: (lambda n=n: hospital(n)) for n in HOSPITAL},
    **{n: (lambda n=n: school(n)) for n in ("bg1312", "bg1313", "bg1343")},
    **{n: (lambda n=n: ward(n)) for n in WARD},
    **{n: (lambda n=n: bus_stop(n)) for n in ("bg1500", "bg1501")},
    **{n: (lambda n=n: tag(n)) for n in ("bg1304", "bg1305")},
    **{n: (lambda n=n: gate(n)) for n in ("bg1332", "bg1333")},
    **{n: (lambda n=n: lamp(n)) for n in ("tex4801", "tex4802")},
    "bg1711": lambda: board("bg1711"), "bg4312": door, "bg1702": funeral, "bg1712": vacant_lot,
    "tex4808": graffiti, "tex4809": book, "haiku": haiku,
    "exorcist": lambda: cards(EXORCIST, 2), "name": lambda: cards(NAME, 2),
}

if __name__ == "__main__":
    for job in sys.argv[1:] or JOBS:
        JOBS[job]()
    print(f"{len(sys.argv[1:] or JOBS)} jobs")
