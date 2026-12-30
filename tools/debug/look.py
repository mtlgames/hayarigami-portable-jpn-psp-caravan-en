"""Play on from a warp scene's state and shoot: look.py OUT SCENE "ROUTE" [SCENE "ROUTE" ..] [--iso F] [--states D]

A route is emu.py's ("60 -;6 circle;90 -"); `|` inside it takes a shot and goes on, and the end is shot too.
Shots are OUT/SCENE_N.png. States must come from the same image (warp.py regen --rom IMAGE --out D)."""
import argparse
from pathlib import Path

import warp
from paths import BUILD, ROOT


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("pairs", nargs="+")
    ap.add_argument("--iso", default=str(BUILD))
    ap.add_argument("--states", type=Path, default=ROOT / "work/states")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for scene, route in zip(args.pairs[::2], args.pairs[1::2]):
        out = args.out.resolve()
        run = warp.start_psp(args.iso, out / "_run" / scene, state=str(args.states / f"{scene}.ppst"))
        try:
            cur = 0
            for n, part in enumerate(route.split("|")):
                cur = warp.run_route(run, cur, part)
                run.shot(f"{scene}_{n}.png")
        finally:
            run.close()
        for png in (out / "_run" / scene).glob(f"{scene}_*.png"):
            png.replace(out / png.name)


if __name__ == "__main__":
    main()
