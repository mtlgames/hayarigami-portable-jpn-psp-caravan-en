"""English PSP encoding and relocation. Inputs are original parsed banks, indexed by stable ID."""
import re
from struct import pack_into, unpack_from
from pathlib import Path

from textcodec import ARG_TEXT, INVERT, TOKEN, command, encode_control, pad, u16, u32
from textbanks import sections


def alias(c):
    # Unassigned SJIS row. Skip 7f so the script reader accepts the pair.
    n = ord(c) - 32
    if not 0 <= n < 95:
        raise ValueError(f"not printable ASCII: {c!r}")
    return bytes((0x86, 0x40 + n + (n >= 63)))


def latin(text, *, wide=True, invert=False):
    raw = b"".join(alias(c) if wide or c == ">" else c.encode("ascii") for c in text)
    return raw.translate(INVERT) if invert else raw


def fonts(files):
    for face, size in (("A", 24), ("B", 16)):
        stem = "FONT" + face
        table, trims, bitmap = (bytearray(files[stem + ext]) for ext in (".FNT", ".FTD", ".FTX"))
        for i in range(95):
            lead, trail = alias(chr(i + 32))
            off = 2 + 2 * (95 + (lead - 129) * 192 + trail - 64)
            gid = u16(table, 2 + 2*i)
            if u16(table, off) != 65535 or gid != (95 if i == 14 else i):
                raise ValueError("unexpected font map")
            pack_into("<H", table, off, gid)
        # Normal spaces have a hardcoded advance. Give their aliases a real bearing.
        pack_into("<bb", trims, 2, 0, 14 if face == "A" else 8)
        # The native backslash is a yen sign (a missing glyph in B). Mirror slash.
        stride = size * size // 2
        src = 0x410 + (ord("/") - 32) * stride
        dst = 0x410 + (ord("\\") - 32) * stride
        for y in range(0, stride, size // 2):
            row = bitmap[src+y:src+y+size//2]
            bitmap[dst+y:dst+y+size//2] = bytes((x >> 4) | ((x & 15) << 4) for x in reversed(row))
        left, right = unpack_from("<bb", trims, 2 + 2*(ord("/")-32))
        pack_into("<bb", trims, 2 + 2*(ord("\\")-32), right, left)
        # The original tilde sits against the top edge, indistinct at 80%.
        # Two connected waves with a dark outline, centred on the x-height.
        wave = [0, -1, -2, -2, -1, 0, 1, 2, 2, 1, 0]
        dst = 0x410 + 94 * stride
        for y in range(size):
            row = []
            for x in range(size):
                d = min(abs(y-size//2-dy) + abs(x-2-i) for i,dy in enumerate(wave))
                row.append(15 if d == 0 else 11 if d == 1 else 3 if d == 2 else 0)
            off = dst+y*size//2
            bitmap[off:off+size//2] = bytes(a + (b<<4) for a,b in zip(row[::2],row[1::2]))
        pack_into("<bb", trims, 2+2*94, 0, size-15)
        for ext, data in zip((".FNT", ".FTD", ".FTX"), (table, trims, bitmap)):
            files[stem+ext] = bytes(data)


def advances(files, face, percent):
    trims = files["FONT"+face+".FTD"]
    cell = 24 if face == "A" else 16
    def scale(value):
        return int(value * percent / 100)
    result = {}
    for i in range(95):
        glyph = u16(files["FONT"+face+".FNT"], 2 + 2*i)
        l, r = unpack_from("<bb", trims, 2 + 2*glyph)
        result[chr(32+i)] = scale(cell) - scale(l) - scale(r)
    result[" "] = 8
    return result


def message(text, slots, wide=False):
    out = bytearray()
    # literal square brackets in the text are escaped in the translation
    def run(s):
        return pad(latin(s.replace("[5B]", "[").replace("[5D]", "]"), wide=wide, invert=True))
    cursor = 0
    for token in TOKEN.finditer(text):
        out += run(text[cursor:token.start()])
        out += encode_control(token[1], slots)
        cursor = token.end()
    return bytes(out + run(text[cursor:]))


def story(bank, texts):
    slots = {}
    for e in bank.entries:
        if e.box in ("msg", "logic_prompt", "residue"):
            continue
        op = u16(bank.raw, e.pos+2)
        header = bank.raw[e.pos+4:e.pos+4+ARG_TEXT[op][1]]
        raw = latin(texts[e.id], invert=True) + b"\0"
        slots[e.pos] = command(op, header + (pad(raw, 2) if op == 0x579 else raw))

    # Label commands lie between messages. Relocate them as we copy each gap.
    labels = sorted((u32(bank.raw, p), p) for p in range(12, u32(bank.raw, 0), 8))
    out = bytearray()
    cursor = idx = 0
    def gap(end):
        nonlocal cursor, idx
        delta = len(out) - cursor
        out.extend(bank.raw[cursor:end])
        while idx < len(labels) and labels[idx][0] < end:
            old, field = labels[idx]
            if old < cursor or u16(out, old+delta+2) != 1:
                raise ValueError(f"lost label at {old:x}")
            pack_into("<I", out, field, old+delta)
            idx += 1
        cursor = end
    for e in bank.entries:
        if e.data or e.start < cursor:
            continue
        gap(e.start)
        if e.pos in slots:
            out.extend(slots[e.pos])
        else:
            out.extend(message(texts[e.id], slots, e.box == "logic_prompt"))
        cursor = e.end
    gap(len(bank.raw)-12)
    return pad(bytes(out), 16)


def fixed(out, offset, size, data):
    if len(data) >= size:
        raise ValueError(f"{len(data)} bytes at {offset:x}, field only holds {size-1}")
    out[offset:offset+size] = data.ljust(size, b"\0")


def profiles(bank, texts):
    """Relocate both the section index and each diagram's internal pointer array."""
    raw = bank.raw
    entries = {e.start:e for e in bank.entries}
    out = bytearray(raw[:4+8*u32(raw, 0)])
    for _, start, end, ptr in sections(raw):
        base = len(out)
        pack_into("<I", out, ptr, base)
        first = u32(raw, start+16)
        out += raw[start:first]
        refs = {}
        for p in range(start+16, first, 4):
            if target := u32(raw, p):
                refs.setdefault(target, []).append(base + p-start)
        offsets = sorted(refs)
        for a,b in zip(offsets, offsets[1:] + [end]):
            for p in refs[a]:
                pack_into("<I", out, p, len(out))
            if e := entries.get(a+4):
                lines = texts[e.id].split("[n]")
                if not 2 <= len(lines) <= 5:
                    raise ValueError(e.id)
                out += raw[a:a+2] + len(lines).to_bytes(2, "little")
                out += pad(b"".join(latin(line, invert=True)+b"\0" for line in lines))
            else:
                offset = len(out)
                out += raw[a:b]
                for pos in range(a+6, b, 48):
                    if e := entries.get(pos):
                        fixed(out, offset+pos-a, 46, latin(texts[e.id], invert=True))
    return pad(bytes(out), 16)


def occult(bank, texts):
    raw = bank.raw
    entries = {e.start:e for e in bank.entries}
    out = bytearray(raw[:4+8*u32(raw, 0)])
    for _, start, end, ptr in sections(raw):
        base = len(out)
        pack_into("<I", out, ptr, base)
        out += raw[start:start+92]
        fixed(out, base+8, 70, latin(texts[entries[start+8].id], invert=True))
        lines = texts[entries[start+92].id].split("[n]")
        pack_into("<H", out, base+6, len(lines))
        out += pad(b"".join(latin(line, invert=True)+b"\0" for line in lines))
    return pad(bytes(out), 16)


def keywords(bank, texts):
    raw = bank.raw
    entries = {e.start:e for e in bank.entries if not e.data}
    out = bytearray(raw[:4+28*u32(raw, 0)])
    for p in range(4,len(out),28):
        for off,size in ((4,2),(16,12),(20,14)):
            old = u32(raw,p+off)
            data = raw[old:old+u16(raw,p+size)]
            if e := entries.get(old):
                data = latin(texts[e.id])
            pack_into("<I", out, p+off, len(out))
            pack_into("<H", out, p+size, len(data))
            out += pad(data+b"\0", 2)
    return pad(bytes(out), 16)


def system_text(e, text):
    if e.box in ("save_utf8", "xmb_title"):
        return text.encode("utf-8")
    # sprintf and the line splitter operate on bytes before two-byte rendering.
    return b"".join(s.encode("ascii") if s in ("%s","\n","\r") else latin(s)
                    for s in re.split(r"(%s|\n|\r)", text))


def fields(bank, texts):
    out = bytearray(bank.raw)
    if bank.name == "boot":
        # Name entry is a grid of NUL-terminated pairs. Keep both cases
        # and use the same Latin glyphs that the dialogue renderer measures.
        for pos in range(0xab23c, 0xab32c, 3):
            c = out[pos:pos+2].decode("cp932")
            if "！" <= c <= "～":
                out[pos:pos+2] = alias(chr(ord(c)-0xfee0))
    for e in bank.entries:
        if e.data:
            continue
        text = texts[e.id]
        if bank.name == "selecter":
            data = latin(text, invert=True)
        else:
            data = system_text(e, text)
        size = e.limit+1 if e.limit is not None else e.end-e.start+1
        if bank.name == "boot" and e.limit is None:
            while (e.start + size) % 4 and out[e.start+size] == 0:
                size += 1
        fixed(out, e.start, size, data)
        if bank.name == "sfo":
            pack_into("<I", out, e.ptr[0]-8, len(data)+1)
    return bytes(out)


def signed(elf, temp):
    import pyeboot
    src, dst, test = [Path(temp) / name for name in ("edited.elf","EBOOT.BIN","verify.elf")]
    src.write_bytes(elf)
    if not pyeboot.sign(str(src),str(dst),"1") or not pyeboot.decrypt(str(dst),str(test)):
        raise ValueError("EBOOT signing failed")
    data = dst.read_bytes()
    if data[:4] != b"~PSP" or test.read_bytes() != elf:
        raise ValueError("signed EBOOT failed readback")
    return data
