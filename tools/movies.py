"""movies.py: the four movies with their Japanese text in English, encoded again in place (pmf.py).

    python -X utf8 tools/movies.py build [NAME...]                 write gfx/out/movies/NAME.pmf; only what changed since
    python -X utf8 tools/movies.py check [NAME...]                 layout, decoding, untouched frames; needs built movies
    python -X utf8 tools/movies.py preview NAME A-B|N,N.. OUT.png [COLUMNS]    original | English, drawn, not encoded
    python -X utf8 tools/movies.py sheet NAME A-B|N,N.. OUT.png [COLUMNS]      the same from the built movie

NAMEs: op01, tokuhou (movie_captions.py, gfx/captions.tsv), hyarigami_ed01, hyarigami_ed02 (movie_credits.py,
gfx/credits.tsv). files() returns {disc path: path of the new movie} for the build. The movies keep their size, their
packs and their sound; beside each stands NAME.sha1, the hash of all it was made from, so a second build is instant. The
outputs are not in git.

A module gives MOVIES, TSV, TUNE (x264's), wanted(name, a, b): does any of the frames a..b-1 change, and
Painter(name, movie bytes).frames_of(a, b): these frames as I420 (pmf.decode's form) with the English drawn.
(After narisokonai-eiyuutan-taiyou-to-tsuki-no-monogatari-en tools/movies.py.)"""
import hashlib
import sys
import time

import cv2
import numpy as np

import iso9660
import movie_captions
import movie_credits
import movie_draw
import pmf
from paths import ROM, ROOT

OUT = ROOT / "gfx/out/movies"
DISC = "/PSP_GAME/USRDIR/{}.pmf"
JOBS = 2
KINDS = {name: module for module in (movie_captions, movie_credits) for name in module.MOVIES}


def originals(names):
    """{name: bytes} from the disc."""
    with open(ROM, "rb") as f:
        at = {path: (lba, size) for path, lba, size, *_ in iso9660.listing(f)}
        out = {}
        for name in names:
            lba, size = at[DISC.format(name)]
            f.seek(lba * 2048)
            out[name] = f.read(size)
    return out


def inputs_hash(name, movie):
    """The hash of the movie, the words, the fonts and the code that draws and encodes."""
    module = KINDS[name]
    fonts = {v[0] for v in vars(module).values() if isinstance(v, tuple) and v and str(v[0]).endswith(".ttf")}
    h = hashlib.sha1(name.encode())
    h.update(movie)
    for path in [module.TSV, module.__file__, movie_draw.__file__, pmf.__file__, *(movie_draw.FONTS / f for f in sorted(fonts))]:
        with open(path, "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def current(name, movie):
    done, mark = OUT / f"{name}.pmf", OUT / f"{name}.sha1"
    return done.is_file() and mark.is_file() and mark.read_text().strip() == inputs_hash(name, movie)


def build(names):
    movies = originals(names)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        module, movie = KINDS[name], movies[name]
        if current(name, movie):
            print(f"{name}: up to date", flush=True)
            continue
        start, key, p = time.time(), inputs_hash(name, movie), module.Painter(name, movie)

        def say(text):
            print(f"{name} {time.time() - start:5.0f} s{text}", flush=True)
        new = pmf.rebuild(movie, p.frames_of, lambda a, b: module.wanted(name, a, b), JOBS, module.TUNE, say)
        (OUT / f"{name}.sha1").unlink(missing_ok=True)
        (OUT / f"{name}.pmf").write_bytes(new)
        (OUT / f"{name}.sha1").write_text(key + "\n")
        print(f"{name}: built in {time.time() - start:.0f} s", flush=True)


def files():
    """{disc path: path of the English movie}; stops if one is missing or older than its words, fonts or code."""
    late = [name for name, movie in originals(KINDS).items() if not current(name, movie)]
    if late:
        raise SystemExit(f"movies out of date: python -X utf8 tools/movies.py build {' '.join(late)}")
    return {DISC.format(name): OUT / f"{name}.pmf" for name in KINDS}


def compare(name, old, new):
    """Problems of a built movie against the original."""
    bad = pmf.problems(old, new)
    if bad:
        return bad
    wanted = KINDS[name].wanted
    a, b, at = pmf.packs(old), pmf.packs(new), 0
    for first, end, n in pmf.gops(a):
        touched = wanted(name, at, at + n)
        same = [x for x, _ in a[first:end]] == [x for x, _ in b[first:end]]
        if not touched and not same:
            bad.append(f"frames {at}-{at + n - 1}: changed, with no text there")
        if touched and same:
            bad.append(f"frames {at}-{at + n - 1}: still the original")
        # frames without text that share a GOP with text were encoded again: they must look the same. A drawing fault
        # moves the mean of a 16 x 16 block; the encoder adds only noise
        quiet = [f for f in range(at, at + n) if touched and not wanted(name, f, f + 1)]
        if quiet:
            x, y = (pmf.decode(m, at, at + n) for m in (old, new))
            for f in quiet:
                off = x[f - at].astype(np.float32) - y[f - at]
                block = float(np.abs(cv2.resize(off[:movie_draw.H], (30, 17), interpolation=cv2.INTER_AREA)).max())
                noise = float(np.square(off).mean())
                if block > 5 or noise > 16:     # 16 = 36 dB
                    bad.append(f"frame {f}: has no text, but differs from the original (block {block:.1f}, noise {noise:.1f})")
        at += n
    return bad


def check(names):
    bad = []
    for name, movie in originals(names).items():
        if not current(name, movie):
            bad.append(f"{name}: not built from the present words, fonts and code")
        else:
            bad += [f"{name}: {b}" for b in compare(name, movie, (OUT / f"{name}.pmf").read_bytes())]
    print("\n".join(bad + [f"movies: {len(names)}, {len(bad)} problems"]))
    return bool(bad)


def numbers(text):
    if "-" in text:
        a, b = text.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(n) for n in text.split(",")]


def pairs(command, name, frames, out, columns=2):
    """original | English of the frames, `columns` pairs beside each other."""
    movie, tiles = originals([name])[name], []
    if command == "preview":
        p = KINDS[name].Painter(name, movie)
    else:
        built = (OUT / f"{name}.pmf").read_bytes()
    for n in frames:
        old = pmf.decode(movie, n, n + 1)[0]
        new = p.frames_of(n, n + 1)[0] if command == "preview" else pmf.decode(built, n, n + 1)[0]
        tile = np.hstack([movie_draw.to_bgr(old), movie_draw.to_bgr(new)])
        cv2.putText(tile, str(n), (3, 268), 0, 0.4, (0, 255, 255), 1, cv2.LINE_AA)
        tiles.append(cv2.copyMakeBorder(tile, 0, 2, 0, 2, cv2.BORDER_CONSTANT, value=(255, 0, 255)))
    while len(tiles) % columns:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out, np.vstack([np.hstack(tiles[i:i + columns]) for i in range(0, len(tiles), columns)]))


def main(args):
    if args[:1] in (["build"], ["check"]) and set(args[1:]) <= set(KINDS):
        return {"build": build, "check": check}[args[0]](args[1:] or list(KINDS))
    if args[:1] in (["preview"], ["sheet"]) and len(args) in (4, 5) and args[1] in KINDS:
        return pairs(args[0], args[1], numbers(args[2]), args[3], int((args + [2])[4]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
