"""Phase 5. Build and cold-boot markers, verify relocation and gate measured windows."""
from hashlib import sha256
import subprocess
import sys

from PIL import Image

import archives
import build
import extract
import insert
import iso9660
import markers
from paths import ROOT, BUILD
from skill import SCRIPTS
from textbanks import walk
from textcodec import u32
import widths

QA = ROOT / "work/qa/markers"


def readback():
    wanted = {"/PSP_GAME/USRDIR/start.dat", "/PSP_GAME/SYSDIR/BOOT.BIN",
              "/PSP_GAME/PARAM.SFO", "/PSP_GAME/SYSDIR/EBOOT.BIN"}
    blobs = {}
    with BUILD.open("rb") as f:
        for name, sector, length, _ in iso9660.listing(f):
            if name in wanted:
                f.seek(sector*2048)
                blobs[name.rsplit("/",1)[1]] = f.read(length)
    if not blobs["EBOOT.BIN"].startswith(b"~PSP"):
        raise ValueError("unsigned executable")
    return blobs


def validate(blobs):
    files = archives.unpack_start(blobs["start.dat"])
    banks = extract.sources()
    texts = markers.generate(banks, files)
    if len(texts)!=15919:
        raise ValueError("unexpected marker population")
    for bank,name,writer in zip(banks, ("STORY","LOGIC","OCCULTFILE","KEYWORD","SELECTER"),
                                (insert.story,insert.profiles,insert.occult,insert.keywords,insert.fields)):
        if writer(bank,texts) != files[name+".DAT"]:
            raise ValueError(f"stale {name}")
    for bank,name in zip(banks[5:], ("BOOT.BIN","PARAM.SFO")):
        if insert.fields(bank,texts)!=blobs[name]:
            raise ValueError(f"stale {name}")
    # Re-walk every command of the relocated story. The tail varies with alignment.
    story = files["STORY.DAT"]
    # Final label ends in 0002 followed by up to 15 zero bytes.
    end = story.rindex(b"\xff\x04\x02\x00") + 4
    start = u32(story,0)
    labels = {u32(story,p+4):u32(story,p) for p in range(8,start,8)}
    messages = 0
    for pos,op,args in walk(story,start,end):
        if op==1 and labels.pop(pos)!=u32(args,0):
            raise ValueError(f"bad label at {pos:x}")
        messages += op==3
    if messages!=14228 or labels or len(story)-end>=16 or any(story[end:]):
        raise ValueError("incomplete story walk")
    for e in banks[0].entries:
        if e.box=="msg" and f"[5B]{e.pos:06X}[5D]" not in texts[e.id]:
            raise ValueError(f"no visible ID in {e.id}")
    print(f"{len(texts)} marked rows, {messages} messages, {u32(story,4)} relocated labels")
    widths.export(banks,texts,files,QA/"text.tsv")


def run(script,*args):
    subprocess.run([sys.executable,"-X","utf8",str(script),*args],cwd=ROOT,check=True)


def main():
    QA.mkdir(parents=True,exist_ok=True)
    build.build(marker=True)
    blobs = readback()
    validate(blobs)
    # Signing may change the wrapper. Cache the tour by the read-back payload.
    digest = sha256()
    for name in ("start.dat","BOOT.BIN","PARAM.SFO"):
        digest.update(blobs[name])
    for path in ("tools/marker_tour.py","tools/debug/warp.py","tools/debug/msgview.py"):
        digest.update((ROOT/path).read_bytes())
    stamp = QA/"verified.sha256"
    shots = {ROOT / layout[3] for layout in widths.layouts().values()}
    shots.update([QA/"viewer/v_glyphs.png",QA/"longest/end.png"])
    run(ROOT/"tools/smoke.py")
    if (not stamp.exists() or stamp.read_text()!=digest.hexdigest()
            or not all(p.exists() for p in shots)):
        run(ROOT/"tools/marker_tour.py")
    for shot in shots:
        with Image.open(shot) as image:
            if image.size!=(480,272) or image.convert("L").getextrema()[1]<100:
                raise ValueError(f"blank or non-native proof: {shot}")
    run(f"{SCRIPTS}/boxes.py",QA/"text.tsv",widths.BOXES)
    stamp.write_text(digest.hexdigest(),encoding="ascii")
    print(f"Marker gate passed with {len(shots)} proof shots")


if __name__=="__main__":
    main()
