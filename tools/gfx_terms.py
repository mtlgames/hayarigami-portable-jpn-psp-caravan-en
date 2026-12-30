"""Draw the 200 database headers (oftx0001-0200): the English title of script/occult.json over the empty header's rule.

    python -X utf8 tools/gfx_terms.py [N ..]

oftx0000 is the header without lettering. English needs no kana reading, so the strip under the rule stays empty. One
letter is red, at the place of the red character in the original."""
import json
import struct
import sys

import numpy as np

import extract
import gfx
import gfxkit as kit

BOX = (17, 5, 462, 35)  # the title's place above the rule
CREAM, DARK, RED = (232, 226, 210), (18, 12, 12), (196, 30, 26)
SIZES = range(31, 21, -1)


def titles():
    """{number of the header: English title}. The records of OCCULTFILE.DAT carry the number."""
    english = {e["id"]: e["en"] for e in json.loads((gfx.ROOT / "script/occult.json").read_text(encoding="utf-8"))}
    bank = next(b for b in extract.sources() if b.name == "occult")
    out = {}
    for i in range(struct.unpack_from("<I", bank.raw)[0]):
        number, at = struct.unpack_from("<II", bank.raw, 4 + 8 * i)
        out[number] = english[f"occult:{at:06x}"] if f"occult:{at:06x}" in english else english[f"occult:{at + 8:06x}"]
    return out


def red_place(picture):
    """Where along the title (0..1) the red character stands; None without one."""
    a = np.array(picture).astype(int)[BOX[1]:BOX[3]]
    red = (a[..., 0] - a[..., 1] > 60) & (a[..., 1] < 90) & (a[..., 3] > 128)
    ink = np.nonzero(((a[..., :3].min(2) > 160) & (a[..., 3] > 128) | red).any(0))[0]
    columns = np.nonzero(red)[1]
    if len(columns) < 20:
        return None
    return float(np.median(columns) - ink.min()) / max(1, ink.max() - ink.min())


def draw(number, title):
    name = f"oftx{number:04d}"
    picture = kit.open_art("oftx0000")
    size = kit.largest(title, BOX[2] - BOX[0], SIZES)
    if size is None:
        raise ValueError(f"{name}: {title!r} does not fit")
    kit.text(picture, title, BOX, CREAM, DARK, 1, size=size, align="left", shadow=(DARK, 2, 2))
    place = red_place(kit.open_art(name))
    if place is not None:
        letters = [i for i, c in enumerate(title) if c.isalnum()]
        total = kit.width(title, size=size)
        middle = {i: (kit.width(title[:i] + title[i], size=size) - kit.width(title[i], size=size) / 2) / total
                  for i in letters}
        at = min(letters, key=lambda i: abs(middle[i] - place))
        x = BOX[0] + kit.width(title[:at + 1], size=size) - kit.width(title[at], size=size)
        # the letter alone, on the same baseline: the mask is centred on capitals, whatever the letter
        mask = kit.mask_of(title, picture.size, BOX, size=size, align="left")
        cut = np.array(mask)
        cut[:, :max(0, round(x - 0.5))] = 0
        cut[:, round(x + kit.width(title[at], size=size) + 0.5):] = 0
        kit.blend(picture, RED, kit.Image.fromarray(cut))
    kit.save(picture, "terms", name)


def main():
    wanted = [int(a) for a in sys.argv[1:]]
    for number, title in titles().items():
        if not wanted or number in wanted:
            draw(number, title)


if __name__ == "__main__":
    main()
