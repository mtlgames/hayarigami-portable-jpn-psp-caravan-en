"""Dump the original PSP script. Never write over an existing translation."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import archives
import boottext
import check_rom
import iso9660
from paths import ROOT, ROM
import textbanks


SCRIPT = ROOT / "script"


def sources():
    check_rom.check()
    wanted = {"/PSP_GAME/USRDIR/start.dat", "/PSP_GAME/SYSDIR/BOOT.BIN", "/PSP_GAME/PARAM.SFO"}
    original = {}
    with ROM.open("rb") as f:
        for path, lba, size, _ in iso9660.listing(f):
            if path in wanted:
                f.seek(lba * 2048)
                original[path] = f.read(size)
    files = archives.unpack_start(original["/PSP_GAME/USRDIR/start.dat"])
    return [
        textbanks.Story(files["STORY.DAT"]),
        textbanks.logic(files["LOGIC.DAT"]),
        textbanks.occult(files["OCCULTFILE.DAT"]),
        textbanks.keyword(files["KEYWORD.DAT"]),
        textbanks.selecter(files["SELECTER.DAT"]),
        boottext.boot(original["/PSP_GAME/SYSDIR/BOOT.BIN"]),
        boottext.sfo(original["/PSP_GAME/PARAM.SFO"]),
    ]


def documents(banks, lang):
    docs = defaultdict(list)
    for bank in banks:
        for entry in bank.entries:
            key = bank.name
            if key == "story":
                key += f"_{entry.label // 10000:02d}"
            docs[key + ".json"].append(entry.row(lang))
    return docs


def dump(banks, lang, out):
    docs = documents(banks, lang)
    out.mkdir(parents=True, exist_ok=True)
    for name in docs:
        if (out / name).exists():
            raise FileExistsError(f"refusing to overwrite {out / name}, use --out for a fresh dump")
    for name, rows in docs.items():
        with (out / name).open("x", encoding="utf-8", newline="\n") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=SCRIPT)
    parser.add_argument("--lang", default="en", help="translation field name")
    args = parser.parse_args()
    dump(sources(), args.lang, args.out)
