"""Draw the banners: Deduction Logic headlines (tex51xx-58xx), case-file title strips, chapter ends (tex0010-0017),
chapter select plates (selecter0-7), rank sprites (tex0008, selecterc), courage numerals, verdict seals and logic UI.

    python -X utf8 tools/gfx_banners.py

Wording: the DS patch's tools/gfx_banners.py and script/selecter.json. tex5106 has no text."""
import json

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import gfx
import gfxkit as kit

WHITE, BLACK = (255, 255, 255), (0, 0, 0)

HEADLINES = {
    "tex5103": "The Mail's Credibility", "tex5104": "The Truth of the Accusation", "tex5105": "Things Girls Like",
    "tex5107": "The Truth of the Accusation", "tex5108": "Examining Nao Hayashi's Story",
    "tex5109": "Miyuki Kawahara's True Aim", "tex5302": "What to Do with the Paper",
    "tex5303": "The Case and the Blood", "tex5304": "The Case and Kokkuri-san",
    "tex5305": "The Investigation from Here", "tex5306": "The Crucial Question", "tex5402": "What to Ask Domyoji",
    "tex5403": "The Existence of Oni", "tex5404": "Which Way to Go?", "tex5405": "Profiling the Culprit",
    "tex5406": "Traces on the Evidence", "tex5407": "What Feels Wrong", "tex5408": "Is the Mother the Culprit?",
    "tex5409": "The Motive for the Kidnapping", "tex5410": "The Secret of the Pomegranate",
    "tex5503": "The Case 40 Years Ago", "tex5504": "Find the Science Room", "tex5505": "The Truth About the Two",
    "tex5506": "Find a Way Out!", "tex5507": "Who Is the Culprit?", "tex5508": "What Is the Motive?",
    "tex5509": "Find a Way Out! II", "tex5510": "About Mr. Kosugi", "tex5511": "Find That Way Out!",
    "tex5602": "The Nature of the Haunting", "tex5703": "Ms. Kyoko's Attitude", "tex5704": "The Rules of Satoru-kun",
    "tex5705": "This Phone Number Is...", "tex5706": "Taino's Motive", "tex5707": "Atsuko's Missing Hour",
    "tex5708": "The Secret of the Handout", "tex5709": "Whose Phone Number?", "tex5710": "Whose Gaze Is It?",
    "tex5803": "The Prank Graffiti", "tex5804": "A Baffling Event", "tex5805": "Clues in the Autopsy Report",
    "tex5806": "The Old Newspaper Article", "tex5807": "Where the Arm Went", "tex5808": "Clues in the Clipping",
    "tex5809": "Clues in Takada's Story", "tex5811": "The Old Article and Hisako", "tex5812": "What Is on the List",
}
SIGNED = ("tex5102", "Who Is the Culprit!?", "From Detective Tokonatsu")

PHRASE = "Unofficial Metropolitan Police Case File"
# name: the parts of one line (two parts stand a wide gap apart)
STRIPS = {
    "tex5100_v0": (PHRASE, "Ta-4"), "tex5100_v1": (PHRASE, "Ta-4"),
    "tex5101_v0": ('"Chain Mail"',), "tex5101_v1": ('"Chain Mail"',),
    "tex5300": (PHRASE, "Ka-23"), "tex5301": ('"Kokkuri-san"',),
    "tex5400": (PHRASE, "A-11"), "tex5401": ('"Oni"',),
    "tex5500": (PHRASE, "Unregistered"), "tex5501": ("Subject Yuuka Mamiya",), "tex5502": ('"Spirited Away"',),
    "tex5600": (PHRASE, "Na-13"), "tex5601": ('"The Nameless Station"',),
    "tex5700": (PHRASE, "Unregistered"), "tex5701": ('"Satoru-kun"',), "tex5702": ("Subject Suimei Kirisaki",),
    "tex5800": (PHRASE, "Unregistered"), "tex5801": ('"Kashima Reiko"',), "tex5802": ("Subject Hitomi Shikibu",),
}
CLASSES = ["S", "A", "B", "C", "D", "\u2013"]


def titles():
    """The eight chapter titles of script/selecter.json, in the plates' order."""
    lines = json.loads((gfx.ROOT / "script/selecter.json").read_text(encoding="utf-8"))
    return [e["en"] for e in lines if e["box"] == "chapter_title"][1:]  # the first is the prologue


def blank(size, colour=(0, 0, 0, 0)):
    return Image.new("RGBA", size, colour)


def gradient(picture, mask, top, bottom):
    """Fill the letters of mask with a vertical gradient over their own height."""
    box = mask.getbbox()
    t = np.clip((np.arange(picture.height) - box[1]) / max(1, box[3] - box[1] - 1), 0, 1)[:, None]
    rows = np.array(top) * (1 - t) + np.array(bottom) * t
    a = np.zeros((picture.height, picture.width, 4), np.uint8)
    a[..., :3] = np.round(rows)[:, None, :]
    a[..., 3] = np.array(mask)
    picture.alpha_composite(Image.fromarray(a))


def headline_ground(name):
    """The original without its lettering: everything above the black bar is one (nearly) see-through colour."""
    a = np.array(kit.open_art(name))
    colours, counts = np.unique(a[:36].reshape(-1, 4), axis=0, return_counts=True)
    a[:36] = colours[counts.argmax()]
    return Image.fromarray(a)


def headline(picture, string, box, size):
    if picture.getpixel((0, 0))[3] == 0:  # the outlined kind
        mask = kit.mask_of(string, picture.size, box, size=size, align="right", squeeze=0.86)
        kit.blend(picture, (10, 9, 9), kit.grown(mask, 2))
        kit.blend(picture, (62, 59, 59), kit.grown(mask, 1))
    else:  # the 4bpp kind: white with a soft grey shadow
        mask = kit.mask_of(string, picture.size, box, size=size, align="right", squeeze=0.86)
        soft = ImageChops.offset(mask, 1, 1).filter(ImageFilter.GaussianBlur(0.6))
        kit.blend(picture, (80, 80, 80), soft)
    gradient(picture, mask, (246, 246, 246), (196, 196, 196))


def headlines():
    for name, string in HEADLINES.items():
        picture = headline_ground(name)
        headline(picture, string, (6, 2, 279, 35), 21)
        kit.save(picture, "banners", name)
    name, main, source = SIGNED
    picture = headline_ground(name)
    headline(picture, main, (6, 1, 279, 22), 20)
    headline(picture, source, (6, 22, 279, 35), 13)
    kit.save(picture, "banners", name)


def strips():
    size, gap = 18, 20
    for name, parts in STRIPS.items():
        before = np.array(kit.open_art(name))
        h, w = before.shape[:2]
        # tex5700 is 432 px wide with 16 px of transparent right padding; the game crops it at u=416 like tex5500/5800
        w_vis = 416 if name == "tex5700" else w
        colours, counts = np.unique(before.reshape(-1, 4), axis=0, return_counts=True)
        ground = tuple(int(v) for v in colours[counts.argmax()])
        wides = [kit.width(p, size=size) for p in parts]
        fit = min(1.0, (w_vis - 8 - gap * (len(parts) - 1)) / sum(wides))
        if fit < 0.86:
            raise ValueError(f"{name}: {parts} does not fit")
        x = (w_vis - sum(wides) * fit - gap * (len(parts) - 1)) / 2
        mask = Image.new("L", (w, h), 0)
        for part, wide in zip(parts, wides):
            box = (round(x), 0, round(x) + int(np.ceil(wide * fit)), min(h, 29))
            mask = ImageChops.lighter(mask, kit.mask_of(part, (w, h), box, size=size, squeeze=0.85))
            x += wide * fit + gap
        if name.endswith("_v1"):  # white with a black drop edge
            picture = blank((w, h))
            edge = ImageChops.lighter(ImageChops.offset(mask, 1, 1), ImageChops.offset(mask, 2, 2))
            kit.blend(picture, BLACK, edge.point(lambda v: 255 if v >= 100 else 0))
        elif ground[3]:  # a see-through white band, the letters cut out of it by a clear ring
            a = np.zeros((h, w, 4), np.uint8)
            a[:] = ground
            ring = np.array(kit.grown(mask, 1)).astype(float) / 255
            a[..., 3] = np.round(ground[3] * (1 - ring))
            picture = Image.fromarray(a)
        else:
            picture = blank((w, h))
            soft = ImageChops.offset(mask, 1, 1).filter(ImageFilter.GaussianBlur(0.7))
            kit.blend(picture, (20, 20, 20), soft.point(lambda v: v // 3))
        kit.blend(picture, (237, 237, 237), mask)
        kit.save(picture, "banners", name)


def chapter_ends():
    size, right, gap = 19, 310, 14
    end = kit.width("End", size=size)
    for i, title in enumerate(titles()):
        picture = blank((320, 64), (0, 0, 0, 255))
        for string, box in ((title, (6, 16, round(right - end - gap), 48)), ("End", (right - 60, 16, right, 48))):
            mask = kit.mask_of(string, picture.size, box, size=size, align="right", squeeze=0.9)
            for colour, grow, blur, strength in (((150, 132, 90), 3, 2.5, 0.8), ((190, 172, 126), 1, 1.0, 0.85)):
                halo = kit.grown(mask, grow).filter(ImageFilter.GaussianBlur(blur))
                kit.blend(picture, colour, halo.point(lambda v: int(v * strength)))
            kit.blend(picture, WHITE, mask)
        kit.save(picture, "banners", f"tex{10 + i:04d}")


def plates():
    """The eight plates share their stone: the lettering goes by taking each pixel from the plates that have none there."""
    art = np.stack([np.array(kit.open_art(f"selecter{i}")) for i in range(8)])
    light = art[..., :3].astype(int).mean(3)
    area = np.zeros(light.shape[1:], bool)
    edge = 75  # left of this: the book. Plate 2's short title starts right of it, so its pixels are clean there
    area[14:49, edge:301] = True
    ink = ((light > 212) | (light < 130)) & area
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    ink = np.stack([cv2.dilate(m.astype(np.uint8), kernel) > 0 for m in ink])
    stone = np.ma.median(np.ma.array(art, mask=np.repeat(ink[..., None], 4, 3)), axis=0)
    none = ink.all(0)
    stone = np.round(stone.filled(0)).astype(np.uint8)
    for i, title in enumerate(titles()):
        a = art[i].copy()
        a[ink[i]] = stone[ink[i]]
        holes = (ink[i] & none).astype(np.uint8)
        a[..., :3] = cv2.inpaint(a[..., :3].copy(), holes, 4, cv2.INPAINT_TELEA)
        a[holes > 0, 3] = 255
        a[:, :edge] = art[2][:, :edge]
        picture = Image.fromarray(a)
        mask = kit.mask_of(title, picture.size, (55, 15, 299, 48), size=19, squeeze=0.9)
        shadow = ImageChops.offset(kit.grown(mask, 1), 2, 2).filter(ImageFilter.GaussianBlur(0.9))
        kit.blend(picture, (12, 10, 8), shadow)
        kit.blend(picture, (45, 40, 34), kit.grown(mask, 1).point(lambda v: int(v * 0.75)))
        kit.blend(picture, WHITE, mask)
        kit.save(picture, "banners", f"selecter{i}")


def class_sprites(picture, drop):
    """The six rank sprites, each inside the area of its Japanese. drop: how far down the sheet they stand."""
    cells = [(5, 52, 118, 93), (5, 101, 118, 141), (5, 148, 118, 189), (5, 196, 118, 237),
             (135, 52, 245, 93), (135, 103, 245, 141)]
    order = [0, 1, 2, 3, 4, 5]
    colours = [((252, 212, 129), (206, 158, 74))] * 4 + [((251, 128, 128), (214, 62, 70)),
                                                        ((236, 240, 255), (150, 168, 204))]
    for letter, cell, i in zip(CLASSES, cells, order):
        x0, y0, x1, y1 = cell[0], cell[1] + drop, cell[2], cell[3] + drop
        glow, rim = colours[i]
        kit.clear(picture, (x0, y0, x1, y1))
        layer = blank((x1 - x0, y1 - y0))
        big, small = 30, 22
        a, b = kit.width(letter, size=big), kit.width("Class", size=small)
        left = (layer.width - a - 7 - b) / 2
        base = layer.height / 2 + kit.cap_height(kit.SERIF, big) / 2
        mask = Image.new("L", layer.size, 0)
        for string, size, x, wide in (("Class", small, left, b), (letter, big, left + b + 7, a)):  # as in the text (D15)
            box = (round(x), 0, round(x + wide) + 1, round(base))
            mask = ImageChops.lighter(mask, kit.mask_of(string, layer.size, box, size=size, valign="bottom",
                                                        align="left", squeeze=0.95))
        halo = kit.grown(mask, 4).filter(ImageFilter.GaussianBlur(2.0))
        kit.blend(layer, glow, halo)
        kit.blend(layer, rim, kit.grown(mask, 1))
        kit.blend(layer, WHITE, mask)
        picture.alpha_composite(layer, (x0, y0))


def result_screen():
    picture = kit.open_art("tex0008")
    a = np.array(picture)
    solid = (a[..., 3] > 0).sum(1)
    line = next(y for y in range(20, 42) if solid[y] > 200)  # the rule under the heading
    kit.clear(picture, (0, 0, 256, line))
    heading, size = "Overall Rating", 20
    box = (8, 1, 176, line)
    mask = kit.mask_of(heading, picture.size, box, size=size)
    cut = np.array(mask)
    left = (box[0] + box[2]) / 2 - kit.width(heading, size=size) / 2 - 1
    at = heading.index("R")
    x0 = left + kit.width(heading[:at + 1], size=size) - kit.width("R", size=size)
    cut[:, :round(x0)] = 0
    cut[:, round(x0 + kit.width("R", size=size)) + 1:] = 0
    red = Image.fromarray(cut)
    edge = kit.grown(mask, 2)
    edge_a = np.array(edge)
    edge_a[line:] = 0
    kit.blend(picture, (12, 8, 8), Image.fromarray(edge_a))
    kit.blend(picture, (246, 246, 246), mask)
    kit.blend(picture, (110, 0, 0), ImageChops.multiply(kit.grown(red, 1), ImageChops.invert(mask)))
    kit.blend(picture, (232, 10, 10), red)
    class_sprites(picture, 0)
    kit.save(picture, "banners", "tex0008")


def rank_sheet():
    picture = kit.open_art("selecterc")
    class_sprites(picture, 16)
    kit.clear(picture, (96, 0, 137, 27))
    patch = Image.new("L", (41 * 4, 27 * 4), 0)
    ImageDraw.Draw(patch).rounded_rectangle((3 * 4, 1 * 4, 39 * 4, 20 * 4), 6 * 4, 255)
    patch = patch.resize((41, 27), Image.LANCZOS)
    mask = Image.new("L", picture.size, 0)
    mask.paste(patch, (96, 0))
    kit.blend(picture, BLACK, ImageChops.offset(mask, 0, 3))
    kit.blend(picture, (252, 205, 120), mask)
    kit.text(picture, "Unread", (100, 1, 134, 20), WHITE, (150, 116, 46), 1, size=12, squeeze=0.85)
    kit.save(picture, "banners", "selecterc")


def numerals():
    a = np.array(kit.open_art("tex0007"))
    a[:24, :192] = a[30, 1]  # the screen's grey between the beads
    picture = Image.fromarray(a)
    for i in range(8):
        cell = Image.new("L", (24, 23), 0)
        mask = kit.mask_of(str(i), cell.size, (0, 0, 24, 23), size=22).rotate(8, Image.BICUBIC, center=(12, 12))
        layer = blank(cell.size)
        kit.blend(layer, (255, 207, 90), kit.grown(mask, 3).point(lambda v: v // 2))
        kit.blend(layer, WHITE, kit.grown(mask, 2))
        kit.blend(layer, (52, 1, 30), mask)
        picture.alpha_composite(layer, (24 * i, 0))
    kit.save(picture, "banners", "tex0007")


def seals():
    for name, word, rim, top, bottom in (("tex0033", "PASS", (207, 207, 147), (192, 184, 78), (166, 122, 34)),
                                         ("tex0034", "FAIL", (232, 180, 222), (122, 72, 108), (44, 14, 38))):
        a = np.array(kit.open_art(name))
        alpha = a[..., 3] > 128
        ys, xs = np.nonzero(alpha[:110, :110])
        cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
        y, x = np.mgrid[:a.shape[0], :a.shape[1]]
        a[(x - cx) ** 2 + (y - cy) ** 2 < 32.5 ** 2] = 0
        picture = Image.fromarray(a)
        box = (round(cx) - 30, round(cy) - 20, round(cx) + 31, round(cy) + 20)
        size = 22
        mask = kit.mask_of(word, picture.size, box, size=size, squeeze=0.9)
        # taller letters, as heavy as the seal's one character
        area = mask.getbbox()
        part = mask.crop(area)
        tall = part.resize((part.width, round(part.height * 1.45)), Image.LANCZOS)
        mask = Image.new("L", picture.size, 0)
        mask.paste(tall, (area[0], round(cy - tall.height / 2)))
        kit.blend(picture, rim, kit.grown(mask, 2))
        gradient(picture, mask, top, bottom)
        kit.save(picture, "banners", name)


def keyword_button():
    picture = kit.open_art("tex0035")
    kit.erase(picture, (9, 8, 53, 35), mask=lambda rgb: rgb.mean(2) > 95, grow=2, radius=4)
    kit.text(picture, "Keyword\nList", (6, 7, 56, 36), (226, 226, 226), (30, 30, 32), 1, size=12, leading=13,
             squeeze=0.9)
    kit.save(picture, "banners", "tex0035")


def logic_header():
    before = np.array(kit.open_art("tex0079"))
    a = np.zeros_like(before)
    rows = np.nonzero(before[:, 3, 3] > 0)[0]
    middle, half = (rows.min() + rows.max()) / 2, (rows.max() - rows.min() + 1) / 2
    for y in rows:
        end = round(188 - half + np.sqrt(max(0.0, half ** 2 - (y - middle) ** 2)))
        a[y, :end] = before[y, 3]
    picture = Image.fromarray(a)
    kit.text(picture, "Deduction Logic", (6, 4, 182, 44), (240, 240, 240), BLACK, 2, size=25, squeeze=0.9,
             shadow=(BLACK, 2, 2))
    kit.save(picture, "banners", "tex0079")


def main():
    headlines()
    strips()
    chapter_ends()
    plates()
    result_screen()
    rank_sheet()
    numerals()
    seals()
    keyword_button()
    logic_header()
    print("banners drawn")


if __name__ == "__main__":
    main()
