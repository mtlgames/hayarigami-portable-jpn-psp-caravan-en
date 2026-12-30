"""movie_credits.py: hyarigami_ed01.pmf and hyarigami_ed02.pmf with the staff roll in English (a library, run by movies.py).

The words and where the Japanese stood: gfx/credits.tsv; how far the roll has moved at each frame: gfx/credits_scroll.tsv.
White letters scroll over stills that fade in and out through black but do not move, so the picture under a line is what
the same pixels show a few frames earlier and later, between two lines. The last two lines stop and stay while the still
moves (ed02) and fades: there the letters themselves are inpainted. Logos in the roll are Latin and stay. Picture and
letters both darken towards the top and bottom edge (EDGE)."""
import functools

import cv2
import numpy as np

import movie_draw as draw
import pmf

MOVIES = ("hyarigami_ed01", "hyarigami_ed02")
TSV = draw.ROOT / "gfx/credits.tsv"
SCROLL = draw.ROOT / "gfx/credits_scroll.tsv"
TUNE = None

FACE = "OldStandard-Bold.ttf", 19
WIDEST = 452
PITCH = {"hyarigami_ed01": 28.75, "hyarigami_ed02": 27.3}       # rows from one line to the next
CENTRE, LEFT = 241, 31                    # ed01 centres its lines, ed02 starts them all at the left
SPAN = {"hyarigami_ed01": (520, 9545), "hyarigami_ed02": (20, 7125)}    # frames with text on the screen
ON_BLACK = {"hyarigami_ed01": 9400, "hyarigami_ed02": 7030}     # the last two lines alone, the still has gone
FADE = {"hyarigami_ed01": (9420, 9530), "hyarigami_ed02": (7010, 7118)}  # the last two lines go to black
EDGE = ((6, 12, 18, 24, 30, 36, 42, 48, 218, 224, 230, 236, 242, 248, 254, 260, 266),
        (0, .07, .2, .41, .65, .84, .95, 1, 1, .98, .92, .8, .59, .35, .16, .045, 0))
HALF, SIDE = 12, 6                          # rows and columns taken for a Japanese line, from its middle and its ends
LOOK = 34                                   # frames to look back and ahead for a pixel between two lines
BOX = 40                                    # rows of a drawn English line


@functools.cache
def roll(name):
    """[(row of the Japanese, x0, x1, English, row of the English)]. The Japanese rows are the middles of what was
    measured, uneven by a pixel or two; the English stands on the line grid under them."""
    k = MOVIES.index(name)
    out = []
    for _, en, *places in draw.rows(TSV, 4):
        row, xs = places[k].split()
        out.append((int(row), *map(int, xs.split("-")), en))
    rows = np.array([line[0] for line in out], float)
    at = np.round((rows - rows[0]) / PITCH[name])
    grid = np.polyval(np.polyfit(at, rows, 1), at)
    off = rows - grid
    return [(*line, float(grid[i] + off[max(0, i - 7):i + 8].mean())) for i, line in enumerate(out)]


@functools.cache
def scroll(name):
    points = [(int(n), float(y)) for m, n, y in draw.rows(SCROLL, 3) if m == name]
    return tuple(zip(*points))


def moved(name, n):
    return float(np.interp(n, *scroll(name)))


@functools.cache
def lettering(name, text):
    """(ink, shade) of a line, BOX rows with the capitals' middle in the middle."""
    s = draw.Style(*FACE)
    width = s.width(text)
    widest = WIDEST if name == MOVIES[0] else draw.W - LEFT - 10  # ed02's start at the left: stop short of the edge
    if width > widest:
        s = draw.Style(*FACE, xscale=widest / width)
        width = widest
    x = CENTRE - width / 2 if name == MOVIES[0] else LEFT
    ink = draw.shrink(s.text(text, x, BOX / 2 + s.cap / 2, (BOX, draw.W)))
    return ink, draw.edge(ink, soft=1.0, strength=0.95, grow=2)


def shown(name, n):
    """[(the Japanese's row on the screen, x0, x1, English, its row, is one of the last two)]"""
    lines, up = roll(name), moved(name, n)
    return [(row - up, x0, x1, en, even - up, i >= len(lines) - 2) for i, (row, x0, x1, en, even) in enumerate(lines)
            if -BOX < row - up < draw.H + BOX]


def covered(name, n):
    """Where Japanese lines stand that scroll through, the last two left out."""
    m = np.zeros((draw.H, draw.W), bool)
    for y, x0, x1, *_, last in shown(name, n):
        if not last:
            a, b = max(0, round(y) - HALF), max(0, round(y) + HALF + 1)
            m[a:b, max(0, x0 - SIDE):x1 + SIDE + 1] = True
    return m


def wanted(name, a, b):
    first, last = SPAN[name]
    return a < last and b > first


class Painter:
    def __init__(self, name, movie):
        self.name, self.movie = name, movie
        # letters of the last two lines, in rows of the roll, with their dark edge
        n = ON_BLACK[name]
        y = pmf.decode(movie, n, n + 1)[0][:draw.H]
        rows = [r - moved(name, n) for r, *_ in roll(name)[-2:]]
        self.top = round(rows[0]) - 16
        letters = (y[self.top:round(rows[1]) + 17] > 40).astype(np.uint8)
        self.last = cv2.dilate(letters, draw.ellipse(9))

    def clean(self, a, b):
        """Frames a..b-1 without the Japanese."""
        name, total = self.name, len(pmf.contents(self.movie)[1])
        first, end = max(0, a - LOOK), min(total, b + LOOK)
        near = pmf.decode(self.movie, first, end)
        yuv = [draw.to_yuv(f) for f in near]
        masks = [covered(name, n) for n in range(first, end)]
        out = [f.copy() for f in near[a - first:b - first]]

        def sweep(order):
            """For each frame: the pixel's latest uncovered value in this order, and how many frames ago that was."""
            value, ago = yuv[order[0]].copy(), np.where(masks[order[0]], 1e6, 0).astype(np.float32)
            kept = {}
            for i in order:
                free = ~masks[i]
                again = free & (ago < 3)                # the mean of the frames of one gap: less coding noise
                value[again] = (value[again] + yuv[i][again]) / 2
                value[free & ~again] = yuv[i][free & ~again]
                ago = np.where(free, 0, ago + 1)
                if a <= i + first < b and masks[i].any():
                    kept[i] = value[masks[i]], ago[masks[i]]
            return kept

        back, ahead = sweep(range(len(yuv))), sweep(range(len(yuv) - 1, -1, -1))
        for i in back:
            (v0, d0), (v1, d1) = back[i], ahead[i]
            w = (d1 / (d0 + d1))[:, None]
            w = np.where((d0 > 1e5)[:, None], 0, np.where((d1 > 1e5)[:, None], 1, w))
            picture = yuv[i]
            picture = picture.copy()
            picture[masks[i]] = v0 * w + v1 * (1 - w)
            draw.put(out[i + first - a], picture, masks[i].astype(np.float32))
        return out

    def without_last(self, frame, n):
        """The frame with the letters of the last two lines painted over."""
        top = self.top + round(moved(self.name, ON_BLACK[self.name]) - moved(self.name, n))
        if top >= draw.H:
            return
        mask = np.zeros((draw.H, draw.W), np.uint8)
        part = self.last[max(0, -top):draw.H - top]
        mask[max(0, top):max(0, top) + len(part)] = part
        half = (cv2.resize(mask, (draw.W // 2, draw.H // 2), interpolation=cv2.INTER_AREA) > 0).astype(np.uint8)
        half = np.maximum(half, mask[::2, ::2])
        for plane, m in zip(draw.split(frame), (mask, half, half)):
            plane[:] = cv2.inpaint(plane.copy(), m, 4, cv2.INPAINT_TELEA)

    def write(self, frame, n):
        """The English lines of frame n."""
        ink, shade = np.zeros((2, draw.H, draw.W), np.float32)
        for *_, en, y, _ in shown(self.name, n):
            top = round(y) - BOX // 2
            a, b = max(0, top), min(draw.H, top + BOX)
            if a < b:
                for whole, part in zip((ink, shade), lettering(self.name, en)):
                    whole[a:b] = np.maximum(whole[a:b], part[a - top:b - top])
        level = np.interp(np.arange(draw.H), *EDGE) * np.interp(n, FADE[self.name], (1, 0))
        white = (draw.BLACK + (draw.WHITE - draw.BLACK) * level)[:, None]
        luma, u, v = draw.split(frame)
        at = (ink > 0) | (shade > 0)
        new = (luma * (1 - shade) + draw.BLACK * shade) * (1 - ink) + white * ink
        luma[at] = np.clip(new[at] + 0.5, 0, 255)
        grey = cv2.resize(1 - (1 - ink) * (1 - shade), (draw.W // 2, draw.H // 2), interpolation=cv2.INTER_AREA)
        for p in (u, v):
            p[:] = np.clip(p * (1 - grey) + 128 * grey + 0.5, 0, 255)

    def frames_of(self, a, b):
        out = self.clean(a, b)
        for n, frame in zip(range(a, b), out):
            if wanted(self.name, n, n + 1):
                if any(last for *_, last in shown(self.name, n)):
                    self.without_last(frame, n)
                self.write(frame, n)
        return np.stack(out)
