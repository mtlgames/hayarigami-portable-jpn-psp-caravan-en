"""Release gates for box budgets (boxes.py on the English build) and debug-tool-off verification.

    python -X utf8 tools/boxes_check.py              export English text groups & run boxes.py
    python -X utf8 tools/boxes_check.py --debug-off  verify built ISO has no debug/marker code or unsigned EBOOT
"""
import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import archives
import english
import extract
import insert
import iso9660
import phase7
import textcodec
import widths
from paths import BUILD, ROOT
from skill import SCRIPTS

PY = [sys.executable, "-X", "utf8"]
MARKER_ID = re.compile(rb"\[[0-9A-F]{6}\]")


def check_boxes():
    """Export the English build's text per measured box group and gate it with $SKILL/scripts/boxes.py."""
    if not BUILD.is_file():
        raise SystemExit(f"missing built ISO: {BUILD}")
    # Load original banks + font advances from the built start.dat so widths match the English build's patched fonts
    with BUILD.open("rb") as f:
        for path, lba, size, _ in iso9660.listing(f):
            if path.upper() == "/PSP_GAME/USRDIR/START.DAT":
                f.seek(lba * 2048)
                start = archives.unpack_start(f.read(size))
                break
        else:
            raise RuntimeError("start.dat not found in built ISO")
    banks = extract.sources()
    texts = english.translations()
    for bank in banks:
        for e in bank.entries:
            if not e.data and texts.get(e.id) is None:
                texts[e.id] = e.jp
    dest = ROOT / "build/boxes_text.tsv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Build text.tsv for boxes.py using widths.group() and widths.parts() (the exact 36 measured layouts)
    boxes = widths.layouts()
    counts = set()
    rows = []
    for bank in banks:
        for e in bank.entries:
            if e.data or e.box in widths.EXTERNAL:
                continue
            jp = dict(widths.parts(e, e.jp))
            en = dict(widths.parts(e, texts[e.id]))
            if jp.keys() != en.keys():
                raise ValueError(f"lost destination in {e.id}")
            for index, (name, body) in enumerate(en.items()):
                counts.add(name)
                key = e.id if not index else f"{e.id}#{index + 1}"
                rows.append("\t".join(v.replace("\n", r"\n") for v in (key, name, jp[name], body)))
    if counts != set(boxes):
        raise ValueError(f"unmatched layouts: {counts ^ set(boxes)}")
    dest.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    r = subprocess.run([*PY, f"{SCRIPTS}/boxes.py", str(dest), str(widths.BOXES)], cwd=ROOT)
    if r.returncode:
        raise SystemExit(r.returncode)
    print(f"boxes_check: ok ({len(rows)} destinations across {len(counts)} measured layouts)")


def check_debug_off():
    """Prove the release ISO carries no debug tool, no marker IDs, no plain ELF, and only bootpatch's edits."""
    if not BUILD.is_file():
        raise SystemExit(f"missing built ISO: {BUILD}")
    # 1. Verify only translation-owned files changed and only bootpatch + relocated refs changed in BOOT.BIN
    phase7.changed_files()
    phase7.code_writes()
    # 2. Verify EBOOT.BIN is signed ~PSP and decrypts to BOOT.BIN, and STORY.DAT holds no marker IDs
    members = {}
    with BUILD.open("rb") as f:
        for path, lba, size, _ in iso9660.listing(f):
            up = path.upper()
            if up in ("/PSP_GAME/SYSDIR/BOOT.BIN", "/PSP_GAME/SYSDIR/EBOOT.BIN", "/PSP_GAME/USRDIR/START.DAT"):
                f.seek(lba * 2048)
                members[up.rsplit("/", 1)[-1]] = f.read(size)
    if not members["EBOOT.BIN"].startswith(b"~PSP"):
        raise SystemExit("FAIL: EBOOT.BIN is not signed ~PSP")
    import pyeboot
    with tempfile.TemporaryDirectory() as td:
        eb, dec = Path(td, "EBOOT.BIN"), Path(td, "EBOOT.ELF")
        eb.write_bytes(members["EBOOT.BIN"])
        if not pyeboot.decrypt(str(eb), str(dec)) or dec.read_bytes() != members["BOOT.BIN"]:
            raise SystemExit("FAIL: EBOOT.BIN decrypt mismatch against BOOT.BIN")
    story_plain = archives.unpack_start(members["START.DAT"])["STORY.DAT"].translate(textcodec.INVERT)
    if MARKER_ID.search(story_plain):
        raise SystemExit("FAIL: marker IDs found in STORY.DAT (is this a --marker build?)")
    print("debug_off: ok (signed EBOOT matches BOOT.BIN, no debug code, no marker IDs)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--debug-off", action="store_true")
    a = ap.parse_args(argv)
    if a.debug_off:
        check_debug_off()
    else:
        check_boxes()


if __name__ == "__main__":
    main()
