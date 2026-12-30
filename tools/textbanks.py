"""Extract the six PSP text banks. See docs/re/script.md for layouts and exceptions."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from struct import unpack_from
import re

from textcodec import ARG_TEXT, argument, command, control, decode, encode, message, pad, u16, u32


@dataclass
class Entry:
    bank: str
    box: str
    pos: int                    # identifying offset, e.g. 0003 command
    start: int                  # actual encoded span [start,end)
    end: int
    jp: str
    limit: int | None = None    # fixed field capacity excluding NUL
    ptr: tuple = ()             # pointer locations, or (HI16, LO16) pairs for BOOT
    label: int | None = None
    notes: str = ""
    data: bool = False

    @property
    def id(self):
        return f"{self.bank}:{self.pos:06x}"

    def row(self, lang):
        ptr = [list(site) if isinstance(site, tuple) else site for site in self.ptr]
        return dict(id=self.id, box=self.box, label=self.label, ptr=ptr,
                    slots=[[self.start, self.end]], max=self.limit, jp=self.jp,
                    **{lang: ""}, status="data" if self.data else "new", notes=self.notes)


class Bank:
    def __init__(self, name, raw):
        self.name = name
        self.raw = raw
        self.entries = []
        self.stale = []
        self.stats = Counter()

    def add(self, box, pos, start, end, jp, **kwargs):
        if not (0 <= start < end <= len(self.raw)):
            raise ValueError(f"{self.name}:{pos:x}: invalid span {start:x}..{end:x}")
        self.entries.append(Entry(self.name, box, pos, start, end, jp, **kwargs))

    def encoded(self, entry, text):
        if entry.box in ("save_utf8", "sdk_sample", "xmb_title"):
            return text.encode("utf-8")
        if entry.box in ("logic_profile", "occult_body"):
            return b"".join(encode(line) + b"\0" for line in text.split("[n]"))
        return encode(text, plain=self.name in ("boot", "keyword"))

    def rebuild(self, texts):
        """Original-layout replay only. Preserve metadata, alignment and post-NUL junk."""
        out = bytearray()
        cursor = 0
        for entry in self.entries:
            raw = self.encoded(entry, texts[entry.id])
            if entry.start < cursor or len(raw) != entry.end - entry.start:
                raise ValueError(f"{entry.id}: overlap or size change in original-layout replay")
            if raw != self.raw[entry.start:entry.end]:
                raise ValueError(f"{entry.id}: roundtrip mismatch")
            out += self.raw[cursor:entry.start]
            out += raw
            cursor = entry.end
        return bytes(out) + self.raw[cursor:]


def walk(raw, start, end):
    pos = start
    while pos < end:
        if raw[pos] == 255:
            length, op = unpack_from("<BH", raw, pos + 1)
            if length < 4:
                raise ValueError(f"bad command at {pos:x}")
            args = raw[pos + 4:pos + length]
            block = command(op, args)
        else:
            match = TERMINATOR.search(raw, pos, end)
            args = raw[pos:match.start() if match else end]
            if not args:
                raise ValueError(f"unclaimed padding at {pos:x}")
            op, block = None, pad(args)
        if raw[pos:pos + len(block)] != block:
            raise ValueError(f"bad padding at {pos:x}")
        yield pos, op, args
        pos += len(block)
    if pos != end:
        raise ValueError(f"walk stopped at {pos:x}, expected {end:x}")


TERMINATOR = re.compile(b"[\x00\xff]")


class Story(Bank):
    def __init__(self, raw):
        super().__init__("story", raw)
        start, count = unpack_from("<II", raw)
        labels = {u32(raw, p + 4): u32(raw, p) for p in range(8, start, 8)}
        if start != 8 + count * 8 or len(labels) != count:
            raise ValueError("bad label index")
        end = len(raw) - 12
        if any(raw[end:]):
            raise ValueError("bad story tail")
        label = active = None
        parts = []
        visible = previous_text = False
        for pos, op, args in walk(raw, start, end):
            if op == 1:
                label = u32(args, 0)
                if active or len(args) != 8 or labels.pop(pos, None) != label:
                    raise ValueError(f"bad label at {pos:x}")
                self.stats["labels"] += 1
            if op in (3, 0x835):
                if active:
                    raise ValueError(f"nested message at {pos:x}")
                active, offset, body = op, pos, pos + len(command(op, args))
                parts = []
                visible = previous_text = False
                self.stats["messages" if op == 3 else "prompts"] += 1
                continue
            if op in (4, 0x836):
                if active != op - 1:
                    raise ValueError(f"unexpected close at {pos:x}")
                if visible:
                    box = "msg" if active == 3 else "logic_prompt"
                    self.add(box, offset, body, pos, "".join(parts), label=label)
                else:
                    self.stats["control_only"] += 1
                active = None
                continue
            if op in ARG_TEXT:
                box, head = ARG_TEXT[op]
                text = decode(args[head:args.index(0, head)])
                if active and op != 0x579:
                    raise ValueError(f"unhandled inline string at {pos:x}")
                self.add(box, pos, pos, pos + len(command(op, args)), text, label=label)
            if op is None:
                self.stats["runs"] += 1
                self.stats["run_bytes"] += len(args)
                text = decode(args)
                if active:
                    if previous_text:
                        parts.append("[|]")
                    parts.append(text)
                    visible = True
                else:
                    self.add("residue", pos, pos, pos + len(args), text, label=label,
                             data=True, notes="Outside message and logic prompt commands")
            elif active:
                parts.append(control(pos, op, args))
                visible |= op in (0xd5, 0x7d1, 0xd0)
            elif op == 0xd0:
                raise ValueError(f"ruby outside message at {pos:x}")
            self.stats["ruby"] += op == 0xd0
            previous_text = op is None
        if labels or active:
            raise ValueError("unvisited labels or unterminated message")
        self.entries.sort(key=lambda e: e.pos)

    def rebuild(self, texts):
        # Slot commands inside messages have their own editable rows. Reconstruct
        # each once, then expand [slot:offset] while re-encoding the parent.
        slots = {}
        for e in self.entries:
            if e.box in ("msg", "logic_prompt", "residue"):
                continue
            op = u16(self.raw, e.pos + 2)
            head = ARG_TEXT[op][1]
            slots[e.pos] = argument(op, self.raw[e.pos + 4:e.pos + 4 + head], texts[e.id])
            if slots[e.pos] != self.raw[e.start:e.end]:
                raise ValueError(f"{e.id}: argument roundtrip mismatch")
        out = bytearray()
        cursor = 0
        for e in self.entries:
            if e.start < cursor:
                if e.box != "logic_slot" or e.end > cursor:
                    raise ValueError(f"{e.id}: unexpected overlap")
                continue
            if e.pos in slots:
                raw = slots[e.pos]
            elif e.box == "residue":
                raw = encode(texts[e.id])
            else:
                raw = message(texts[e.id], slots)
            if raw != self.raw[e.start:e.end]:
                raise ValueError(f"{e.id}: message roundtrip mismatch")
            out += self.raw[cursor:e.start]
            out += raw
            cursor = e.end
        return bytes(out) + self.raw[cursor:]


def sections(raw):
    """Yield ID, start, end and address of offset in the index."""
    count = u32(raw, 0)
    for p in range(4, 4 + count * 8, 8):
        start = u32(raw, p + 4)
        end = u32(raw, p + 12) if p + 8 < 4 + count * 8 else len(raw)
        if not 4 + count * 8 <= start < end <= len(raw):
            raise ValueError(f"invalid record at {p:x}")
        yield u32(raw, p), start, end, p + 4


def lines(bank, box, start, end, count, ptr):
    pos = start
    parts = []
    for _ in range(count):
        stop = bank.raw.index(0, pos, end)
        parts.append(decode(bank.raw[pos:stop]))
        pos = stop + 1
    bank.add(box, start, start, pos, "[n]".join(parts), ptr=ptr)
    bank.stats["lines"] += count
    return pos


def logic(raw):
    bank = Bank("logic", raw)
    for _, start, end, _ in sections(raw):
        refs = defaultdict(list)
        first = u32(raw, start + 16)
        for p in range(start + 16, first, 4):
            target = u32(raw, p)
            if target:
                refs[target].append(p)
        offsets = sorted(refs)
        if offsets[0] != first or offsets[-1] >= end:
            raise ValueError(f"invalid diagram at {start:x}")
        for a, b in zip(offsets, offsets[1:] + [end]):
            bank.stats["records"] += 1
            count = u16(raw, a + 2)
            if raw[a + 1] and b - a == 4 + 48 * raw[a + 1]:
                if count != 0x7c83:
                    raise ValueError(f"unexpected topic header at {a:x}")
                for pos in range(a + 6, b, 48):
                    stop = raw.index(0, pos, pos + 46)
                    bank.stats["fields"] += 1
                    bank.stale.append((stop + 1, pos + 46))
                    if stop > pos:
                        bank.add("logic_topic", pos, pos, stop, decode(raw[pos:stop]),
                                 limit=45, ptr=refs[a])
            elif 2 <= count <= 5 and b - a >= 36:
                pos = lines(bank, "logic_profile", a + 4, b, count, refs[a])
                if len(pad(raw[a:pos])) != b - a or any(raw[pos:b]):
                    raise ValueError(f"unparsed profile tail at {pos:x}")
            elif b - a > 36:
                raise ValueError(f"unclassified large logic record at {a:x}")
            else:
                bank.stats["binary"] += 1
    return bank


def occult(raw):
    bank = Bank("occult", raw)
    for _, start, end, ptr in sections(raw):
        title = start + 8
        stop = raw.index(0, title, title + 70)
        bank.add("occult_title", title, title, stop, decode(raw[title:stop]), limit=69, ptr=[ptr])
        pos = lines(bank, "occult_body", start + 92, end, u16(raw, start + 6), [ptr])
        tail = raw[pos:end]
        if end == len(raw):
            if not tail.endswith(b"\x7e\xbb" + bytes(10)):
                raise ValueError("unexpected OCCULTFILE tail")
            tail = tail[:-12]
        if tail != bytes(-pos % 4):
            raise ValueError(f"unparsed encyclopedia bytes at {pos:x}")
    return bank


def keyword(raw):
    bank = Bank("keyword", raw)
    count = u32(raw, 0)
    cursor = 4 + 28 * count
    for p in range(4, cursor, 28):
        for off, size, box in ((4, 2, "keyword"), (16, 12, "family"), (20, 14, "given")):
            pos = u32(raw, p + off)
            stop = raw.index(0, pos)
            if pos != cursor or stop - pos != u16(raw, p + size):
                raise ValueError(f"bad keyword pointer or size at {p + off:x}")
            bank.stats["pointers"] += 1
            cursor = (stop + 2) & ~1
            if any(raw[stop:cursor]):
                raise ValueError(f"bad keyword padding at {stop:x}")
            if stop > pos:
                text = decode(raw[pos:stop], plain=True)
                reading = box != "keyword"
                bank.add(box, pos, pos, stop, text, ptr=[p + off], data=reading or p == 4,
                         notes="Name reading" if reading else ("Blank keyword" if p == 4 else ""))
    if any(raw[cursor:]) or len(raw) - cursor >= 16:
        raise ValueError("unexpected keyword tail")
    return bank


def selecter(raw):
    bank = Bank("selecter", raw)
    for i in range(u32(raw, 0)):
        ptr = 4 + i * 4
        start = u32(raw, ptr)
        for offset, size, box in ((0, 32, "chapter_title"), (32, 16, "chapter_short")):
            pos = start + offset
            stop = raw.index(0, pos, pos + size)
            if any(raw[stop:pos + size]):
                raise ValueError(f"unexpected title padding at {stop:x}")
            bank.add(box, pos, pos, stop, decode(raw[pos:stop]), limit=size - 1,
                     ptr=[ptr], data=bool(offset), notes="Unused short title" if offset else "")
    return bank
