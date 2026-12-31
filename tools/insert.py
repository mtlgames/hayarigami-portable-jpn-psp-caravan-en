"""English PSP encoding and relocation. Inputs are original parsed banks, indexed by stable ID."""
import re
from struct import pack_into, unpack_from
from pathlib import Path

from textcodec import ARG_TEXT, INVERT, LINE, TOKEN, command, encode_control, pad, u16, u32
import fit
from textbanks import sections


def alias(c):
    # Unassigned SJIS row. Skip 7f so the script reader accepts the pair.
    n = ord(c) - 32
    if not 0 <= n < 95:
        raise ValueError(f"not printable ASCII: {c!r}")
    return bytes((0x86, 0x40 + n + (n >= 63)))


def symbol(c):
    """The Japanese font's own glyphs that the English keeps. ™ is the menu font's picture for (株)."""
    return ("㈱" if c == "™" else c).encode("cp932")


def latin(text, *, wide=True, invert=False):
    raw = b"".join(symbol(c) if c > "~" else alias(c) if wide or c == ">" else c.encode("ascii") for c in text)
    return raw.translate(INVERT) if invert else raw


QUEUE = 63  # bytes of one string in the menu renderer's queue (docs/re/text-engine.md)


def stored(text, cap, *, invert=False):
    """Two bytes a letter, or one (the patched menu readers take both) when that doesn't fit `cap` or the queue."""
    cap = QUEUE if cap is None else min(cap, QUEUE)
    raw = latin(text, invert=invert)
    return raw if len(raw) <= cap else latin(text, wide=False, invert=invert)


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
        # In FONTA, lowercase 'p' and 'q' sit 2 px too high (y=5..18 vs 'o' y=8..20), reading like small capitals.
        # Shift both glyphs down 2 rows so their bowls align with x-height and their descenders reach row 23.
        if face == "A":
            row_bytes = size // 2
            for ch in ("p", "q"):
                dst = 0x410 + (ord(ch) - 32) * stride
                bmp = bytes(bitmap[dst : dst + stride])
                bitmap[dst : dst + 2 * row_bytes] = bytes(2 * row_bytes)
                bitmap[dst + 2 * row_bytes : dst + stride] = bmp[: stride - 2 * row_bytes]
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


BUTTON = re.compile(r"\[[wp]\]|\[choice|\[pause:|\[c:07db")  # a message without any of these plays by itself
ALONE = 180  # frames a page added to such a message stays before it turns
LINE_PX = 45  # a line of the window in the y of a 0003 command


def choice_lines(text):
    """Lines the choices of a fitted message take. A condition shows one of two copies of the same choice."""
    seen = {m[1] for m in re.finditer(r"\[choice:[^\]]*\](.*?)\[/choice\]", text, re.S)}
    plain = {re.sub(r"\[[^\]]*\]", "", c): 1 + c.count("[n]") for c in seen}
    return sum(plain.values())


def pages(text, head, slots, wide):
    """A message; [np] ends the page and starts another message with the same head, so it keeps its read flag."""
    out = bytearray()
    turn = command(0xCC, LINE["p"])
    if not BUTTON.search(text):
        turn = command(0xC9, ALONE.to_bytes(2, "little")) + command(0xCC, LINE["e"])
    for number, page in enumerate(text.split("[np]")):
        if number:
            out += turn + command(4) + head
        out += message(page, slots, wide)
    return bytes(out)


def slot_bytes(text, *, compact):
    """Encoded bytes of a 0x0579 floating-text slot. In English builds, "Added: ..." F.O.A.F. banners carry a 2-byte
    prefix [1-scale, shift+1] (inverted with the string) unpacked by SLOT_DRAW so short titles sit inside the 240 px
    tan strip at x250..472 and longer ones scale down (80->70->60->56%) before overhanging left only as needed."""
    if not compact:
        return latin(text, invert=True) + b"\0"
    prefix = b""
    if text.startswith("Added: "):
        plain = fit.CODE.sub("", text)
        w80 = fit.text_width(plain, "A80")
        spaces = plain.count(" ")
        scale, shift = 0, 0
        for step, pct in ((0, 100), (-1, 90), (-2, 80), (-3, 70), (-4, 60)):
            w = w80 * pct // 100 + spaces * (8 - 8 * pct // 100)
            scale = step
            if w <= BANNER_ROOM:
                shift = 0
                break
            shift = min(120, w - BANNER_ROOM)
        prefix = bytes([1 - scale, shift + 1]).translate(INVERT)
    return prefix + latin(text, wide=False, invert=True) + b"\0"


def story(bank, texts, compact=False):
    slots = {}
    for e in bank.entries:
        if e.box in ("msg", "logic_prompt", "residue"):
            continue
        op = u16(bank.raw, e.pos+2)
        header = bank.raw[e.pos+4:e.pos+4+ARG_TEXT[op][1]]
        if compact and op == 0x3E9:  # the name prompts: its third byte is how many letters the entry takes
            if header[2] != 5:
                raise ValueError(f"name prompt at {e.pos:x} asks for {header[2]} letters")
            header = header[:2] + bytes([fit.CELLS]) + header[3:]
        raw = slot_bytes(texts[e.id], compact=compact) if op == 0x579 else latin(texts[e.id], invert=True) + b"\0"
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
        elif e.box == "msg":
            size = e.start - e.pos  # the 0003 command: x, y, number under its label
            used = choice_lines(texts[e.id])
            if used > 3:  # as the original does: the window starts a line higher for each choice line past three
                y = u16(out, len(out)-size+6)
                pack_into("<H", out, len(out)-size+6, max(0, y - LINE_PX*(used-3)))
            out.extend(pages(texts[e.id], bytes(out[-size:]), slots, False))
        else:
            out.extend(message(texts[e.id], slots, e.box == "logic_prompt"))
        cursor = e.end
    gap(len(bank.raw)-12)
    if compact:
        slide_banners(out, [texts[e.id] for e in bank.entries if e.box == "logic_slot" and e.id in texts])
    return pad(bytes(out), 16)


# A registration banner starts off the screen and two shared script routines slide the 240 px tan strip (0x01f6:
# x265 -> x240 so all 240 px sit on screen) and its text (0x057b: x275 -> x250, 10 px inside the strip). Per-banner
# scale and any extra left shift are stored in the 2-byte slot_bytes() prefix and unpacked by SLOT_DRAW.
STRIP_ORIG_X = 265
STRIP_NEW_X = 240
BANNER_X = 275
BANNER_NEW_X = 251  # 251 - (shift + 1) = 250 - shift (saves an instruction in banner_hdr)
BANNER_ROWS = (20, 70, 120)
BANNER_ROOM = 205  # x250..455 cleanly inside the 240 px strip at x240..480 with right margin


def slide_banners(out, texts):
    """Bring the full 240 px F.O.A.F. strip onto screen at x240 and align the banner text start to x250."""
    found = 0
    for y in BANNER_ROWS:
        command_ = b"\xff\x0e\x7b\x05" + BANNER_X.to_bytes(2, "little") + y.to_bytes(2, "little")
        at = out.find(command_)
        while at >= 0:
            pack_into("<H", out, at+4, BANNER_NEW_X)
            # The matching 0x01f6 sprite move stands 16 bytes right before 0x057b (ff 0e f6 01 09 01 ff ff ff ff 1e 00 ...)
            sp = at - 16
            if out[sp:sp+6] != b"\xff\x0e\xf6\x01" + STRIP_ORIG_X.to_bytes(2, "little"):
                raise ValueError(f"missing 0x01f6 strip move before 0x057b at {at:x}")
            pack_into("<H", out, sp+4, STRIP_NEW_X)
            found += 1
            at = out.find(command_, at+1)
    if found != 2*len(BANNER_ROWS):
        raise ValueError(f"{found} banner moves, expected two a row")


def fixed(out, offset, size, data):
    if len(data) >= size:
        raise ValueError(f"{len(data)} bytes at {offset:x}, field only holds {size-1}")
    out[offset:offset+size] = data.ljust(size, b"\0")


def profiles(bank, texts, compact=False):
    """Relocate both the section index and each diagram's internal pointer array."""
    def encode(text, cap=None):
        return stored(text, cap, invert=True) if compact else latin(text, invert=True)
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
                out += pad(b"".join(encode(line)+b"\0" for line in lines))
            else:
                offset = len(out)
                out += raw[a:b]
                for pos in range(a+6, b, 48):
                    if e := entries.get(pos):
                        fixed(out, offset+pos-a, 46, encode(texts[e.id], 45))
    return pad(bytes(out), 16)


def occult(bank, texts, compact=False):
    def encode(text, cap=None):
        return stored(text, cap, invert=True) if compact else latin(text, invert=True)
    raw = bank.raw
    entries = {e.start:e for e in bank.entries}
    out = bytearray(raw[:4+8*u32(raw, 0)])
    for _, start, end, ptr in sections(raw):
        base = len(out)
        pack_into("<I", out, ptr, base)
        out += raw[start:start+92]
        fixed(out, base+8, 70, encode(texts[entries[start+8].id], 69))
        lines = texts[entries[start+92].id].split("[n]")
        pack_into("<H", out, base+6, len(lines))
        out += pad(b"".join(encode(line)+b"\0" for line in lines))
    return pad(bytes(out), 16)


def keywords(bank, texts, compact=False):
    raw = bank.raw
    entries = {e.start:e for e in bank.entries if not e.data}
    out = bytearray(raw[:4+28*u32(raw, 0)])
    for p in range(4,len(out),28):
        for off,size in ((4,2),(16,12),(20,14)):
            old = u32(raw,p+off)
            data = raw[old:old+u16(raw,p+size)]
            if compact and off != 4:
                data = b""  # the family and given names' kana readings, printed over the keyword
            elif e := entries.get(old):
                data = stored(texts[e.id], None) if compact else latin(texts[e.id])
            pack_into("<I", out, p+off, len(out))
            pack_into("<H", out, p+size, len(data))
            out += pad(data+b"\0", 2)
    return pad(bytes(out), 16)


def system_text(e, text, wide=True):
    if e.box in ("save_utf8", "xmb_title"):
        return text.encode("utf-8")
    text = text.replace("[0D]", "\r").replace("[0A]", "\n")
    # sprintf and the line splitter operate on bytes before two-byte rendering.
    return b"".join(s.encode("ascii") if s in ("%s","\n","\r") else latin(s, wide=wide)
                    for s in re.split(r"(%s|\n|\r)", text))


def references_of(e):
    """Where BOOT.BIN holds the address of e: words, or (lui, addiu) pairs."""
    return [tuple(site) if isinstance(site, (list, tuple)) else (site,) for site in e.ptr]


def narrow(e, text, slot):
    """The bytes of a BOOT.BIN string: two a letter where that fits its slot and the queue, else one."""
    data = system_text(e, text)
    if e.box == "name_default":  # copied into the name, which the dialogue engine reads in pairs
        return data
    line = max(map(len, re.split(rb"[\r\n]", data)))
    return data if len(data) < slot and line <= QUEUE else system_text(e, text, wide=False)


REPACKED = ("drama_title", "drama_body", "save", "sharing")  # long notices, each with its own address: packed anew


def relocate(out, homeless, free):
    """Strings too long for their slots go into what other strings leave over; their addresses follow."""
    free.sort()
    merged = []
    for start, end in free:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    high = {}
    for e, data in sorted(homeless, key=lambda pair: -len(pair[1])):
        size = len(data) + 1
        fits = [gap for gap in merged if gap[1] - gap[0] >= size]
        if not fits:
            raise ValueError(f"{e.id}: no room for {size} bytes in BOOT.BIN, {sum(b - a for a, b in merged)} "
                             "free in pieces")
        gap = min(fits, key=lambda g: g[1] - g[0])
        at = gap[0]
        out[at:at+size] = data + b"\0"
        gap[0] += size
        address = at - 0x80  # segment 0; the loader adds the module's base
        for site in references_of(e):
            if len(site) == 1:
                pack_into("<I", out, site[0], address)
            else:
                hi, lo = site
                value = (address + 0x8000) >> 16
                if high.setdefault(hi, value) != value:
                    raise ValueError(f"{e.id}: two addresses share one lui")
                pack_into("<H", out, hi, value)
                pack_into("<H", out, lo, address & 0xFFFF)


def fields(bank, texts, compact=False):
    """compact: the built game, whose menu readers take single bytes (tools/bootpatch.py)."""
    out = bytearray(bank.raw)
    homeless, free = [], []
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
        size = e.limit+1 if e.limit is not None else e.end-e.start+1
        if bank.name == "boot" and e.limit is None:
            while (e.start + size) % 4 and bank.raw[e.start+size] == 0:
                size += 1
        if bank.name == "selecter":
            data = stored(text, e.limit, invert=True) if compact else latin(text, invert=True)
        elif compact and bank.name == "boot":
            data = narrow(e, text, size)
        else:
            data = system_text(e, text)
        if compact and bank.name == "boot" and e.limit is None:
            prefix = e.start - e.pos  # '>' and the pixels the line skips; the address points at it
            if len(data) < size and e.box not in REPACKED:
                free.append((e.start+len(data)+1, e.start+size))
            else:
                head = bytes(bank.raw[e.start-prefix:e.start])
                homeless.append((e, head + data))
                free.append((e.start-prefix, e.start+size))
                continue
        fixed(out, e.start, size, data)
        if bank.name == "sfo":
            pack_into("<I", out, e.ptr[0]-8, len(data)+1)
    relocate(out, homeless, free)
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
