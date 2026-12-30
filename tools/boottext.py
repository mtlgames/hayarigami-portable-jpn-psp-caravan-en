"""System UI from the original BOOT.BIN ELF (the plain copy of EBOOT)."""
from collections import defaultdict
from struct import unpack_from

from textbanks import Bank
from textcodec import decode, u16, u32


def references(raw):
    """Map file offset -> sites from PSP R_MIPS_32 and paired HI16/LO16 relocations."""
    refs = defaultdict(list)
    ph = u32(raw, 28)
    segments = [u32(raw, ph + i * u16(raw, 42) + 4) for i in range(u16(raw, 44))]
    for i in range(u16(raw, 48)):
        sh = u32(raw, 32) + i * u16(raw, 46)
        if u32(raw, sh + 4) != 0x700000a0:
            continue
        start, size = unpack_from("<II", raw, sh + 16)
        pending = []
        for p in range(start, start + size, 8):
            offset, info = unpack_from("<II", raw, p)
            at = segments[info >> 8 & 255] + offset
            base = segments[info >> 16 & 255]
            kind = info & 255
            if kind == 2:
                refs[base + u32(raw, at)].append((at,))
            elif kind == 5:
                pending.append((base, at))
            elif kind == 6:
                low, = unpack_from("<h", raw, at)
                for high_base, high in pending:
                    if high_base != base:
                        raise ValueError(f"mismatched relocation at {p:x}")
                    refs[base + (u16(raw, high) << 16) + low].append((high, at))
                pending.clear()
    return refs


# Inclusive ranges of string starts. The intervening code pointers, floats,
# paths and printf diagnostics in .rodata are not player-facing strings.
GROUPS = (
    (0x68a00, 0x68a08, "dialog"),
    (0x68a10, 0x68a10, "metric"),
    (0x68a28, 0x68a28, "dialog"),
    (0x68ac8, 0x68ac8, "metric"),
    (0x68ae8, 0x68b00, "shortcut"),
    (0x68c08, 0x68c08, "metric"),
    (0x68ca0, 0x68cb0, "bracket"),
    (0x68d30, 0x68d30, "menu"),
    (0x68d50, 0x68d8c, "name_menu"),
    (0x68d94, 0x68db0, "dialog"),
    (0x68e10, 0x68e10, "dialog"),
    (0x68e4c, 0x68e60, "scenario"),
    (0x68e94, 0x68e94, "dialog"),
    (0x68ea4, 0x68ea4, "debug"),
    (0x690bc, 0x69138, "shortcut"),
    (0x69224, 0x69294, "drama_title"),
    (0x692a4, 0x69544, "drama_body"),
    (0x6960c, 0x6960c, "sharing"),
    (0x6977c, 0x697a0, "digit"),
    (0x697cc, 0x697e8, "database"),
    (0x697f0, 0x69808, "name_menu"),
    (0x69820, 0x69844, "name_menu"),
    (0x6984c, 0x6984c, "metric"),
    (0x69850, 0x69870, "name_menu"),
    (0x698cc, 0x69988, "logic_menu"),
    (0x69abc, 0x69abc, "metric"),
    (0x69b1c, 0x69b24, "logic_menu"),
    (0x6a6f8, 0x6a718, "save"),
    (0x6a734, 0x6ad3c, "save"),
    (0x6ad6c, 0x6ade4, "save"),
    (0x6ae08, 0x6ae20, "save"),
    (0x6ae54, 0x6ae6c, "save"),
    (0xa3ce4, 0xa3ce4, "sharing"),
)


def boot(raw):
    refs = references(raw)
    bank = Bank("boot", raw)
    for first, last, box in GROUPS:
        if first not in refs or last not in refs:
            raise ValueError(f"missing UI reference at {first:x}..{last:x}")
        for pos in sorted(p for p in refs if first <= p <= last):
            stop = raw.index(0, pos)
            # '>' followed by an x-offset byte. 0A here is not a line break.
            start = pos + 2 if raw[pos] == 0x3e else pos
            text = decode(raw[start:stop], plain=True)
            notes = ""
            if start != pos:
                notes = f"Preserve prefix {raw[pos:start].hex()}"
            elif box == "metric":
                notes = "Font measurement sample"
            elif box == "debug":
                notes = "Sound debug display"
            bank.add(box, pos, start, stop, text, ptr=refs[pos], notes=notes,
                     data=box in ("metric", "debug"))
    # Sony's savedata utility uses UTF-8. Keep SDK example game descriptions
    # separate from the prompts that could appear in the player's save UI.
    for pos in (0x6b73c, 0x6b754, 0x6b774, 0x6b798, 0x6b81c, 0x6b82c,
                0x6b8a4, 0x6b8b4, 0x6b8ec, 0x6b920):
        stop = raw.index(0, pos)
        sample = 0x6b81c <= pos <= 0x6b8b4
        bank.add("sdk_sample" if sample else "save_utf8", pos, pos, stop,
                 raw[pos:stop].decode("utf-8"), ptr=refs[pos], data=sample,
                 notes="SDK example save" if sample else "PSP savedata UTF-8")
    # Only the base has a relocation. A 16-byte field precedes two pointers.
    base = 0xa8348
    for pos in range(base, base + 240, 24):
        stop = raw.index(0, pos, pos + 16)
        bank.add("pause_menu", pos, pos, stop, decode(raw[pos:stop], plain=True),
                 limit=15, ptr=refs[base], notes=f"Table index {(pos - base) // 24}")
    bank.entries.sort(key=lambda e: e.pos)
    return bank


def sfo(raw):
    """Main game metadata only. Do not modify the separate PSP firmware updater."""
    bank = Bank("sfo", raw)
    keys, values, count = unpack_from("<III", raw, 8)
    for p in range(20, 20 + 16 * count, 16):
        key, fmt, length, capacity, off = unpack_from("<HHIII", raw, p)
        if raw[keys + key:raw.index(0, keys + key)] == b"TITLE":
            pos = values + off
            stop = raw.index(0, pos, pos + capacity)
            if fmt != 0x204 or stop - pos + 1 != length:
                raise ValueError("invalid SFO title")
            bank.add("xmb_title", pos, pos, stop, raw[pos:stop].decode("utf-8"),
                     limit=capacity - 1, ptr=[p + 12], notes="UTF-8, update length at pointer - 8")
    return bank
