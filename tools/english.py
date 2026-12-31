"""The English build: text, engine patches, textures and movies, put into the files tools/build.py rebuilds."""
import re
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha1

from PIL import Image

import archives
import batches
import bootpatch
import boottext
import gfx
import insert
import movies
import textbanks
from paths import ROOT

USR = "/PSP_GAME/USRDIR/"
BOOT = "/PSP_GAME/SYSDIR/BOOT.BIN"
SFO = "/PSP_GAME/PARAM.SFO"
CACHE = ROOT / "build/cache/gfx"
BANK_TAG = {"story": 0x01, "logic": 0x02, "occult": 0x03, "keyword": 0x04,
            "selecter": 0x05, "boot": 0x06, "sfo": 0x07}


def string_key(entry_id):
    bank, hex_off = entry_id.split(":", 1)
    return (BANK_TAG[bank] << 24) | int(hex_off, 16)


def write_exports():
    """Write build/text.tsv (id, group, jp, en) and build/strings.tsv (id, hex key) for qa_gate and textcover."""
    out_dir = ROOT / "build"
    out_dir.mkdir(parents=True, exist_ok=True)
    text_rows = ["id\tgroup\tjp\ten"]
    str_rows = ["# id\thex_key"]
    for _, _, entries in batches.docs():
        for e in entries:
            jp = (e["jp"] or "").replace("\t", " ").replace("\n", "\\n")
            en = (e["en"] or "").replace("\t", " ").replace("\n", "\\n")
            text_rows.append(f"{e['id']}\t{e['box']}\t{jp}\t{en}")
            str_rows.append(f"{e['id']}\t{string_key(e['id']):08X}")
    (out_dir / "text.tsv").write_text("\n".join(text_rows) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "strings.tsv").write_text("\n".join(str_rows) + "\n", encoding="utf-8", newline="\n")


def translations():
    """{id: the English as the build stores it}; None: the line stays as it is (codes alone)."""
    out = {}
    for _, _, entries in batches.docs():
        for e in entries:
            if e["en"]:
                out[e["id"]] = batches.fitted(e, e["en"])
            else:  # an empty English is meant: brackets and marks the English does without
                plain = batches.TOKEN.sub("", e["stored"])
                out[e["id"]] = None if plain.isascii() else ""
    return out


def banks_of(start, files):
    return [textbanks.Story(start["STORY.DAT"]), textbanks.logic(start["LOGIC.DAT"]),
            textbanks.occult(start["OCCULTFILE.DAT"]), textbanks.keyword(start["KEYWORD.DAT"]),
            textbanks.selecter(start["SELECTER.DAT"]), boottext.boot(bytes(files[BOOT])),
            boottext.sfo(bytes(files[SFO]))]


def text(start, files, temp):
    banks = banks_of(start, files)
    english = translations()
    insert.fonts(start)
    for bank in banks:
        for e in bank.entries:
            if not e.data and english[e.id] is None:
                english[e.id] = e.jp
    writers = (insert.story, insert.profiles, insert.occult, insert.keywords, insert.fields)
    for bank, writer in zip(banks, writers):
        name = "OCCULTFILE.DAT" if bank.name == "occult" else bank.name.upper() + ".DAT"
        start[name] = writer(bank, english, compact=True)
        print(f"{name} {len(bank.raw)} -> {len(start[name])}")
    boot = bootpatch.engine(insert.fields(banks[5], english, compact=True))
    files[BOOT] = boot
    files["/PSP_GAME/SYSDIR/EBOOT.BIN"] = insert.signed(boot, temp)
    files[SFO] = insert.fields(banks[6], english, compact=True)


def texture(job):
    """The English picture in the original's format. Quantising is slow: the result is kept by its inputs."""
    path, raw = job
    key = sha1(path.read_bytes() + raw + (ROOT / "tools/gfx.py").read_bytes()).hexdigest()
    done = CACHE / f"{key}.tx2"
    if not done.is_file():
        with Image.open(path) as picture:
            done.write_bytes(gfx.encode(picture.convert("RGBA"), raw))
    return done.read_bytes()


def textures(start, files):
    index = gfx.index()
    jobs = [(path, index[name][0][1], index[name]) for name, path in gfx.english().items()]
    CACHE.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(gfx.JOBS) as pool:
        done = list(pool.map(texture, [(path, raw) for path, raw, _ in jobs]))
    packs = {}
    for (_, _, copies), new in zip(jobs, done):
        for where, raw in copies:
            if where[0] == "file":
                files[where[1]] = new
            elif where[0] == "start":
                start[where[1]] = new
            else:
                packs.setdefault(where[1], {})[where[2]] = new
    for path, changed in packs.items():
        images, padding = archives.unpack_tp(files[path])
        for number, new in changed.items():
            # a picture is stored once with its padding; keep the slot's length
            tex_id, old = images[number]
            images[number] = (tex_id, new[:len(old)].ljust(len(old), b"\0"))
        files[path] = bytes(archives.pack_tp(images, padding))
    print(f"{len(jobs)} textures, {len(packs)} packs")


def make(files, temp):
    archive = USR + "start.dat"
    start = archives.unpack_start(files[archive])
    textures(start, files)
    text(start, files, temp)
    files[archive] = bytes(archives.pack_start(start))
    for path, movie in movies.files().items():
        files[path] = movie.read_bytes()
    write_exports()
