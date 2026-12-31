"""Inspect and edit plain (EncryptSave = False) ULJS00035 save folders (tools/debug/save_layout.md).

Supports both Play Data (ULJS00035HDATA01..15/DATA.BIN, 0x2806c bytes) and System Data
(ULJS00035HDATA00/DATA.BIN, 0xA80 bytes). Always start from a game-written base save.

    python -X utf8 tools/debug/save.py info SAVE_DIR
    python -X utf8 tools/debug/save.py edit BASE_DIR OUT_DIR [--label N] [--chapter N]
        [--surname NAME] [--given NAME] [--title TEXT] [--playtime H:M:S]
        [--all-flags] [--unlock-sys] [--stress]
"""
import argparse
import shutil
import struct
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from paths import ROOT  # noqa: E402

PLAY_SIZE = 0x2806C    # ULJS00035HDATA01..15/DATA.BIN
SYS_SIZE = 0x0A80      # ULJS00035HDATA00/DATA.BIN

# Play Data (DATA.BIN) offsets: starts directly with GameState (vaddr 0x12d600, 0xD40 bytes)
OFF_HDR_HOURS = 0x000C     # u16 display playtime hours
OFF_HDR_MIN = 0x000E       # u8 display playtime minutes
OFF_HDR_SEC = 0x000F       # u8 display playtime seconds
OFF_HDR_FRAME = 0x0010     # u8 display playtime frames (0..59)
OFF_HDR_NAME = 0x0012      # char[44] Shift-JIS display player name
OFF_HDR_TITLE = 0x003E     # char[66] Shift-JIS display chapter title
OFF_STORY_FLAGS = 0x0082   # 0x800 bytes bitset (flags 0..1999, 3000..4299)
OFF_NAMES_BASE = 0x0882    # 32-byte slots (slot 8 = surname, slot 9 = given name)
NAME_SLOT_SURNAME = 8
NAME_SLOT_GIVEN = 9
NAME_STRIDE = 0x20
OFF_MENU_MASK = 0x0D0C     # u32 feature bitmask (bit 0=logic, bit 2=input, bit 3=menu)
OFF_CHAPTER = 0x0D12       # u8 chapter index (0..8)
OFF_LIVE_HOURS = 0x0D16    # u16 live playtime hours
OFF_LIVE_MIN = 0x0D18      # u8 live playtime minutes
OFF_LIVE_SEC = 0x0D19      # u8 live playtime seconds
OFF_LIVE_FRAME = 0x0D1A    # u8 live playtime frames

# NmsCtl 10 script contexts inside Play Data (vaddr 0x1274f8, 10 * 0x414 bytes)
OFF_CTX0 = 0xE0D8
CTX_STATE = 0x00           # u8 (1 = running commands)
CTX_SUBSTATE = 0x01        # u8
CTX_LABEL_ID = 0x08        # u32 STORY.DAT label id
CTX_LABEL_OFF = 0x0C       # u32 STORY.DAT byte offset of label
CTX_PC = 0x10              # u32 byte offset from label_off
CTX_FLAGS = 0x14           # u32

# System Data (ULJS00035HDATA00/DATA.BIN) offsets:
# 0x0000..0x0140: settings (vaddr 0x12d4c0), 0x0140..0x0A80: SystemData (vaddr 0x12cb44)
SYS_OFF_READ_PCT = 0x0105
SYS_OFF_DB_PCT = 0x0106
SYS_OFF_BGM_VOL = 0x0110
SYS_OFF_SE_VOL = 0x0111
SYS_OFF_DATA = 0x0140
SYS_OFF_READ_BITS = SYS_OFF_DATA + 0x000   # 0x800 bytes
SYS_OFF_FLAGS_2000 = SYS_OFF_DATA + 0x800  # 0x80 bytes (flags 2000..2999)
SYS_OFF_RANKS = SYS_OFF_DATA + 0x880       # 16 signed byte counters
SYS_OFF_FLAGS_4300 = SYS_OFF_DATA + 0x890  # 0x80 bytes (flags 4300+)
SYS_OFF_MAX_CHAPTER = SYS_OFF_DATA + 0x910 # u32 highest unlocked chapter

CHAPTER_TITLES = {
    0: "序章",
    1: "第零話　チェーンメール",
    2: "第一話　コックリさん",
    3: "第二話　鬼",
    4: "最終話　名前の無い駅",
    5: "霧崎編　さとるくん",
    6: "人見編　カシマレイコ",
    7: "ゆうか編　神隠し",
    8: "退魔師　犬童蘭子",
}

CHAPTER_TITLES_EN = {
    0: "Prologue",
    1: "Episode 0",
    2: "Episode 1",
    3: "Episode 2",
    4: "Finale",
    5: "Kirisaki",
    6: "Hitomi",
    7: "Yuuka",
    8: "Exorcist",
}


def chapter_for_label(label_id):
    if label_id < 10000:
        return 0
    ch = label_id // 10000
    return ch if 1 <= ch <= 8 else 0


def load_story_labels(start_dat=None, *, rom=None):
    """Return {label_id: byte_offset} from unpacked start.dat or directly from an ISO's start.dat."""
    if rom is not None:
        import iso9660
        with Path(rom).open("rb") as f:
            for p, lba, size, _ in iso9660.listing(f):
                if p.lower().endswith("/start.dat"):
                    f.seek(lba * 2048)
                    sd = f.read(size)
                    break
            else:
                raise RuntimeError(f"start.dat not found in {rom}")
    else:
        path = Path(start_dat) if start_dat else ROOT / "work/iso/PSP_GAME/USRDIR/start.dat"
        sd = path.read_bytes()
    cnt, = struct.unpack_from("<I", sd, 0)
    for i in range(cnt):
        nm = sd[4 + i * 24 : 4 + i * 24 + 16].split(b"\x00")[0].decode("ascii")
        o, s = struct.unpack_from("<II", sd, 4 + i * 24 + 16)
        if nm == "STORY.DAT":
            _, n = struct.unpack_from("<II", sd, o)
            return dict(struct.unpack_from("<II", sd, o + 8 + j * 8) for j in range(n))
    raise RuntimeError(f"STORY.DAT not found in {rom or path}")


def _set_cstr(buf, off, max_len, text, *, wide_latin=False):
    if wide_latin:
        import insert
        raw = insert.latin(text, wide=True)[: max_len - 1]
    else:
        raw = text.encode("cp932", errors="replace")[: max_len - 1]
    buf[off : off + max_len] = raw + b"\x00" * (max_len - len(raw))


def _get_cstr(data, off, max_len):
    raw = data[off : off + max_len]
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    return raw.decode("cp932", errors="replace")


def set_story_flag(buf, flag_id, val=1):
    if 0 <= flag_id < 0x800 * 8:
        b_off = OFF_STORY_FLAGS + (flag_id >> 3)
        bit = 1 << (flag_id & 7)
        if val:
            buf[b_off] |= bit
        else:
            buf[b_off] &= ~bit


def parse_playtime(spec):
    parts = [int(x) for x in spec.split(":")]
    if len(parts) != 3:
        raise ValueError(f"playtime must be H:M:S, got {spec!r}")
    return parts[0], parts[1], parts[2]


def edit_play_data(data, *, label=None, chapter=None, surname=None, given=None, title=None,
                   playtime=None, all_flags=False, stress=False, labels_map=None, rom=None, english=False):
    if len(data) != PLAY_SIZE:
        raise ValueError(f"expected play DATA.BIN of {PLAY_SIZE:#x} bytes, got {len(data):#x}")
    buf = bytearray(data)
    if stress:
        surname = surname or ("WWWWWWWW" if english else "ＷＷＷＷＷ")
        given = given or ("WWWWWWWW" if english else "ＷＷＷＷＷ")
        playtime = playtime or "999:59:59"
        all_flags = True
    if surname is not None:
        _set_cstr(buf, OFF_NAMES_BASE + NAME_SLOT_SURNAME * NAME_STRIDE, NAME_STRIDE, surname, wide_latin=english)
    if given is not None:
        _set_cstr(buf, OFF_NAMES_BASE + NAME_SLOT_GIVEN * NAME_STRIDE, NAME_STRIDE, given, wide_latin=english)
    if surname is not None or given is not None:
        if english:
            sur_t = surname if surname is not None else "Kazami"
            giv_t = given if given is not None else "Junya"
            _set_cstr(buf, OFF_HDR_NAME, 44, f"{giv_t} {sur_t}", wide_latin=False)
        else:
            cur_sur = _get_cstr(buf, OFF_NAMES_BASE + NAME_SLOT_SURNAME * NAME_STRIDE, NAME_STRIDE)
            cur_giv = _get_cstr(buf, OFF_NAMES_BASE + NAME_SLOT_GIVEN * NAME_STRIDE, NAME_STRIDE)
            _set_cstr(buf, OFF_HDR_NAME, 44, f"{cur_sur}　{cur_giv}")
    if playtime is not None:
        h, m, s = parse_playtime(playtime)
        struct.pack_into("<HBBB", buf, OFF_HDR_HOURS, h & 0xFFFF, m & 0xFF, s & 0xFF, 0)
        struct.pack_into("<HBBB", buf, OFF_LIVE_HOURS, h & 0xFFFF, m & 0xFF, s & 0xFF, 0)
    if all_flags:
        buf[OFF_STORY_FLAGS : OFF_STORY_FLAGS + 0x400] = b"\xFF" * 0x400
    if label is not None:
        lmap = labels_map if labels_map is not None else load_story_labels(rom=rom)
        if label not in lmap:
            raise ValueError(f"unknown STORY.DAT label {label}")
        loff = lmap[label]
        buf[OFF_CTX0 + CTX_STATE] = 1
        buf[OFF_CTX0 + CTX_SUBSTATE] = 0
        struct.pack_into("<IIII", buf, OFF_CTX0 + CTX_LABEL_ID, label, loff, 0, 0)
        if chapter is None:
            chapter = chapter_for_label(label)
    if chapter is not None:
        buf[OFF_CHAPTER] = chapter & 0xFF
        titles = CHAPTER_TITLES_EN if english else CHAPTER_TITLES
        if title is None and chapter in titles:
            title = titles[chapter]
    if title is not None:
        _set_cstr(buf, OFF_HDR_TITLE, 66, title)
    return bytes(buf)


def edit_sys_data(data, *, unlock=False):
    if len(data) != SYS_SIZE:
        raise ValueError(f"expected system DATA.BIN of {SYS_SIZE:#x} bytes, got {len(data):#x}")
    buf = bytearray(data)
    if unlock:
        buf[SYS_OFF_READ_PCT] = 100
        buf[SYS_OFF_DB_PCT] = 100
        buf[SYS_OFF_READ_BITS : SYS_OFF_READ_BITS + 0x800] = b"\xFF" * 0x800
        buf[SYS_OFF_FLAGS_2000 : SYS_OFF_FLAGS_2000 + 0x80] = b"\xFF" * 0x80
        buf[SYS_OFF_RANKS : SYS_OFF_RANKS + 0x10] = b"\x05" * 0x10
        buf[SYS_OFF_FLAGS_4300 : SYS_OFF_FLAGS_4300 + 0x80] = b"\xFF" * 0x80
        struct.pack_into("<I", buf, SYS_OFF_MAX_CHAPTER, 9)
    return bytes(buf)


def inspect_play(data):
    h, m, s, _ = struct.unpack_from("<HBBB", data, OFF_LIVE_HOURS)
    lbl, loff, pc, flg = struct.unpack_from("<IIII", data, OFF_CTX0 + CTX_LABEL_ID)
    return {
        "kind": "play",
        "size": len(data),
        "hdr_name": _get_cstr(data, OFF_HDR_NAME, 44),
        "hdr_title": _get_cstr(data, OFF_HDR_TITLE, 66),
        "surname": _get_cstr(data, OFF_NAMES_BASE + NAME_SLOT_SURNAME * NAME_STRIDE, NAME_STRIDE),
        "given": _get_cstr(data, OFF_NAMES_BASE + NAME_SLOT_GIVEN * NAME_STRIDE, NAME_STRIDE),
        "chapter": data[OFF_CHAPTER],
        "playtime": f"{h:02d}:{m:02d}:{s:02d}",
        "ctx0_state": data[OFF_CTX0 + CTX_STATE],
        "label_id": lbl,
        "label_off": loff,
        "pc": pc,
        "flags": flg,
    }


def inspect_sys(data):
    max_ch, = struct.unpack_from("<I", data, SYS_OFF_MAX_CHAPTER)
    return {
        "kind": "sys",
        "size": len(data),
        "read_pct": data[SYS_OFF_READ_PCT],
        "db_pct": data[SYS_OFF_DB_PCT],
        "max_chapter": max_ch,
        "flags2000_set": sum(bin(b).count("1") for b in data[SYS_OFF_FLAGS_2000 : SYS_OFF_FLAGS_2000 + 0x80]),
    }


def _find_bins(path):
    p = Path(path)
    if p.is_file():
        return [p]
    if (p / "DATA.BIN").is_file():
        return [p / "DATA.BIN"]
    return sorted(p.glob("ULJS00035HDATA*/DATA.BIN"))


def cmd_info(path):
    bins = _find_bins(path)
    if not bins:
        sys.exit(f"no DATA.BIN found under {path}")
    for b in bins:
        data = b.read_bytes()
        if len(data) == PLAY_SIZE:
            info = inspect_play(data)
            print(f"{b}: PLAY ({len(data):#x} B) ch={info['chapter']} lbl={info['label_id']}@{info['label_off']:#x}+{info['pc']:#x} "
                  f"name={info['surname']!r}/{info['given']!r} title={info['hdr_title']!r} time={info['playtime']}")
        elif len(data) == SYS_SIZE:
            info = inspect_sys(data)
            print(f"{b}: SYS  ({len(data):#x} B) read={info['read_pct']}% db={info['db_pct']}% "
                  f"max_ch={info['max_chapter']} flags2000={info['flags2000_set']}")
        else:
            print(f"{b}: UNKNOWN size {len(data):#x} B")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_info = sub.add_parser("info")
    p_info.add_argument("path")

    p_edit = sub.add_parser("edit")
    p_edit.add_argument("base", type=Path)
    p_edit.add_argument("out", type=Path)
    p_edit.add_argument("--label", type=int)
    p_edit.add_argument("--chapter", type=int)
    p_edit.add_argument("--surname")
    p_edit.add_argument("--given")
    p_edit.add_argument("--title")
    p_edit.add_argument("--playtime")
    p_edit.add_argument("--all-flags", action="store_true")
    p_edit.add_argument("--unlock-sys", action="store_true")
    p_edit.add_argument("--stress", action="store_true")
    p_edit.add_argument("--rom", type=Path)
    p_edit.add_argument("--english", action="store_true")

    a = ap.parse_args(argv)
    if a.cmd == "info":
        sys.exit(cmd_info(a.path))
    if a.base.is_dir():
        if a.out.exists():
            shutil.rmtree(a.out)
        shutil.copytree(a.base, a.out)
    else:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(a.base, a.out)
    bins = _find_bins(a.out)
    if not bins:
        sys.exit(f"no DATA.BIN found in {a.out}")
    for b in bins:
        raw = b.read_bytes()
        if len(raw) == PLAY_SIZE:
            edited = edit_play_data(
                raw, label=a.label, chapter=a.chapter, surname=a.surname, given=a.given,
                title=a.title, playtime=a.playtime, all_flags=a.all_flags, stress=a.stress,
                rom=a.rom, english=a.english,
            )
            b.write_bytes(edited)
        elif len(raw) == SYS_SIZE and (a.unlock_sys or a.stress):
            b.write_bytes(edit_sys_data(raw, unlock=True))
    cmd_info(a.out)


if __name__ == "__main__":
    main()
