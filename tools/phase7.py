"""The phase 7 gate: the tests, the text lint, the English build, what that build may change, and the polish list.

    python -X utf8 tools/phase7.py      exit 0 only when all of it holds (about a minute and a half)

The build is checked against the original disc: only the files the translation owns may differ, and in BOOT.BIN's code
only the patched instructions (tools/bootpatch.py) and the addresses of strings that moved."""
import subprocess
import sys
from pathlib import Path

import bootpatch
import boottext
import english
import insert
import iso9660
from paths import BUILD, ROOT, ROM

CODE_END = 0x65000  # BOOT.BIN's instructions end before this vaddr; data follows
# what the translation may rewrite, by the end of its path on the disc (lower case)
OWNED = ("/sysdir/boot.bin", "/sysdir/eboot.bin", "/param.sfo", "/start.dat", "/data.dat", ".tx2", ".pmf")


def run(*args):
    print("+", " ".join(args), flush=True)
    subprocess.run([sys.executable, "-X", "utf8", *args], cwd=ROOT, check=True)


def files(image):
    with image.open("rb") as f:
        out = {}
        for path, lba, size, _ in iso9660.listing(f):
            f.seek(lba * 2048)
            out[path.lower()] = f.read(size)
    return out


def changed_files():
    old, new = files(ROM), files(BUILD)
    if set(old) != set(new):
        raise SystemExit(f"the disc's file list changed: {sorted(set(old) ^ set(new))[:5]}")
    changed = [path for path in old if old[path] != new[path]]
    packs = [p for p in changed if p.rsplit("/", 1)[-1].startswith("tp") and p.endswith(".dat")]
    bad = [p for p in changed if p not in packs and not p.endswith(OWNED)]
    if bad:
        raise SystemExit(f"the build changed files it should not: {bad[:8]}")
    print(f"{len(changed)} files changed, all of them the translation's")


def code_writes():
    """Every changed instruction of BOOT.BIN is one of bootpatch's or holds the address of a relocated string."""
    with ROM.open("rb") as f:
        entry = next(e for e in iso9660.listing(f) if e[0].upper().endswith("/SYSDIR/BOOT.BIN"))
        f.seek(entry[1] * 2048)
        boot = f.read(entry[2])
    bank = boottext.boot(boot)
    texts = english.translations()
    for e in bank.entries:
        if not e.data and texts[e.id] is None:
            texts[e.id] = e.jp
    new = bootpatch.engine(insert.fields(bank, texts, compact=True))
    allowed = set()
    for start, end, _ in (bootpatch.DRAW, bootpatch.WIDTH, bootpatch.TABS, bootpatch.TAB_BRACKET,
                          bootpatch.SLOTS, bootpatch.SLOT_DRAW, bootpatch.BACKLOG_PUSH):
        allowed.update(range(start, end, 4))
    allowed.update(at for at, _, _ in bootpatch.BOXES)
    for e in bank.entries:
        for site in insert.references_of(e):
            allowed.update(at - bootpatch.TEXT_OFFSET for at in site)
    bad = [at for at in range(0, CODE_END, 4)
           if boot[at + bootpatch.TEXT_OFFSET:at + bootpatch.TEXT_OFFSET + 4]
           != new[at + bootpatch.TEXT_OFFSET:at + bootpatch.TEXT_OFFSET + 4] and at not in allowed]
    if bad:
        raise SystemExit(f"{len(bad)} instructions changed outside the patches, the first at {bad[0]:x}")
    print("BOOT.BIN's code changes only where bootpatch and the relocated strings say")


def main():
    run("tools/check.py")
    run("tools/batches.py", "lint")
    run("tools/build.py")
    changed_files()
    code_writes()
    if open_lines := [line for line in (ROOT / "docs/polish.md").read_text(encoding="utf-8").splitlines()
                      if line.lstrip().startswith("- [ ]")]:
        raise SystemExit(f"{len(open_lines)} lines of docs/polish.md are open")
    print("phase 7: ok")


if __name__ == "__main__":
    main()
