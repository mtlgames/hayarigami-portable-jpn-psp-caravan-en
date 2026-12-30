"""Cold-boot an image to the title menu: python -X utf8 tools/smoke.py [rom]

No argument: the built ISO (fails when there is no build). `rom`: the original dump, to prove emulator and route.
Exit code is emu.py's. emu.py only fails a blank last frame, which a movie frame or the boot prompt would pass, so this
also wants the menu's first item to glow at the end of tools/routes/boot.txt and to stop glowing after a press of right:
exit 4 if not. Shots land in work/qa/smoke/ (or work/qa/smoke_rom/)."""
import subprocess
import sys

from PIL import Image

from paths import BUILD, ROM, ROOT
from skill import SCRIPTS

MENU_FRAME = 1980  # inside boot.txt's last wait, with the menu up
FIRST_ITEM = (0, 165, 95, 250)


def glow(png):
    """Share of fire-coloured pixels where the first menu item is drawn."""
    data = Image.open(png).convert("RGB").crop(FIRST_ITEM).tobytes()
    px = [data[i:i + 3] for i in range(0, len(data), 3)]
    return sum(r > 170 and r - b > 80 for r, g, b in px) / len(px)


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["rom"]):
        sys.exit(__doc__)
    image, out = (ROM, "work/qa/smoke_rom") if sys.argv[1:] else (BUILD, "work/qa/smoke")
    if not image.is_file():
        sys.exit(f"missing {image.relative_to(ROOT)}")
    boot = (ROOT / "tools/routes/boot.txt").read_text(encoding="utf-8").splitlines()
    route = ";".join([x for x in boot if x and not x.startswith("#")] + ["6 right", "90 -"])
    code = subprocess.run([sys.executable, "-X", "utf8", f"{SCRIPTS}/emu.py", str(image), "--out", out,
                           "--route-str", route, "--shots", str(MENU_FRAME), "--smoke"],
                          cwd=ROOT, stdin=subprocess.DEVNULL).returncode
    if code == 0:
        before, after = glow(ROOT / out / f"f{MENU_FRAME:06d}.png"), glow(ROOT / out / "final.png")
        ok = before > 0.05 and after < before / 4
        print(f"first menu item glows: {before:.1%}, after right: {after:.1%}: {'ok' if ok else 'FAIL, not the title menu'}")
        code = 0 if ok else 4
    sys.exit(code)
