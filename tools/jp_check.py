"""Leftover-Japanese and signed-EBOOT gate for the built English PSP ISO (runs $SKILL/scripts/jp_left.py).

    python -X utf8 tools/jp_check.py

Unpacks start.dat, BOOT.BIN, EBOOT.BIN, and /PSP_GAME/PARAM.SFO from build/hayarigami_portable_en.iso, verifies
EBOOT.BIN is a signed ~PSP binary matching BOOT.BIN, and scans every live string in all 7 text banks (BOOT.BIN,
PARAM.SFO, STORY.DAT, LOGIC.DAT, OCCULTFILE.DAT, KEYWORD.DAT, SELECTER.DAT) via jp_left.py --sjis --slots --dbcs
--kanji-runs --min 2 plus UTF-8 checks. Exits 0 only when 0 live Japanese runs remain."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import archives
import boottext
import iso9660
import textbanks
import textcodec
from paths import BUILD, ROOT
from skill import SCRIPTS

JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff\uff66-\uff9f]")
PY = [sys.executable, "-X", "utf8"]
JP_LEFT = str(Path(SCRIPTS) / "jp_left.py")


def read_iso_members(iso_path):
    wanted = {
        "/PSP_GAME/USRDIR/start.dat": "start.dat",
        "/PSP_GAME/SYSDIR/BOOT.BIN": "BOOT.BIN",
        "/PSP_GAME/SYSDIR/EBOOT.BIN": "EBOOT.BIN",
        "/PSP_GAME/PARAM.SFO": "PARAM.SFO",
    }
    out = {}
    with iso_path.open("rb") as f:
        for path, lba, size, _ in iso9660.listing(f):
            for key, name in wanted.items():
                if path.upper() == key.upper():
                    f.seek(lba * 2048)
                    out[name] = f.read(size)
    if set(out) != set(wanted.values()):
        raise RuntimeError(f"missing ISO members: {set(wanted.values()) - set(out)}")
    return out


def verify_eboot(boot, eboot, tmp):
    if not eboot.startswith(b"~PSP"):
        raise SystemExit("FAIL: EBOOT.BIN is not a signed ~PSP executable")
    import pyeboot
    eb, dec = tmp / "EBOOT.BIN", tmp / "EBOOT.DEC.ELF"
    eb.write_bytes(eboot)
    if not pyeboot.decrypt(str(eb), str(dec)) or dec.read_bytes() != boot:
        raise SystemExit("FAIL: decrypted EBOOT.BIN does not match BOOT.BIN")


def run_jp_left(data_path, slots_path, label, extra=()):
    cmd = [*PY, JP_LEFT, str(data_path), "--sjis", "--slots", str(slots_path), "--dbcs", "--kanji-runs", "--min", "2", *extra]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout + r.stderr).strip()
    print(f"== jp_left {label}: {'ok' if r.returncode == 0 else 'FAIL'} ({out.splitlines()[-1] if out else ''})")
    if r.returncode != 0:
        print(out)
        return False
    return True


def check_boot(boot, tmp):
    """Build exact live string slots in the patched BOOT.BIN (excluding metric/debug/sdk_sample data entries)."""
    refs = boottext.references(boot)
    skip_boxes = {"metric", "debug"}
    data_addrs = {0x68a10, 0x68ac8, 0x68c08, 0x68ea4, 0x6984c, 0x69abc}
    slots = []
    for target, sites in sorted(refs.items()):
        if (0x68a00 <= target <= 0x6af00 or target == 0xa3ce4) and target not in data_addrs:
            if target < len(boot):
                if any(lo <= target <= hi for lo, hi, box in boottext.GROUPS if box not in skip_boxes):
                    off = target + 2 if boot[target] == 0x3E else target
                    slots.append((sites[0][0], off))
    for pos in range(0xA8348, 0xA8348 + 240, 24):
        slots.append((pos, pos))

    boot_path = tmp / "BOOT.BIN"
    slots_path = tmp / "boot_slots.txt"
    boot_path.write_bytes(boot)
    slots_path.write_text("\n".join(f"{s:X} {t:X}" for s, t in slots) + "\n", encoding="utf-8")
    # Limit to loaded code+data segments (0..0xAE6FF); ELF relocation tables follow after 0xAE700
    ok = run_jp_left(boot_path, slots_path, "BOOT.BIN", extra=("--range", "0-AE6FF"))

    for pos in (0x6B73C, 0x6B754, 0x6B774, 0x6B798, 0x6B8EC, 0x6B920):
        s = boot[pos : boot.index(0, pos)].decode("utf-8")
        if JP_RE.search(s):
            print(f"FAIL: UTF-8 Japanese left in BOOT.BIN at 0x{pos:x}: {s!r}")
            ok = False
    return ok


def check_sfo(sfo):
    bank = boottext.sfo(sfo)
    for e in bank.entries:
        if JP_RE.search(e.jp):
            print(f"FAIL: Japanese left in PARAM.SFO TITLE: {e.jp!r}")
            return False
    print(f"== jp_left PARAM.SFO: ok ({bank.entries[0].jp!r})")
    return True


def check_live_strings(name, strings, tmp):
    """Pack live un-inverted NUL-terminated strings into a buffer and scan via jp_left.py --sjis --slots --dbcs."""
    buf = bytearray()
    slots = []
    for raw_s in strings:
        if not raw_s:
            continue
        off = len(buf)
        buf.extend(raw_s)
        buf.append(0)
        slots.append((off, off))
    p = tmp / f"{name}_live.bin"
    s = tmp / f"{name}_slots.txt"
    p.write_bytes(buf)
    s.write_text("\n".join(f"{a:X} {b:X}" for a, b in slots) + "\n", encoding="utf-8")
    return run_jp_left(p, s, f"{name} ({len(slots)} strings)")


def live_logic(raw):
    """Extract every live NUL-terminated string from built LOGIC.DAT (profiles + 48-byte topic records)."""
    out = []
    for _, start, end, _ in textbanks.sections(raw):
        first = textcodec.u32(raw, start + 16)
        refs = sorted({textcodec.u32(raw, p) for p in range(start + 16, first, 4) if textcodec.u32(raw, p)})
        for a, b in zip(refs, refs[1:] + [end]):
            count = textcodec.u16(raw, a + 2)
            # Profile block: u16 id, u16 line_count, then line_count NUL-terminated inverted strings
            if 1 <= count <= 8 and raw[a + 4 : a + 5] != b"\x00" and (b - a) < 1200:
                p = a + 4
                ok = True
                lines = []
                for _ in range(count):
                    nul = raw.find(b"\0", p, b)
                    if nul < 0:
                        ok = False
                        break
                    lines.append(raw[p:nul].translate(textcodec.INVERT))
                    p = nul + 1
                if ok and (b - p) < 4:
                    out.extend(lines)
                    continue
            # Topic table: 48-byte records, string at +6 (NUL-terminated inside 46-byte slot)
            for pos in range(a + 6, b, 48):
                nul = raw.find(b"\0", pos, min(pos + 46, b))
                if nul > pos:
                    out.append(raw[pos:nul].translate(textcodec.INVERT))
    return out


def live_occult(raw):
    """Extract every live NUL-terminated title + body line from built OCCULTFILE.DAT."""
    out = []
    for _, start, end, _ in textbanks.sections(raw):
        # Title at start+8 (70-byte slot)
        nul = raw.find(b"\0", start + 8, start + 78)
        if nul > start + 8:
            out.append(raw[start + 8 : nul].translate(textcodec.INVERT))
        # Body lines starting at start+92
        line_count = textcodec.u16(raw, start + 6)
        p = start + 92
        for _ in range(line_count):
            nul = raw.find(b"\0", p, end)
            if nul < 0:
                break
            out.append(raw[p:nul].translate(textcodec.INVERT))
            p = nul + 1
    return out


def live_keyword(raw):
    """Extract every live keyword string from built KEYWORD.DAT (plain SJIS/ASCII, not inverted)."""
    out = []
    n = textcodec.u32(raw, 0)
    for p in range(4, 4 + 28 * n, 28):
        for off, sz_off in ((4, 2), (16, 12), (20, 14)):
            ptr = textcodec.u32(raw, p + off)
            sz = textcodec.u16(raw, p + sz_off)
            if sz:
                out.append(raw[ptr : ptr + sz].split(b"\0", 1)[0])
    return out


def live_selecter(raw):
    """Extract every live chapter title and short save title from built SELECTER.DAT."""
    out = []
    for e in textbanks.selecter(raw).entries:
        if not e.data:
            nul = raw.find(b"\0", e.start, e.end + 1)
            out.append(raw[e.start : nul if nul >= 0 else e.end].translate(textcodec.INVERT))
    return out


def check_story(raw, tmp):
    """Extract every live text run (0003 messages, 0323/03e9/0579 slots, logic prompts) from built STORY.DAT,
    NUL-separate them into a clean stream, and scan with jp_left.py --sjis --slots --dbcs --kanji-runs --min 2."""
    # Walk built STORY.DAT messages + arg-text opcodes
    start = textcodec.u32(raw, 0)
    end = raw.rindex(b"\xff\x04\x02\x00") + 4
    buf = bytearray()
    slots = []

    def add_run(b):
        if not b:
            return
        plain = b.translate(textcodec.INVERT)
        # Strip 2-byte banner prefix [1-scale, shift+1] if present
        if len(plain) >= 2 and 1 <= plain[0] <= 7:
            plain = plain[2:]
        off = len(buf)
        buf.extend(plain.rstrip(b"\0"))
        buf.append(0)
        slots.append((off, off))

    in_msg = False
    for pos, op, args in textbanks.walk(raw, start, end):
        if op is None:
            if in_msg:
                add_run(args)
        elif op == 3:
            in_msg = True
        elif op == 4:
            in_msg = False
        elif op in textcodec.ARG_TEXT:
            hdr_len = textcodec.ARG_TEXT[op][1]
            add_run(args[hdr_len:])
        elif op == 0xD0 and args:  # ruby text
            add_run(args[1 : 1 + args[0]])

    p = tmp / "STORY_LIVE.bin"
    s = tmp / "story_slots.txt"
    p.write_bytes(buf)
    s.write_text("\n".join(f"{a:X} {b:X}" for a, b in slots) + "\n", encoding="utf-8")
    return run_jp_left(p, s, f"STORY.DAT ({len(slots)} runs)")


def main():
    if not BUILD.is_file():
        raise SystemExit(f"missing built ISO: {BUILD}")
    members = read_iso_members(BUILD)
    start = archives.unpack_start(members["start.dat"])
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        verify_eboot(members["BOOT.BIN"], members["EBOOT.BIN"], tmp)
        ok = True
        ok &= check_boot(members["BOOT.BIN"], tmp)
        ok &= check_sfo(members["PARAM.SFO"])
        ok &= check_story(start["STORY.DAT"], tmp)
        ok &= check_live_strings("LOGIC.DAT", live_logic(start["LOGIC.DAT"]), tmp)
        ok &= check_live_strings("OCCULTFILE.DAT", live_occult(start["OCCULTFILE.DAT"]), tmp)
        ok &= check_live_strings("KEYWORD.DAT", live_keyword(start["KEYWORD.DAT"]), tmp)
        ok &= check_live_strings("SELECTER.DAT", live_selecter(start["SELECTER.DAT"]), tmp)
    if not ok:
        raise SystemExit(1)
    print("jp_check: ok (0 live Japanese runs across all 7 banks + signed EBOOT verified)")


if __name__ == "__main__":
    main()
