"""PSP byte strings and inline message commands. Addresses are file offsets."""
from struct import pack, unpack_from
import re

from tbl import Table


def cp932_table():
    # Use the canonical Windows mappings (including NEC symbols) first.
    # Leave controls and literal brackets to Table's [XX] escape mechanism.
    for b in range(32, 127):
        if b not in b"[]":
            yield f"{b:02X}={chr(b)}"
    for b in range(0xa1, 0xe0):
        yield f"{b:02X}={bytes([b]).decode('cp932')}"
    for lead in (*range(0x81, 0xa0), *range(0xe0, 0xfd)):
        for tail in range(0x40, 0xfd):
            raw = bytes([lead, tail])
            try:
                char = raw.decode("cp932")
            except UnicodeDecodeError:
                continue
            if char.encode("cp932") == raw:
                yield f"{raw.hex()}={char}"


JP = Table(cp932_table())
INVERT = bytes(reversed(range(256)))


def decode(raw, *, plain=False):
    return JP.decode(raw if plain else raw.translate(INVERT), length=len(raw))[0]


def encode(text, *, plain=False):
    raw = JP.encode(text)
    return raw if plain else raw.translate(INVERT)


def u32(data, offset):
    return unpack_from("<I", data, offset)[0]


def u16(data, offset):
    return unpack_from("<H", data, offset)[0]


def pad(raw, align=4):
    return raw + bytes(-len(raw) % align)


def command(op, args=b""):
    raw = pad(pack("<BBH", 255, len(args) + 4, op) + args)
    # All 744 of these six-byte commands occupy twelve bytes.
    return raw + (bytes(4) if op == 0x391 else b"")


ARG_TEXT = {0x323: ("name_default", 1), 0x3e9: ("name_prompt", 8), 0x579: ("logic_slot", 4)}


def argument(op, header, text):
    raw = encode(text) + b"\0"
    return command(op, header + (pad(raw, 2) if op == 0x579 else raw))


LINE = {"n": b"\0\0", "w": b"\1\0", "p": b"\1\3", "e": b"\0\3"}
LINE_NAME = {v: k for k, v in LINE.items()}
NUMERIC = {"wait": 0xc9, "name": 0xd5}
HEX = {"pause": 0xca, "var": 0x7d1, "choice": 0x68}
CLOSE = {"/rb": 0xd1, "/choice": 0x69}


def control(pos, op, args):
    if op == 0xcc and args in LINE_NAME:
        return f"[{LINE_NAME[args]}]"
    if op == 0xd0:
        if args[0] + 2 != len(args) or args[-1]:
            raise ValueError(f"bad ruby at {pos:x}")
        return f"[rb:{decode(args[1:-1])}]"
    if op == 0x579:
        return f"[slot:{pos:x}]"
    for tag, code in NUMERIC.items():
        if code == op and len(args) == 2:
            return f"[{tag}:{u16(args, 0)}]"
    for tag, code in HEX.items():
        if code == op:
            return f"[{tag}:{args.hex()}]"
    for tag, code in CLOSE.items():
        if code == op and not args:
            return f"[{tag}]"
    return f"[c:{op:04x}:{args.hex()}]" if args else f"[c:{op:04x}]"


def encode_control(token, slots):
    tag, _, arg = token.partition(":")
    if tag in LINE:
        return command(0xcc, LINE[tag])
    if tag in NUMERIC:
        return command(NUMERIC[tag], pack("<H", int(arg)))
    if tag in HEX:
        return command(HEX[tag], bytes.fromhex(arg))
    if tag in CLOSE:
        return command(CLOSE[tag])
    if tag == "rb":
        raw = encode(arg)
        return command(0xd0, bytes([len(raw)]) + raw + b"\0")
    if tag == "slot":
        return slots[int(arg, 16)]
    if tag == "c":
        opcode, _, params = arg.partition(":")
        return command(int(opcode, 16), bytes.fromhex(params))
    if tag == "|":
        return b""  # boundary between two separately padded runs
    raise ValueError(f"unknown message token [{token}]")


# Leave literal [XX] escapes in the text runs for Table.encode.
TOKEN = re.compile(r"\[(?![0-9A-Fa-f]{2}\])([^\]]+)\]")


def message(text, slots):
    out = bytearray()
    cursor = 0
    for match in TOKEN.finditer(text):
        out += pad(encode(text[cursor:match.start()]))
        out += encode_control(match[1], slots)
        cursor = match.end()
    out += pad(encode(text[cursor:]))
    return bytes(out)
