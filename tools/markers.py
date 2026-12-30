"""Build a disposable ID image without changing the translation documents."""
from collections import Counter
import re

import archives
import boottext
import insert
import textbanks
from textcodec import TOKEN

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PHRASE = " The quick brown fox jumps over the lazy dog. "


def code(n, length=2):
    return "".join(ALPHABET[n//(36**i)%36] for i in reversed(range(length)))


def fill(prefix, widths, limit, chars=64):
    used = sum(widths[c] for c in prefix)
    for c in PHRASE:
        if len(prefix) >= chars or used + widths[c] > limit:
            break
        used += widths[c]
        prefix += c
    return prefix.rstrip()


def story_marker(e, tag, widths):
    result = []
    pending = True
    choice = False
    indent = 0
    rows = 1 + e.jp.count("[n]") + e.jp.count("[w]") + e.jp.count("[choice:")
    cap = max(8, 280 // rows)
    # Retain branch metadata, timed commands, slot references and every page wait.
    # Ruby/keyword/name runs are replaced along with the Japanese they annotate.
    for i, part in enumerate(TOKEN.split(e.jp)):
        if i % 2:
            if part.startswith("choice:"):
                choice = pending = True
            elif part == "/choice":
                choice = False
            elif part in ("p","w","n","e"):
                pending, indent = True, 0
            elif part.startswith(("c:00d2:", "c:00d6:")):
                indent += int.from_bytes(bytes.fromhex(part[7:])[:2], "little")
            if part.startswith(("rb:", "/rb", "|")):
                continue
            if not part.startswith(("var:", "name:")):
                result.append("["+part+"]")
                continue
        elif not part.strip():
            continue
        if pending:
            if e.box == "logic_prompt":
                result.append(tag+" fox")
            else:
                width = 284 if choice else 426
                line = fill("["+tag+"]", widths, min(width, 426-indent), cap)
                result.append(line.translate(str.maketrans({"[":"[5B]", "]":"[5D]"})))
            pending = False
    return "".join(result)


def ui_marker(e, tag, widths):
    if e.box == "digit":
        return str((e.pos-0x6977c)//4)
    if e.box == "save_utf8":
        return tag + " Test" + " %s"*e.jp.count("%s")
    if e.box == "xmb_title":
        return "[XMB] Hayarigami Portable"
    if e.box == "name_default" or e.pos in (0x68d78,0x68d8c):
        return tag+"x"
    if e.box in ("logic_profile","occult_body"):
        limit = 396 if e.box=="occult_body" else 366
        return "[n]".join(fill(tag+code(i),widths,limit,31) for i,_ in enumerate(e.jp.split("[n]")))
    if e.box == "drama_body" or "[0A]" in e.jp:
        sep = "\r\n" if e.box=="drama_body" else "\n"
        lines = e.jp.split("[0D][0A]" if len(sep)==2 else "[0A]")
        return sep.join(fill(tag+code(i),widths,242,min(25,len(s))) if len(s)>=4 else tag[:1]
                        for i,s in enumerate(lines))
    if "%s" in e.jp:
        return tag[:1]+"%s"*e.jp.count("%s")
    cap = e.limit//2 if e.limit else (e.end-e.start)//2 if e.bank=="boot" else 31
    budget = {"keyword":74,"logic_topic":280,"logic_slot":182,"occult_title":220,
              "chapter_title":230,"name_prompt":200,"pause_menu":116,
              "drama_title":166,"logic_menu":114,"name_menu":96,"shortcut":139}.get(e.box,380)
    return fill(tag[:cap], widths, budget, cap)


def generate(banks, files):
    a = insert.advances(files,"A",80)
    b = insert.advances(files,"B",100)
    seq = Counter()
    texts = {}
    for bank in banks:
        for e in bank.entries:
            if e.data:
                continue
            seq[e.box] += 1
            tag = code(seq[e.box])
            if e.box in ("msg","logic_prompt"):
                texts[e.id] = story_marker(e, f"{e.pos:06X}", a)
            else:
                if e.bank == "boot":
                    tag = tag[::-1]
                face = a if e.box in ("logic_slot","logic_profile","logic_topic","name_prompt",
                                      "logic_menu","keyword","drama_body","pause_menu") else b
                texts[e.id] = ui_marker(e, tag, face)
            if not texts[e.id]:
                raise ValueError(f"empty marker {e.id}")
    return texts


def make(files, temp):
    archive = "/PSP_GAME/USRDIR/start.dat"
    boot = "/PSP_GAME/SYSDIR/BOOT.BIN"
    sfo = "/PSP_GAME/PARAM.SFO"
    start = archives.unpack_start(files[archive])
    banks = [textbanks.Story(start["STORY.DAT"]), textbanks.logic(start["LOGIC.DAT"]),
             textbanks.occult(start["OCCULTFILE.DAT"]), textbanks.keyword(start["KEYWORD.DAT"]),
             textbanks.selecter(start["SELECTER.DAT"]), boottext.boot(bytes(files[boot])),
             boottext.sfo(bytes(files[sfo]))]
    insert.fonts(start)
    texts = generate(banks, start)
    for bank, writer in zip(banks, (insert.story, insert.profiles, insert.occult, insert.keywords, insert.fields)):
        name = "OCCULTFILE.DAT" if bank.name=="occult" else bank.name.upper()+".DAT"
        start[name] = writer(bank, texts)
        print(f"{name} {len(bank.raw)} -> {len(start[name])}")
    files[archive] = archives.pack_start(start)
    files[boot] = insert.fields(banks[5], texts)
    files["/PSP_GAME/SYSDIR/EBOOT.BIN"] = insert.signed(files[boot], temp)
    files[sfo] = insert.fields(banks[6], texts)
    print(f"{len(texts)} markers, {len(files[archive])} bytes in start.dat")
    return texts
