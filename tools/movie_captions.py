"""movie_captions.py: op01.pmf and tokuhou.pmf with their captions in English (a library, run by movies.py).

gfx/captions.tsv has one row per stretch of frames with a caption: the box of the Japanese letters and options. The
letters themselves are found in each frame inside that box (near white, or different from a frame without them), taken
out with the pictures of nearby frames (movie_draw.rebuilt) and the English is set in the box, in the letters' own colour.

kind: (none) a word that flashes by; disclaimer, spread (the two phrases that come and go letter by letter), tokuhou (the
title that flies in on black), death (the red character), behind, dark (dark letters), grey (grey letters over the fire),
sequel (white letters over the eye), sub (a subtitle under writing that stays in the footage).
options: thr chroma grow diff change ref fill (frames without the letters) stripes (the trailer's line pattern) vert rot
edge; plate (replace this whole rectangle), area (where the letters are looked for), ink (their Y,U,V), echo (up to this
frame the word also stands huge and faint behind)."""
import cv2
import numpy as np

import movie_draw as draw
import pmf

MOVIES = ("op01", "tokuhou")
TSV = draw.ROOT / "gfx/captions.tsv"
TUNE = None
FONT = "OldStandard-Bold.ttf"
SERIF = (FONT,)                 # movies.py hashes the fonts named in tuples
W, H = draw.W, draw.H
BLACK = np.array([draw.BLACK, 128, 128], np.float32)
FAR = 12                        # frames looked at before and after for the picture behind the letters
# op01's two phrases: (column of the Japanese, frame) where a letter comes and goes
COME = ((47, 503), (125, 517), (170, 528), (210, 542), (242, 546), (290, 553), (360, 574), (380, 588), (437, 598))
GO = ((47, 556), (120, 574), (200, 590), (245, 606), (320, 626), (372, 633), (437, 643))


def box_of(text):
    return np.array([float(v) for v in text.split(",")])


class Row:
    def __init__(self, cells):
        self.movie, first, last, self.jp, self.en, box, opts = cells
        self.first, self.last = int(first), int(last)
        a, _, b = box.partition(">")
        self.box = None if a == "auto" else (box_of(a), box_of(b or a))
        self.opt = dict(o.split("=") for o in opts.split() if o != "-")
        self.kind = self.opt.get("kind", "")
        self.refs = [int(v) for v in self.opt.get("ref", "").split(",") if v]

    def at(self, n):
        a, b = self.box
        t = (n - self.first) / max(1, self.last - self.first)
        return a + (b - a) * t

    def num(self, key, default):
        return float(self.opt.get(key, default))


def table(name):
    return [r for r in map(Row, draw.rows(TSV, 7)) if r.movie == name]


def wanted(name, a, b):
    return any(r.first < b and r.last >= a for r in table(name))


# ---- letters

def lettering(text, box, rot=0.0, maxw=472, lines_h=0.8, grow_w=1.2):
    """The English as a mask of the screen (0..1), fitted to the box of the Japanese. rot turns it (degrees, clockwise)."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    cut = x0 <= 2 or x1 >= W - 2
    if rot:
        length, thick = max(bw, bh), min(bw, bh)
        if abs(rot - 90) > 1:           # slanted: the box holds the whole slope
            length, thick = float(np.hypot(bw, bh)) * 0.9, min(bw, bh) * 0.45
        limit = min(length * 1.15, (H - 8) if abs(rot - 90) <= 1 else (H - 50) / abs(np.sin(np.radians(rot))))
        cap = thick * 0.72
    else:
        limit = maxw if cut else min(maxw, max(bw * grow_w, min(maxw, 150)))
        cap = None
    lines = text.split("|")
    if cap is None:
        cap = bh * lines_h if len(lines) == 1 else min(bh * 0.8, max(bh / len(lines) * 0.95, min(bh * 0.6, 40)))
    cap = min(cap, 80)
    size = max(9, int(round(cap / 0.7)))
    while True:
        font = draw.font(FONT, size)
        widest = max(font.getlength(t) for t in lines) / draw.SS
        if widest * 0.78 <= limit or size <= 9:
            break
        size -= 1
    xscale = min(1.0, limit / widest)
    masks = [draw.Style(FONT, size, xscale=xscale) for _ in lines]
    pitch = size * 1.02
    width, height = widest * xscale, pitch * len(lines)
    big = np.zeros((int(height + size) * 4, int(width + size) * 4), np.uint8)
    bh4, bw4 = big.shape
    for i, (t, style) in enumerate(zip(lines, masks)):
        left = (bw4 / 4 - style.width(t)) / 2
        base = (bh4 / 4 - height) / 2 + i * pitch + pitch * 0.5 + style.cap * 0.5
        part = style.text(t, left, base, (bh4 // 4 + 1, bw4 // 4 + 1))[:bh4 * 2, :bw4 * 2]
        part = cv2.resize(part, (part.shape[1] // 2, part.shape[0] // 2), interpolation=cv2.INTER_AREA)
        big[:part.shape[0], :part.shape[1]] = np.maximum(big[:part.shape[0], :part.shape[1]], part)
    c, s = np.cos(np.radians(rot)), np.sin(np.radians(rot))
    tw, th = abs(c) * width + abs(s) * cap * 1.3 * len(lines), abs(s) * width + abs(c) * height
    cx = np.clip((x0 + x1) / 2, 4 + tw / 2, max(4 + tw / 2, W - 4 - tw / 2))
    cy = np.clip((y0 + y1) / 2, 2 + th / 2, max(2 + th / 2, H - 2 - th / 2))
    m = np.float32([[c, -s, 0], [s, c, 0]])
    m[:, 2] = np.array([cx * 4, cy * 4]) - m[:, :2] @ np.array([bw4 / 2, bh4 / 2])
    screen = cv2.warpAffine(big, m, (W * 4, H * 4), flags=cv2.INTER_LINEAR)
    return cv2.resize(screen, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def paint(yuv, ink, colour, shade=None):
    """yuv with the letters in a colour, over an optional dark edge."""
    out = yuv
    if shade is not None:
        out = out * (1 - shade[..., None]) + BLACK * shade[..., None]
    return out * (1 - ink[..., None]) + np.asarray(colour, np.float32) * ink[..., None]


def stripes(ink, depth=0.45, pitch=4):
    out = ink.copy()
    out[::pitch] *= 1 - depth
    out[1::pitch] *= 1 - depth * 0.4
    return out


def region(box, pad=5):
    m = np.zeros((H, W), bool)
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    m[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad] = True
    return m


def chroma(yuv):
    return np.abs(yuv[..., 1] - 128) + np.abs(yuv[..., 2] - 128)


def clone(yuv, sources, mask):
    """The masked pixels from a frame of the same still shot: moved to fit best around them, and brought to this frame's
    light by the difference around the mask. sources: [(yuv, its own letters)]."""
    ring = (cv2.dilate(mask.astype(np.uint8), draw.ellipse(31)) > 0) & ~mask
    best = None
    for src, bad in sources:
        for dy in range(-6, 7, 2):
            for dx in range(-8, 9, 2):
                m = np.float32([[1, 0, dx], [0, 1, dy]])
                moved = cv2.warpAffine(src, m, (W, H), borderMode=cv2.BORDER_REPLICATE)
                off = yuv[..., 0][ring] - moved[..., 0][ring]
                cost = float(np.abs(off - np.median(off)).mean()) if ring.any() else abs(dx) + abs(dy)
                lost = cv2.warpAffine(bad.astype(np.uint8), m, (W, H)) > 0
                cost += 200 * float(lost[mask].mean())
                if best is None or cost < best[0]:
                    best = cost, moved
    moved = best[1]
    known = (~mask).astype(np.float32)
    off = (yuv - moved) * known[..., None]
    light = None
    for sigma in (40, 9):           # the near surroundings count, the far ones fill the middle of large letters
        weight = cv2.GaussianBlur(known, (0, 0), sigma)
        near = cv2.GaussianBlur(off, (0, 0), sigma) / np.maximum(weight, 1e-4)[..., None]
        if light is None:
            light = near
        else:
            t = np.clip(weight * 3, 0, 1)[..., None]
            light = light * (1 - t) + near * t
    soft = draw.soften(mask, 2)[..., None]
    return yuv * (1 - soft) + (moved + light) * soft


def subtitle(frame, text):
    style = draw.Style(FONT, 17)
    xscale = min(1.0, 460 / style.width(text))
    style = draw.Style(FONT, 17, xscale=xscale)
    ink = draw.shrink(style.text(text, (W - style.width(text)) / 2, 260))
    draw.letter(frame, ink, draw.edge(ink, soft=0.8, strength=1.0, grow=2))


# ---- the movie

class Painter:
    def __init__(self, name, movie):
        self.movie, self.rows = movie, table(name)
        self.frames, self.masks, self.autos = {}, {}, {}
        self.spread = None

    def load(self, a, b):
        a, b = max(0, a), min(len(pmf.contents(self.movie)[1]), b)
        if any(n not in self.frames for n in range(a, b)):
            for n, f in zip(range(a, b), pmf.decode(self.movie, a, b)):
                self.frames[n] = f.copy()

    def yuv(self, n):
        self.load(n, n + 1)
        return draw.to_yuv(self.frames[n])

    def auto_box(self, row):
        """The box of a white word in the middle of a darker picture (the flood of legend names)."""
        if row not in self.autos:
            y = self.yuv(row.first)[..., 0]
            m = ((y > 205) & region((0, 95, W, 170), 0)).astype(np.uint8)
            n, lab, stats, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((5, 9), np.uint8)))
            keep = [s for s in stats[1:] if s[4] > 120 and abs(s[1] + s[3] / 2 - 132) < 22]
            core = np.zeros_like(m)
            for x, y0, w, h, _ in keep:
                core[y0:y0 + h, x:x + w] |= m[y0:y0 + h, x:x + w]
            ys, xs = np.nonzero(core)
            self.autos[row] = np.array([xs.min(), ys.min(), xs.max() + 1, ys.max() + 1], float)
        return self.autos[row]

    def box(self, row, n):
        return self.auto_box(row) if row.box is None else row.at(n)

    def letters(self, row, n):
        """The Japanese letters of a row in frame n: (mask to take out, their solid middle)."""
        if (row, n) in self.masks:
            return self.masks[row, n]
        yuv, box = self.yuv(n), self.box(row, n)
        y, auto = yuv[..., 0], row.box is None
        # the flood of names: every white pixel of the middle band is a letter
        area = region((0, 100, W, 170), 0) if auto else region(box, 8)
        if "area" in row.opt:           # the Japanese is larger than the box the English goes in
            area = region(box_of(row.opt["area"]), 0)
        refs = [self.yuv(r) for r in row.refs]
        if row.kind == "grey":          # grey and teal letters over the fire
            v = yuv[..., 2]
            core = area & (((chroma(yuv) < 24) & (y > 45) & (y < 212)) | ((v < 118) & (y < 190)))
            core = cv2.morphologyEx(core.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
        elif row.kind == "dark":        # dark letters on a white flash
            core = area & (y < 130)
        elif row.kind == "death":
            ref = refs[0]
            core = area & ((yuv[..., 2] - ref[..., 2] > 12) | (ref[..., 0] - y > 30)) & (yuv[..., 2] > 134)
        elif row.kind == "behind":
            ref = refs[0]
            core = area & (np.abs(y - ref[..., 0]) > 20)
        elif "change" in row.opt:     # white and pale blue letters: whatever differs from the picture without them
            core = area & (np.minimum.reduce([np.abs(yuv - o).sum(axis=2) for o in refs]) > row.num("change", 30))
            core = cv2.morphologyEx(core.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
        else:
            core = area & (y > row.num("thr", 195)) & (chroma(yuv) < row.num("chroma", 32))
            if "diff" in row.opt:
                others = refs or [self.yuv(row.first - 1), self.yuv(row.last + 1)]
                core = area & (chroma(yuv) < row.num("chroma", 45)) & (y > row.num("thr", 90))
                core &= y - np.minimum.reduce([o[..., 0] for o in others]) > row.num("diff", 14)
        # the letters' soft halo reaches further out the larger they are
        grow = int(max(row.num("grow", 0), 3 if row.kind == "sequel" else min(8, 3 + (box[3] - box[1]) / 30)))
        if row.kind in ("behind", "death", "grey"):
            grow = 3
        out = cv2.dilate(core.astype(np.uint8), draw.ellipse(2 * grow + 1)) > 0
        if "plate" in row.opt:          # letters too faint or too large to pick out: the whole rectangle is replaced
            out = region(box_of(row.opt["plate"]), 0)
        self.masks[row, n] = out, core
        return out, core

    def mask_of(self, n, rows):
        m = np.zeros((H, W), bool)
        for r in rows:
            if r.first <= n <= r.last:
                m |= self.letters(r, n)[0]
        return m

    def clean(self, n, yuv, mask, rows):
        """yuv with the masked letters replaced by what is behind them."""
        if not mask.any():
            return yuv
        near = set()
        for r in rows:
            near |= {r.first - 1, r.first - 3, r.last + 1, r.last + 3, *r.refs}
        shifts = [(dx, dy) for dx in (-6, -3, 0, 3, 6) for dy in (-3, 0, 3)]
        total = len(pmf.contents(self.movie)[1])
        sources = [(self.yuv(s), self.mask_of(s, self.flashes), shifts) for s in sorted(near) if 0 <= s < total]
        return draw.rebuilt(yuv, mask.astype(np.uint8), sources)

    @property
    def flashes(self):
        return [r for r in self.rows if r.kind not in ("sub", "disclaimer", "spread", "tokuhou")]

    def draw_flashes(self, n, yuv, rows):
        """(new picture, where it differs)."""
        inks, masks = [], np.zeros((H, W), bool)
        for r in rows:
            mask, core = self.letters(r, n)
            masks |= mask
            inks.append((r, core))
        stills = sorted({int(v) for r in rows for v in r.opt.get("fill", "").split(",") if v})
        plated = any("plate" in r.opt for r in rows)
        if not stills and not plated and masks.mean() > 0.09:      # a huge word: one whole picture behind it looks better than patches
            stills = sorted({f for r in rows for f in (r.first - 1, r.last + 1, r.first - 3, r.last + 3)})
        if not stills and plated:     # a dark, blurred picture: a smooth fill
            small = cv2.resize(yuv.clip(0, 255).astype(np.uint8), (60, 34), interpolation=cv2.INTER_AREA)
            hole = cv2.resize(masks.astype(np.float32), (60, 34), interpolation=cv2.INTER_AREA) > 0
            fill = cv2.inpaint(small, hole.astype(np.uint8), 6, cv2.INPAINT_TELEA)
            fill = cv2.GaussianBlur(cv2.resize(fill, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32), (0, 0), 9)
            soft = draw.soften(masks, 12)[..., None]
            out = yuv * (1 - soft) + fill * soft
            masks = cv2.dilate(masks.astype(np.uint8), draw.ellipse(25)) > 0
        elif "mosaic" in rows[0].opt:   # one still shot under all these frames: each pixel from one that leaves it free
            out = yuv.copy()
            left = masks.copy()
            for s in (int(v) for v in rows[0].opt["mosaic"].split(",")):
                free = left & ~self.mask_of(s, self.flashes)
                clear = self.yuv(s) + np.median(yuv[~masks] - self.yuv(s)[~masks], axis=0)
                soft = draw.soften(free, 2)[..., None] * masks[..., None]
                out = out * (1 - soft) + clear * soft
                left &= ~free
            if left.any():
                out = cv2.inpaint(out.clip(0, 255).astype(np.uint8), left.astype(np.uint8), 5,
                                  cv2.INPAINT_TELEA).astype(np.float32)
            masks = cv2.dilate(masks.astype(np.uint8), draw.ellipse(5)) > 0
        elif rows[0].box is None or rows[0].kind == "grey":
            # one name every two frames over a slow, soft picture: no near frame is free of letters, and a plain fill
            # from around the strokes looks calmer than patches of other frames
            out = cv2.inpaint(yuv.clip(0, 255).astype(np.uint8), masks.astype(np.uint8), 5,
                              cv2.INPAINT_TELEA).astype(np.float32)
        elif rows[0].kind == "death":   # a still shot behind: the clean picture, brought to this frame's light as a whole
            clear = self.yuv(stills[0])
            keep = region((0, 0, W, H), 0)
            for r, core in inks:
                keep &= cv2.dilate(core.astype(np.uint8), draw.ellipse(21)) == 0
            clear = clear + np.median(yuv[keep] - clear[keep], axis=0)
            soft = draw.soften(masks, 8)[..., None]
            out = yuv * (1 - soft) + clear * soft
            masks = cv2.dilate(masks.astype(np.uint8), draw.ellipse(17)) > 0
        elif stills and masks.any():
            out = clone(yuv, [(self.yuv(s), self.mask_of(s, self.flashes)) for s in stills], masks)
            masks = cv2.dilate(masks.astype(np.uint8), draw.ellipse(5)) > 0
        else:
            out = self.clean(n, yuv, masks, rows)
        touched = masks.copy()
        for r, core in inks:
            box = self.box(r, n)
            solid = cv2.erode(core.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            pick = solid if solid.sum() > 30 else core
            if pick.sum() < 12 and "ink" not in r.opt:         # the letters are not there yet, or gone
                continue
            colour = np.median(yuv[pick], axis=0) if pick.any() else np.array([128, 128, 128], np.float32)
            if r.kind in ("", "sequel") and "diff" not in r.opt and "ink" not in r.opt:
                colour = np.array([np.percentile(yuv[pick][:, 0], 80), colour[1], colour[2]])
            if r.kind == "death":
                colour = np.array([max(colour[0], 45), min(colour[1], 118), max(colour[2], 190)])
            vert = 90.0 if "vert" in r.opt else r.num("rot", 0)
            ink = lettering(r.en, box, vert, lines_h=0.72 if r.box is None else 0.8,
                            maxw=170 if r.kind == "behind" else 472, grow_w=1.6 if r.box is None else 1.2)
            soft = 0.45 + min(box[3] - box[1], box[2] - box[0]) / 260
            ink = np.clip(cv2.GaussianBlur(ink, (0, 0), soft) * 1.15, 0, 1)
            if "stripes" in r.opt:
                ink = stripes(ink)
            shade = None
            if "ink" in r.opt:
                colour = box_of(r.opt["ink"]).astype(np.float32)
            if r.kind == "behind":      # behind the girl and her phone: not over what is dark without the letters
                ink = ink * np.clip((cv2.GaussianBlur(self.yuv(r.refs[0])[..., 0], (0, 0), 1) - 50) / 40, 0, 1)
            if n <= r.num("echo", -1):      # the second, huge and faint character behind: the word once more
                big = lettering(r.en, np.array([0, 40, W, 240], float))
                out = paint(out, cv2.GaussianBlur(big, (0, 0), 2) * 0.3, colour)
                touched |= big > 0
                touched = cv2.dilate(touched.astype(np.uint8), draw.ellipse(11)) > 0
            if r.kind == "death":
                ink = ink * 0.9
            elif r.kind == "grey":
                ink, shade = ink * 0.9, draw.edge(ink, soft=1.0, strength=0.55, grow=1)
            elif r.kind == "dark":
                pass
            elif "edge" in r.opt or r.kind == "sequel":
                shade = draw.edge(ink, soft=1.2, strength=0.6, grow=1)
            else:                       # the glow of the original letters, and a faint shadow to read them on white
                glow = cv2.GaussianBlur(cv2.dilate(ink, np.ones((3, 3), np.uint8)), (0, 0), 2.0)
                under = float(np.median(out[..., 0][masks]))
                if under > 165:
                    shade = np.clip(glow * min(0.42, (under - 165) / 110), 0, 1)
                else:
                    out = paint(out, glow * 0.22, colour)
                    touched |= glow * 0.22 > 0.01
            out = paint(out, ink, colour, shade)
            touched |= (ink > 0.004) | (shade is not None and shade > 0.004)
        return out, touched

    # -- the disclaimer

    def disclaimer(self, n, yuv, row):
        box = row.at(n)
        area = region(box, 6)
        level = np.percentile(yuv[..., 0][area], 99.3)
        alpha = float(np.clip((level - draw.BLACK) / (235 - draw.BLACK), 0, 1))
        if alpha < 0.004:
            return yuv, np.zeros((H, W), bool)
        old = cv2.dilate((area & (yuv[..., 0] > draw.BLACK + 2)).astype(np.uint8), draw.ellipse(5)) > 0
        out = yuv.copy()
        out[old] = BLACK
        lines = row.en.split("|")
        size = 19
        while max(draw.Style(FONT, size).width(t) for t in lines) > W - 2 * box[0] + 4:
            size -= 1
        style = draw.Style(FONT, size)
        ink = np.zeros((H, W), np.float32)
        for i, t in enumerate(lines):
            ink = np.maximum(ink, draw.shrink(style.text(t, box[0], 114 + i * 30)))
        out = paint(out, ink * alpha, (235, 128, 128))
        return out, old | (ink > 0.004)

    # -- the two phrases that come and go

    def template(self):
        """What the Japanese of the spread caption covers, its solid white and red pixels, and their full colours."""
        if self.spread is None:
            row = next(r for r in self.rows if r.kind == "spread")
            area = region(row.box[0], 3)
            white, red = np.zeros((H, W), bool), np.zeros((H, W), bool)
            for f in (556, 565, 575, 590, 605, 622):
                yuv = self.yuv(f)
                white |= area & (yuv[..., 0] > 135) & (chroma(yuv) < 28)
                red |= area & (yuv[..., 2] > 165)
            full = self.yuv(532)
            white |= region((row.box[0][0], row.box[0][1], 176, row.box[0][3]), 0) & (full[..., 0] > 205)
            ref = self.yuv(575)
            colours = [np.percentile(ref[white & (ref[..., 0] > 190)], 65, axis=0),
                       np.median(ref[red & (ref[..., 2] > 200)], axis=0)]
            mask = cv2.dilate((white | red).astype(np.uint8), draw.ellipse(5)) > 0
            self.spread = mask, white, red, colours
        return self.spread

    def spread_frame(self, n, yuv, row):
        mask, white, red, colours = self.template()
        back = cv2.inpaint(yuv.clip(0, 255).astype(np.uint8), mask.astype(np.uint8), 4, cv2.INPAINT_TELEA).astype(np.float32)
        x0, x1 = int(row.box[0][0]), int(row.box[0][2])
        # the frame at which the light reaches each column of the Japanese, and leaves it (read off the frames)
        xs = np.arange(W)
        come = np.interp(xs, *zip(*COME))
        go = np.interp(xs, *zip(*GO))
        strength = np.clip((n - come) / 12 + 0.5, 0, 1) * np.clip((go - n) / 12 + 0.5, 0, 1)
        lit = (np.clip((n - come) / 12 + 1.0, 0, 1) * np.clip((go - n) / 12 + 1.0, 0, 1)) > 0
        mask = mask & lit[None, :] & region(row.box[0], 6)
        back = np.where(mask[..., None], back, yuv)
        if strength[x0:x1].max() < 0.06:
            return yuv, np.zeros((H, W), bool)
        first, second = row.en.split("  ")
        size = 26
        while True:
            style = draw.Style(FONT, size)
            gap = style.width("    ")
            total = style.width(first) + gap + style.width(second)
            if total <= 440:
                break
            size -= 1
        left = (W - total) / 2
        base = 137 + style.cap / 2
        ink = np.zeros((2, H, W), np.float32)               # white, red
        alpha = np.zeros((H, W), np.float32)
        # each half of the English follows its own half of the Japanese
        for text, start, jp0, jp1 in ((first, left, 47, 210), (second, left + style.width(first) + gap, 242, 437)):
            plain, hot = text.rsplit(" ", 1)
            whole = draw.shrink(style.text(text, start, base))
            cut = int(round(start + style.width(plain + " ") - 2))
            ink[0, :, :cut] += whole[:, :cut]
            ink[1, :, cut:] += whole[:, cut:]
            span = style.width(text)
            u = jp0 + (xs - start) / span * (jp1 - jp0)
            part = np.interp(u, xs, strength).astype(np.float32)
            where = (xs >= start - 8) & (xs < start + span + 8)
            alpha[:, where] = part[where]
        out = back.copy()
        both = np.clip(ink.sum(0), 0, 1)
        shade = draw.edge(both, soft=1.0, strength=0.45) * alpha
        out = paint(out, ink[0] * alpha, colours[0], shade)
        out = paint(out, ink[1] * alpha, colours[1])
        visible = cv2.dilate((np.abs(yuv - back).max(axis=2) > 5).astype(np.uint8), draw.ellipse(5)) > 0
        return out, (mask & visible) | (ink.sum(0) * alpha > 0.004) | (shade > 0.004)

    # -- the title on black

    def title(self, n, yuv, row):
        y = yuv[..., 0]
        level = np.percentile(y, 99.5) if (y > 40).sum() > 200 else y.max()
        alpha = float(np.clip((level - draw.BLACK) / (222 - draw.BLACK), 0, 1))
        if alpha < 0.03:
            return yuv, np.zeros((H, W), bool)
        box = row.at(n)
        ink = lettering(row.en, box, maxw=440, lines_h=0.52, grow_w=1.45)
        ink = np.clip(cv2.GaussianBlur(ink, (0, 0), 0.6) * 1.1, 0, 1)
        zoom = {34: 9.0, 35: 7.0, 36: 5.0, 37: 3.6, 38: 2.6, 39: 1.8, 40: 1.3}.get(n, 1.0)
        if zoom > 1:
            steps = []
            for k in np.linspace(1.0, 1 + 0.18 * min(2.0, zoom - 0.8), 6):
                m = cv2.getRotationMatrix2D((W / 2, H / 2), 0, zoom * k)
                steps.append(cv2.warpAffine(ink, m, (W, H)))
            ink = np.clip(np.mean(steps, axis=0) * 1.4, 0, 1)
            alpha = max(alpha, 0.85) if n >= 36 else alpha
        out = np.empty_like(yuv)
        out[:] = BLACK
        out = paint(out, ink * alpha, (222, 128, 128))
        return out, (y > draw.BLACK + 1) | (ink * alpha > 0.004)

    def frame(self, n):
        self.load(n - FAR, n + FAR + 1)
        active = [r for r in self.rows if r.first <= n <= r.last]
        out = self.frames[n].copy()
        if not active:
            return out
        yuv = self.yuv(n)
        new, touched = yuv, np.zeros((H, W), bool)
        for r in active:
            if r.kind in ("disclaimer", "spread", "tokuhou"):
                fn = {"disclaimer": self.disclaimer, "spread": self.spread_frame, "tokuhou": self.title}[r.kind]
                new, touched = fn(n, new, r)
        flashes = [r for r in active if r in self.flashes]
        if flashes:
            new, touched = self.draw_flashes(n, new, flashes)
        if touched.any():
            draw.put(out, new, touched.astype(np.float32))
        for r in active:
            if r.kind == "sub":
                subtitle(out, r.en)
        return out

    def frames_of(self, a, b):
        self.load(a - FAR, b + FAR)
        out = np.stack([self.frame(n) for n in range(a, b)])
        for n in [n for n in self.frames if n < a - FAR]:
            del self.frames[n]
        self.masks = {k: v for k, v in self.masks.items() if k[1] >= a - FAR}
        return out
