"""Textures with text drawn in them: the disc's .TX2 files as PNG, and the English ones back to .TX2.

    python -X utf8 tools/gfx.py export NAME ..  [--out work/gfx/jp]   original pictures (tex6100, bg5569, oftx0001-0200)
    python -X utf8 tools/gfx.py check [NAME ..]                       every English picture (default: all) can be stored
    python -X utf8 tools/gfx.py show NAME .. [--zoom 2] [--out F.png] the original above the English
    python -X utf8 tools/gfx.py todo                                  textures of gfx/texts.tsv without an English picture

English pictures: gfx/out/<group>/NAME.png, RGBA, the size of the original. One per texture; a texture that stands in
several packs is replaced in each. tex5100 and tex5101 have two versions: NAME_v0, NAME_v1 (docs/re/graphics.md).
gfx/texts.tsv lists what has to be redrawn: name, group, note ("kept: reason" for text that stays Japanese). The
wording stands in each group's generator, tools/gfx_<group>.py. gfx/areas.tsv: the parts of a sheet (the game cuts its
sprites out by fixed coordinates) a redraw may change, glow and outline included; `check` fails on a change beside them.
Format: docs/re/graphics.md. Alpha is stored 0-128."""
import argparse
import fnmatch
import functools
import hashlib
import re
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

import archives
import iso9660
from paths import ROM, ROOT

ART = ROOT / "gfx/out"
TEXTS = ROOT / "gfx/texts.tsv"
AREAS = ROOT / "gfx/areas.tsv"
JOBS = 4  # each loads numpy and Pillow; eight ran a busy machine out of paging space
HEAD = 16
PALETTE = 1024
SWIZZLE = np.array([(i & ~0x18) | ((i & 0x08) << 1) | ((i & 0x10) >> 1) for i in range(256)])


@functools.cache
def index():
    """{name: [(where, bytes)]} of every texture; where: ("file", path), ("start", name) or ("tp", path, number)."""
    out = {}

    def add(name, where, raw):
        out.setdefault(name.lower(), []).append((where, raw))
    with ROM.open("rb") as f:
        for path, lba, size, _ in iso9660.listing(f):
            low = path.lower()
            if "/usrdir/" not in low or not low.endswith((".tx2", ".dat")) or low.endswith("/data.dat"):
                continue
            f.seek(lba * 2048)
            raw = f.read(size)
            stem = low.rsplit("/", 1)[-1][:-4]
            if low.endswith(".tx2"):
                add(stem, ("file", path), raw)
            elif stem == "start":
                for name, blob in archives.unpack_start(raw).items():
                    if name.lower().endswith(".tx2"):
                        add(name[:-4], ("start", name), blob)
            elif re.fullmatch(r"tp\d+", stem):
                for n, (number, blob) in enumerate(archives.unpack_tp(raw)[0]):
                    add(f"tex{number:04d}", ("tp", path, n), blob)
    for name, copies in list(out.items()):  # different pictures under one number
        kinds = list(dict.fromkeys(raw.rstrip(b"\0") for _, raw in copies))
        if len(kinds) > 1:
            for v, kind in enumerate(kinds):
                out[f"{name}_v{v}"] = [c for c in copies if c[1].rstrip(b"\0") == kind]
            del out[name]
    return out


def original(name):
    return index()[name][0][1]


def layout(raw):
    """(width, height, colour mode)"""
    width, height = struct.unpack_from("<HH", raw)
    return width, height, struct.unpack_from("<H", raw, 8)[0]


def swizzled(raw):
    """The 256-colour palette is stored in the PS2's order, which the game undoes on load unless header byte 15 has
    bit 1 set (checked against the game's RAM; most pictures have it)."""
    return layout(raw)[2] == 0x100 and not raw[15] & 2


def decode(raw):
    """.TX2 -> RGBA picture."""
    width, height, mode = layout(raw)
    palette = np.frombuffer(raw, np.uint8, PALETTE, HEAD).reshape(256, 4).copy()
    palette[:, 3] = np.minimum(255, palette[:, 3].astype(int) * 2)
    data = np.frombuffer(raw, np.uint8, offset=HEAD + PALETTE)
    if mode == 0x10:
        stride = (width + 31) // 32 * 16
        rows = data[:stride * height].reshape(height, stride)
        pixels = np.stack([rows & 15, rows >> 4], 2).reshape(height, -1)[:, :width]
    else:
        pixels = data[:width * height].reshape(height, width)
        if swizzled(raw):
            palette = palette[SWIZZLE]
    return Image.fromarray(palette[pixels])


def quantize(picture, colours):
    """(palette n x 4, pixel numbers). Exact when the picture has few enough colours."""
    a = np.array(picture.convert("RGBA"))
    a[a[..., 3] < 6] = 0  # invisible specks would become dots
    flat = a.reshape(-1, 4)
    unique, back = np.unique(flat, axis=0, return_inverse=True)
    if len(unique) <= colours:
        return unique, back.reshape(a.shape[:2])
    clear = bool((flat[:, 3] == 0).any())
    small = Image.fromarray(a).quantize(colours - clear, Image.Quantize.FASTOCTREE)  # the one method that keeps alpha
    start = np.array(small.getpalette("RGBA"), float).reshape(-1, 4)[:colours - clear]
    counts = np.bincount(back.reshape(-1), minlength=len(unique)).astype(float)
    points = unique.astype(float)
    keep = points[:, 3] > 0
    points, counts = points[keep], counts[keep]
    centres = start
    for _ in range(12):  # k-means from the octree's palette
        near = nearest(points, centres)
        total = np.bincount(near, counts, len(centres))
        moved = np.stack([np.bincount(near, counts * points[:, c], len(centres)) for c in range(4)], 1)
        centres = np.where(total[:, None] > 0, moved / np.maximum(total, 1)[:, None], centres)
    palette = centres.round().clip(0, 255).astype(np.uint8)
    if clear:
        palette = np.vstack([np.zeros((1, 4), np.uint8), palette])
    numbers = nearest(unique.astype(float), palette.astype(float))
    if clear:
        numbers[unique[:, 3] == 0] = 0
    return palette, numbers[back.reshape(-1)].reshape(a.shape[:2])


def nearest(points, centres):
    out = np.empty(len(points), int)
    for at in range(0, len(points), 4096):
        out[at:at + 4096] = ((points[at:at + 4096, None] - centres[None]) ** 2).sum(2).argmin(1)
    return out


def encode(picture, raw):
    """The English picture in the original's format, same file length."""
    width, height, mode = layout(raw)
    if picture.size != (width, height):
        raise ValueError(f"{picture.size}, the texture is {(width, height)}")
    palette, pixels = quantize(picture, {0x100: 256, 0x10: 16, 2: 2}[mode])
    stored = np.zeros((256, 4), np.uint8)
    stored[:len(palette)] = palette
    stored[:, 3] = (stored[:, 3].astype(int) + 1) // 2
    if swizzled(raw):
        stored = stored[SWIZZLE]  # its own inverse
    out = bytearray(raw)
    out[HEAD:HEAD + PALETTE] = stored.tobytes()
    if mode == 0x10:
        stride = (width + 31) // 32 * 32
        full = np.zeros((height, stride), np.uint8)
        full[:, :width] = pixels
        data = (full[:, ::2] | full[:, 1::2] << 4).tobytes()
    else:
        data = pixels.astype(np.uint8).tobytes()
    out[HEAD + PALETTE:HEAD + PALETTE + len(data)] = data
    return bytes(out)


def english():
    """{name: path of the English picture}"""
    out = {}
    for path in sorted(ART.glob("*/*.png")):
        if path.stem in out:
            raise ValueError(f"{path.stem} is drawn twice: {out[path.stem]} and {path}")
        if path.stem not in index():
            raise ValueError(f"{path}: no such texture")
        out[path.stem] = path
    return out


def texts():
    """gfx/texts.tsv as [{name, group, note}]"""
    rows = [line.split("\t") for line in TEXTS.read_text(encoding="utf-8").splitlines() if line]
    return [dict(zip(rows[0], r)) for r in rows[1:]]


@functools.cache
def areas(name, size):
    """[(x0, y0, x1, y1)] a redraw of this sheet may change, effects included; None: the picture is one sprite, a whole
    screen or scene art."""
    for line in AREAS.read_text(encoding="utf-8").splitlines()[1:]:
        pattern, wanted, rects, _ = line.split("\t")
        if fnmatch.fnmatch(name, pattern) and fnmatch.fnmatch("{}x{}".format(*size), wanted):
            return [tuple(map(int, r.split(","))) for r in rects.split()]
    return None


def names(args):
    """Names, and ranges as oftx0001-0200."""
    out = []
    for arg in args:
        if m := re.fullmatch(r"(\D+)(\d+)-(\d+)", arg):
            out += [n for i in range(int(m[2]), int(m[3]) + 1) if (n := f"{m[1]}{i:0{len(m[2])}d}") in index()]
        else:
            out.append(arg)
    return out


def check(which):
    """The number of pictures with a problem. Each of JOBS processes takes every JOBS-th picture, the slow big ones too."""
    todo = [(n, p) for n, p in english().items() if not which or n in which]
    todo.sort(key=lambda t: -t[1].stat().st_size)
    if len(todo) < 24:
        return check_part(todo)
    with ProcessPoolExecutor(JOBS) as pool:
        return sum(pool.map(check_part, [todo[k::JOBS] for k in range(JOBS)]))


def check_part(pictures):
    bad = 0
    for name, path in pictures:
        try:
            with Image.open(path) as picture:
                source = np.array(picture.convert("RGBA")).astype(int)
                back = np.array(decode(encode(picture, original(name)))).astype(int)
            seen = source[..., 3] >= 6
            off = np.abs(source - back)[seen]
            if len(off) and off.mean() > 6:
                raise ValueError(f"loses {off.mean():.1f} of 255 a pixel to the palette: fewer colours")
            before = np.array(decode(original(name)))
            if np.array_equal(before, source):
                raise ValueError("the same as the original")
            if (rects := areas(name, picture.size)) is not None:
                off = ((before != source).any(2)  # as drawn: what the palette moves is measured above
                       & ((before[..., 3] >= 6) | (source[..., 3] >= 6)))  # fainter than that is not stored
                for x0, y0, x1, y1 in rects:
                    off[y0:y1, x0:x1] = False
                if off.any():
                    y, x = np.argwhere(off)[0]
                    raise ValueError(f"{off.sum()} pixels changed outside its areas (gfx/areas.tsv), the first at {x},{y}")
        except ValueError as error:
            print(f"{name}: {error}", flush=True)
            bad += 1
    return bad


def on_grey(picture, zoom):
    ground = Image.new("RGBA", picture.size, (90, 90, 110, 255))
    ground.alpha_composite(picture)
    return ground.resize((picture.width * zoom, picture.height * zoom), Image.NEAREST)


def show(which, zoom, out):
    """Original above English, pairs side by side while they fit 1500 px."""
    art, tiles = english(), []
    for name in which:
        pair = [on_grey(decode(original(name)), zoom)]
        if name in art:
            pair.append(on_grey(Image.open(art[name]).convert("RGBA"), zoom))
        tile = Image.new("RGB", (pair[0].width + 6, sum(p.height + 4 for p in pair) + 6), (200, 0, 200))
        y = 0
        for p in pair:
            tile.paste(p, (0, y))
            y += p.height + 4
        tiles.append(tile)
    rows, line = [], []
    for tile in tiles:
        if line and sum(t.width for t in line) + tile.width > 1500:
            rows.append(line)
            line = []
        line.append(tile)
    rows.append(line)
    sheet = Image.new("RGB", (max(sum(t.width for t in r) for r in rows), sum(max(t.height for t in r) for r in rows)))
    y = 0
    for row in rows:
        x = 0
        for tile in row:
            sheet.paste(tile, (x, y))
            x += tile.width
        y += max(t.height for t in row)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"{len(which)} textures, {sheet.size} to {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["export", "check", "show", "todo"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--zoom", type=int, default=2)
    args = ap.parse_args()
    which = names(args.names)
    if missing := [n for n in which if n not in index()]:
        sys.exit(f"no such texture: {missing[:9]}")
    if args.command == "export":
        out = args.out or ROOT / "work/gfx/jp"
        out.mkdir(parents=True, exist_ok=True)
        for name in which:
            decode(original(name)).save(out / f"{name}.png")
        print(f"{len(which)} pictures in {out}")
    elif args.command == "show":
        show(which, args.zoom, args.out or ROOT / "work/gfx/show.png")
    elif args.command == "check":
        bad = check(which)
        print(f"{len(which) or len(english())} pictures, {bad} problems")
        sys.exit(bool(bad))
    else:
        art = english()
        left = [r for r in texts() if r["name"] not in art and not r["note"].startswith("kept")]
        for r in left:
            print(f"{r['name']}\t{r['group']}")
        print(f"{len(left)} of {len(texts())} left")
        sys.exit(bool(left))


if __name__ == "__main__":
    main()
