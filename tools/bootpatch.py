"""Engine patches to BOOT.BIN (docs/re/text-engine.md). The menu readers take single-byte ASCII beside two-byte SJIS.

Both functions are rewritten in place. The loader relocates single instructions (jal, j, lui/addiu), so their
entries in .rel.text move with them: an instruction written as `jal:X` keeps a relocation at its new address."""
from struct import pack_into, unpack_from

from keystone import KS_ARCH_MIPS, KS_MODE_LITTLE_ENDIAN, KS_MODE_MIPS32, Ks

from textcodec import u16, u32

TEXT_OFFSET = 0x80  # file offset of vaddr 0


def relocation_sections(raw):
    for i in range(u16(raw, 48)):
        sh = u32(raw, 32) + i * u16(raw, 46)
        if u32(raw, sh + 4) == 0x700000a0:
            yield unpack_from("<II", raw, sh + 16)


def assemble(lines, at):
    """lines: assembly text; "label:" alone defines a label. Branch targets are labels or 0x vaddr."""
    ks = Ks(KS_ARCH_MIPS, KS_MODE_MIPS32 | KS_MODE_LITTLE_ENDIAN)
    labels, code = {}, []
    for line in lines:
        if line.endswith(":"):
            labels[line[:-1]] = at + 4 * len(code)
        else:
            code.append(line)
    out = bytearray()
    for i, line in enumerate(code):
        here = at + 4 * i
        words = line.replace(",", " ").split()
        if words[0] in ("beq", "bne", "beqz", "bnez", "b", "bal"):
            target = labels[words[-1]] if words[-1] in labels else int(words[-1], 16)
            offset = (target - here - 4) >> 2
            if not -0x8000 <= offset <= 0x7FFF:
                raise ValueError(f"branch out of range at {here:x}: {line!r}")
            regs = {"$zero": 0, "$v0": 2, "$v1": 3, "$a0": 4, "$a1": 5, "$a2": 6, "$a3": 7, "$t0": 8,
                    "$t1": 9, "$t2": 10, "$s0": 16, "$s1": 17, "$s2": 18, "$s3": 19, "$s4": 20, "$s5": 21, "$s6": 22}
            op = words[0]
            if op == "bal":
                out += (1 << 26 | 0x11 << 16 | offset & 0xFFFF).to_bytes(4, "little")
            else:
                rs = 0 if op == "b" else regs[words[1]]
                rt = regs[words[2]] if op in ("beq", "bne") else 0
                major = 5 if op in ("bne", "bnez") else 4
                out += (major << 26 | rs << 21 | rt << 16 | offset & 0xFFFF).to_bytes(4, "little")
        elif words[0] in ("movn", "movz"):  # Allegrex has them; keystone's MIPS32 mode may not take these names
            regs = {"$zero": 0, "$v0": 2, "$v1": 3, "$a1": 5, "$t0": 8}
            rd, rs, rt = (regs[w] for w in words[1:])
            fn = 0x0B if words[0] == "movn" else 0x0A
            out += (rs << 21 | rt << 16 | rd << 11 | fn).to_bytes(4, "little")
        else:
            encoded, _ = ks.asm(line, here)
            if words[0] == "jr":
                encoded = encoded[:4]  # keystone adds its own delay slot; the source has one
            if len(encoded) != 4:
                raise ValueError(f"{line!r} is {len(encoded)} bytes")
            out += bytes(encoded)
    return bytes(out)


def replace(raw, start, end, source):
    """Write `source` over the instructions of [start, end) (vaddr). A source line "keep VADDR" copies that original
    instruction, with its relocation, to where it now stands."""
    old = bytes(raw[start + TEXT_OFFSET:end + TEXT_OFFSET])
    relocated = {}  # vaddr -> file offset of its relocation entry
    for offset, size in relocation_sections(raw):
        for p in range(offset, offset + size, 8):
            at, info = unpack_from("<II", raw, p)
            if info >> 8 & 255 == 0 and start <= at < end and info & 255:  # segment 0: offsets are vaddr
                relocated[at] = p
    lines, kept, at = [], {}, start
    for line in source:
        if line.endswith(":"):
            lines.append(line)
            continue
        if line.startswith("keep "):
            kept[at] = int(line.split()[1], 16)
            lines.append("nop")
        else:
            lines.append(line)
        at += 4
    if at > end:
        raise ValueError(f"patch at {start:x} is {(at - end) // 4} instructions too long")
    code = bytearray(assemble(lines, start))
    code += bytes(end - start - len(code))
    for new, source_at in kept.items():
        code[new - start:new - start + 4] = old[source_at - start:source_at - start + 4]
    unused = sorted(set(relocated) - set(kept.values()))
    entries = [(relocated[a], unpack_from("<II", raw, relocated[a])[1]) for a in unused]
    moves = [(relocated[src], new) for new, src in kept.items() if src in relocated]
    for entry, new in moves:
        pack_into("<I", raw, entry, new)
    for entry, info in entries:  # a jump or address that is gone: the entry does nothing (R_MIPS_NONE)
        pack_into("<I", raw, entry + 4, info & ~255)
    raw[start + TEXT_OFFSET:end + TEXT_OFFSET] = code


# draw_str: $s0 the request, $s1 x, $s3 the font manager, $s4 the byte offset in the copy at $sp, $s2 the character.
DRAW = (0x41E8, 0x431C, [
    "beqz $v0, done",  # an empty string
    "lw $s5, 8($s0)",
    "move $s4, $zero",
    "addiu $s7, $sp, 0x400",
    "top:",
    "addu $v0, $s4, $sp",
    "lbu $v1, 0($v0)",
    "addiu $a0, $zero, 0x3e",
    "beq $v1, $a0, skip",
    "lbu $a2, 1($v0)",  # delay slot: the pixels to skip, or the second byte
    "sltiu $a0, $v1, 0x80",
    "bnez $a0, one",
    "addiu $s4, $s4, 1",  # delay slot
    "sll $a2, $a2, 8",
    "or $v1, $v1, $a2",
    "addiu $s4, $s4, 1",
    "one:",
    "lb $v0, 0x16($s0)",
    "bnez $v0, fixed",
    "move $s2, $v1",  # delay slot
    "move $a0, $s3",
    "move $a1, $s2",
    "lhu $a2, 0x10($s0)",
    "keep 0x42fc",  # jal left_trim
    "lbu $a3, 0x14($s0)",
    "subu $s1, $s1, $v0",
    "fixed:",
    "lbu $v1, 0x15($s0)",
    "lbu $t0, 0x14($s0)",
    "lhu $a2, 0x10($s0)",
    "lhu $a3, 0x12($s0)",
    "sb $v1, 0x416($sp)",
    "move $a0, $s3",
    "sh $s2, 0x410($sp)",
    "sh $a2, 0x412($sp)",
    "sh $a3, 0x414($sp)",
    "sb $t0, 0x417($sp)",
    "sw $s1, 0x400($sp)",
    "sw $s6, 0x404($sp)",
    "sw $s5, 0x408($sp)",
    "lwl $v0, 0x1b($s0)",
    "lwr $v0, 0x18($s0)",
    "swl $v0, 0x41b($sp)",
    "swr $v0, 0x418($sp)",
    "keep 0x426c",  # jal draw_glyph
    "move $a1, $s7",
    "move $a0, $s3",
    "move $a1, $s2",
    "lhu $a2, 0x10($s0)",
    "keep 0x4280",  # jal char_w
    "lbu $a3, 0x14($s0)",
    "lb $v1, 0x16($s0)",
    "bnez $v1, next",
    "addu $s1, $s1, $v0",  # delay slot
    "move $a0, $s3",
    "move $a1, $s2",
    "lhu $a2, 0x10($s0)",
    "keep 0x42e4",  # jal right_trim
    "lbu $a3, 0x14($s0)",
    "subu $s1, $s1, $v0",
    "next:",
    "addu $v0, $s4, $sp",
    "lbu $v0, 0($v0)",
    "bnez $v0, top",
    "nop",
    "b done",
    "nop",
    "skip:",
    "addu $s1, $s1, $a2",
    "b next",
    "addiu $s4, $s4, 2",
    "done:",
    "lw $ra, 0x440($sp)",
    "lw $s7, 0x43c($sp)",
    "lw $s6, 0x438($sp)",
    "lw $s5, 0x434($sp)",
    "lw $s4, 0x430($sp)",
    "lw $s3, 0x42c($sp)",
    "lw $s2, 8($sp)" if False else "lw $s2, 0x428($sp)",
    "lw $s1, 0x424($sp)",
    "lw $s0, 0x420($sp)",
    "jr $ra",
    "addiu $sp, $sp, 0x450",
])

# str_width(string, percent, font): $s6 string, $s4 byte offset, $s2 scale, $s3 font, $s5 manager, $s1 the sum.
WIDTH = (0x4BB8, 0x4CCC, [
    "addiu $sp, $sp, -0x20",
    "sw $s6, 0x18($sp)",
    "keep 0x4bc0",  # lui: the table of font scales
    "keep 0x4bc4",  # addiu
    "sw $s5, 0x14($sp)",
    "sll $v1, $a2, 2",
    "addu $v1, $v1, $v0",
    "sw $s4, 0x10($sp)",
    "keep 0x4bd8",  # lui: the font manager
    "move $s6, $a0",
    "sw $s3, 0xc($sp)",
    "keep 0x4be4",  # addiu
    "andi $s3, $a2, 0xffff",
    "sw $s2, 8($sp)",
    "move $s4, $zero",
    "sw $s1, 4($sp)",
    "move $s1, $zero",
    "sw $ra, 0x1c($sp)",
    "sw $s0, 0($sp)",
    "lw $a3, 0($v1)",
    "mult $a1, $a3",
    "mflo $a3",
    "addiu $v1, $zero, 100",
    "divu $zero, $a3, $v1",
    "mflo $a3",
    "andi $s2, $a3, 0xffff",
    "top:",
    "addu $v1, $s6, $s4",
    "lbu $s0, 0($v1)",
    "beqz $s0, done",
    "sltiu $v0, $s0, 0x80",  # delay slot
    "lbu $t0, 1($v1)",
    "movn $t0, $zero, $v0",
    "sll $t0, $t0, 8",
    "or $s0, $s0, $t0",
    "xori $v0, $v0, 1",
    "addu $s4, $s4, $v0",
    "addiu $s4, $s4, 1",
    "move $a0, $s5",
    "move $a1, $s0",
    "move $a2, $s2",
    "keep 0x4c5c",  # jal char_w
    "move $a3, $s3",
    "addu $s1, $s1, $v0",
    "move $a0, $s5",
    "move $a1, $s0",
    "move $a2, $s2",
    "keep 0x4c74",  # jal left_trim
    "move $a3, $s3",
    "subu $s1, $s1, $v0",
    "move $a0, $s5",
    "move $a1, $s0",
    "move $a2, $s2",
    "keep 0x4c8c",  # jal right_trim
    "move $a3, $s3",
    "slti $v1, $s4, 0x40",
    "bnez $v1, top",
    "subu $s1, $s1, $v0",  # delay slot
    "done:",
    "move $v0, $s1",
    "lw $ra, 0x1c($sp)",
    "lw $s6, 0x18($sp)",
    "lw $s5, 0x14($sp)",
    "lw $s4, 0x10($sp)",
    "lw $s3, 0xc($sp)",
    "lw $s2, 8($sp)",
    "lw $s1, 4($sp)",
    "lw $s0, 0($sp)",
    "jr $ra",
    "addiu $sp, $sp, 0x20",
])


# The name entry's four tabs stood 44 px apart from x282. Theirs are words of different lengths now: each tab is as wide
# as its byte of $s2 (LSB first), 8 px from the next, from x264, drawn at 60%. The bracket round the chosen tab takes
# the same width. $s1 reads the four string pointers where they are, which frees the slots.
TABS = (0x250C4, 0x25158, [
    "keep 0x250c4",  # lui $v1: the string pointers
    "keep 0x250c8",  # addiu $v0
    "move $s1, $v0",
    "keep 0x250e0",  # lui $v0: the entry's state
    "keep 0x250e4",  # addiu $s3
    "move $s6, $zero",
    "addiu $s4, $zero, 3",
    "addiu $s5, $zero, 4",
    "addiu $s0, $zero, 252",
    "lui $s2, 0x1c17",  # widths 51, 55, 23, 28
    "ori $s2, $s2, 0x3733",
    "nop",
    "nop",
    "nop",
    "nop",
    "nop",
    "nop",
    "top:",
    "lbu $v0, 2($s3)",
    "addiu $s0, $s0, 13",
    "beq $v0, $s6, 0x25898",  # the chosen tab: draw its bracket first
    "keep 0x25114",  # lui $v1
    "beq $s6, $s4, 0x2588c",
    "nop",
    "lw $a3, 0($s1)",  # 0x25120 and 0x25124: the two addresses the code outside comes back to
    "move $a0, $s0",
    "addiu $a1, $zero, 0x20",
    "addiu $a2, $zero, 0x6d60",
    "move $t0, $zero",
    "addiu $t1, $zero, -4",
    "move $t2, $zero",  # proportional: 1 drew each letter in a full cell
    "keep 0x2513c",  # jal: draw the label
    "addiu $s6, $s6, 1",
    "andi $v1, $s2, 0xff",
    "addu $s0, $s0, $v1",
    "srl $s2, $s2, 8",
    "bne $s6, $s5, top",
    "addiu $s1, $s1, 4",
])
TAB_BRACKET = (0x25898, 0x258A8, [
    "move $a0, $s0",
    "addiu $a1, $zero, 0x28",
    "addiu $a2, $zero, 0x6d6a",
    "andi $a3, $s2, 0xff",
])

# Floating-text slots (0x0579: 16 slots, stride 0x4a at seg1+0x6C8E0) originally copied at most 30 bytes into an
# inline 32-byte buffer, truncating long English "Added: ..." banners and tutorial prompts. Store up to 63 bytes
# per slot in 1 KB appended to .bss (seg1+0xF4D00 = base + 0x88420) and keep the pointer at struct[slot]+0.
# Extending over set_slot_text's own epilogue + dead <32B strcpy branch (0xB284..0xB2E8) gives room for the
# banner_hdr helper and the three Backlog exact-offset helpers right here with zero new relocations.
SLOTS = (0xB1D4, 0xB2E8, [
    "keep 0xb1e0",  # addiu $v1, $s5, -0x3720  -> $v1 = base (seg1 + 0x6C8E0)
    "lui $t0, 8",
    "ori $t0, $t0, 0x8420",
    "addu $t0, $v1, $t0",
    "sll $a0, $s1, 6",
    "addu $a0, $t0, $a0",
    "addiu $v0, $zero, 0x4a",
    "mult $s1, $v0",
    "mflo $v0",
    "addu $v0, $v0, $v1",
    "swl $a0, 3($v0)",
    "swr $a0, 0($v0)",
    "sb $s2, 0x48($v0)",
    "sb $s3, 0x46($v0)",
    "sb $s4, 0x47($v0)",
    "addiu $a2, $zero, 63",
    "copy:",
    "lbu $v1, 0($a1)",
    "sb $v1, 0($a0)",
    "beqz $v1, done",
    "addiu $a1, $a1, 1",
    "addiu $a2, $a2, -1",
    "bnez $a2, copy",
    "addiu $a0, $a0, 1",
    "done:",
    "sb $zero, 0($a0)",
    "lw $ra, 0x18($sp)",
    "lw $s5, 0x14($sp)",
    "lw $s4, 0x10($sp)",
    "lw $s3, 0xc($sp)",
    "lw $s2, 8($sp)",
    "lw $s1, 4($sp)",
    "jr $ra",
    "addiu $sp, $sp, 0x20",
    # 0xB25C: banner_hdr (called via bal from SLOT_DRAW): unpacks optional 2-byte [1-scale, shift+1] prefix
    # (BANNER_NEW_X = 251 so x - (shift+1) = 250 - shift with no extra addiu)
    "addu $a0, $v0, $v1",
    "lbu $v0, 0($a3)",
    "sltiu $v1, $v0, 8",
    "beqz $v1, shared_ret",
    "addiu $v1, $zero, 1",
    "subu $t1, $v1, $v0",
    "lbu $v0, 1($a3)",
    "subu $a0, $a0, $v0",
    "jr $ra",
    "addiu $a3, $a3, 2",
    # 0xB284: backlog_save_cur (called via bal from 0x00bacc in 0003 start): save exact 0003 offset -> seg1+0xF5100
    "sw $a3, 0x4010($v1)",
    "lw $v0, 0x10($s0)",
    "lbu $t0, 1($s1)",
    "subu $v0, $v0, $t0",
    "lui $t0, 7",
    "ori $t0, $t0, 0x7f64",
    "addu $t0, $v1, $t0",
    "jr $ra",
    "sw $v0, 0($t0)",
    # 0xB2A8: backlog_load_ring (called via bal from 0x139dc in show_backlog): load ring_msg_off[idx] -> CTX8.off
    "subu $a2, $s0, $s1",
    "addu $a1, $s1, $s2",
    "addu $a1, $a1, $a2",
    "addiu $a1, $a1, 4",
    "b bl_common",
    "move $a2, $v0",
    # 0xB2C0: backlog_load_cur (called via bal from 0x13a54 in exit_backlog): load cur_msg_off -> CTX8.off
    "move $a1, $s1",
    "move $a2, $s0",
    "bl_common:",
    "lui $v1, 7",
    "ori $v1, $v1, 0x7f64",
    "addu $a1, $a1, $v1",
    "lw $a1, 0($a1)",
    "beqz $a1, shared_ret",
    "lw $v1, 0x20b8($a2)",
    "sw $a1, 0x20b4($a2)",
    "shared_ret:",
    "jr $ra",
    "nop",
])

SLOT_DRAW = (0xB0C0, 0xB118, [
    "lbu $v0, 0x23($a0)",
    "beqz $v0, done",
    "lwl $a3, 3($a0)",
    "lwr $a3, 0($a0)",
    "beqz $a3, done",
    "move $t2, $zero",
    "addiu $t3, $a0, 0x20",
    "lw $a1, 0x4a4($a2)",
    "lh $v0, 0x32($a0)",
    "addu $a1, $a1, $v0",
    "lh $v1, 0x30($a0)",
    "lw $v0, 0x4a0($a2)",
    "lbu $t0, 0x47($a0)",
    "lh $a2, 0x34($a0)",
    "bal 0xb254",  # banner_hdr: addu $a0,$v0,$v1 + unpack optional [1-scale, shift+1] header
    "lb $t1, 0x48($a0)",
    "keep 0xb108",  # jal 0x8b00
    "sw $zero, ($sp)",
    "done:",
    "lw $ra, 0x10($sp)",
    "jr $ra",
    "addiu $sp, $sp, 0x20",
])

# push_backlog (0x138C0..0x1393C): also records cur_msg_off into ring_msg_off[idx] at seg1+0xF5104 so scrolling up
# in Backlog shows every page of [np]-split messages distinctly instead of repeating page 1.
BACKLOG_PUSH = (0x138C0, 0x1393C, [
    "keep 0x138c0",  # lui $a3, 7
    "keep 0x138c4",  # addiu $a3, $a3, -0x2e64
    "lui $t0, 1",
    "addu $t2, $a3, $t0",
    "lhu $v0, 0x4008($t2)",
    "addiu $t1, $v0, 1",
    "addu $v1, $v0, $a3",
    "sll $v0, $v0, 2",
    "addu $v1, $v1, $t0",
    "addu $a2, $v0, $a3",
    "sw $a0, 8($a2)",
    "sb $a1, 8($v1)",
    "lui $a2, 7",
    "ori $a2, $a2, 0x7f64",
    "addu $a2, $t2, $a2",
    "lw $a0, 0($a2)",
    "addu $a2, $a2, $v0",
    "sw $a0, 4($a2)",
    "slti $a2, $t1, 0x4000",
    "bnez $a2, head_ok",
    "sh $t1, 0x4008($t2)",
    "sh $zero, 0x4008($t2)",
    "head_ok:",
    "lhu $v0, 0x400a($t2)",
    "lh $a0, 0x4008($t2)",
    "bne $a0, $v0, push_done",
    "addiu $a1, $v0, 1",
    "slti $v1, $a1, 0x4000",
    "movz $a1, $zero, $v1",
    "sh $a1, 0x400a($t2)",
    "push_done:",
    "jr $ra",
    "nop",
])


# Labels moved or drawn a size step smaller, one instruction each: (vaddr, the original, the new one). A label's size
# argument $t1 is in steps of 10%: 0 is 100%, -1 90%, -2 80%.
BOXES = [
    # the Deduction Logic header: "Change Mode" and its button icon ran into the Select icon
    (0x26E58, "addiu $a1, $zero, 0xca", "addiu $a1, $zero, 190"),   # the icon
    (0x26E7C, "addiu $a0, $zero, 0xf2", "addiu $a0, $zero, 230"),   # the label
    (0x26E8C, "addiu $t1, $zero, -1", "addiu $t1, $zero, -3"),
    # the audio drama screen: titles and summary at 90%
    (0x23148, "addu $t1, $zero, $zero", "addiu $t1, $zero, -1"),
    (0x231B0, "addu $t1, $zero, $zero", "addiu $t1, $zero, -1"),
    # the database's lower strip: entry titles up to 300 px ran under the Details button
    (0x24AE4, "addu $t1, $zero, $zero", "addiu $t1, $zero, -3"),
    # the Deduction Logic topic line: the longest answers are wider than the bar at full size
    (0x2CBB8, "addu $t1, $zero, $zero", "addiu $t1, $zero, -1"),
    # the name entry: eight letters, not five ("Kazami" was cut to "Kazam"). The two lengths the pause menu asks for
    # (insert.story changes the two the story asks for), and the 32 px cells moved left to make room
    (0x1E020, "addiu $a0, $zero, 5", "addiu $a0, $zero, 8"),
    (0x1E0A0, "addiu $a0, $zero, 5", "addiu $a0, $zero, 8"),
    (0x24EDC, "addiu $s0, $a0, 0x20", "addiu $s0, $a0, 12"),     # the letters
    (0x25938, "addiu $a0, $a0, 0x1e", "addiu $a0, $a0, 10"),     # the bar under the next one
    (0x2623C, "addiu $s1, $zero, 0x20", "addiu $s1, $zero, 12"),  # the letters behind "Is this correct?"
    # open the name entry on the ABC tab (2) instead of Hiragana (0)
    (0x24CE0, "addiu $v0, $zero, 4", "addiu $v0, $zero, 2"),
    (0x24D0C, "sb $zero, 2($s0)", "nop"),
    # centre the Yes/No confirmation dialogs (Return to Title, Name Confirm): 4($s2) is 232 (240-8)
    (0x0A430, "addiu $a0, $a0, 0x10", "addiu $a0, $a0, 8"),     # question line: 232 + 8 - w/2 = 240 - w/2
    (0x0A468, "addiu $a0, $a0, -0x10", "addiu $a0, $a0, -4"),   # Yes text
    (0x0A5A0, "addiu $s0, $s0, -0x10", "addiu $s0, $s0, -4"),   # Yes bracket
    (0x0A498, "addiu $a0, $a0, 0x10", "addiu $a0, $a0, 0x18"),  # No text
    (0x0A504, "addiu $a0, $a0, 0x10", "addiu $a0, $a0, 0x18"),  # No bracket
    # hidden-panel return hint ("x Back"): move left so "Back" clears the right screen edge
    (0x1D410, "addiu $a1, $zero, 0x1a0", "addiu $a1, $zero, 402"),
    (0x1D434, "addiu $a0, $zero, 0x1b8", "addiu $a0, $zero, 426"),
    # Save Play Data header name: Western order (given name slot 9, then surname slot 8; D1)
    (0x1FB40, "addiu $a0, $zero, 8", "addiu $a0, $zero, 9"),
    (0x1FB4C, "addiu $a0, $zero, 9", "addiu $a0, $zero, 8"),
    # Backlog exact-offset hooks: record & restore the exact 0003 page offset so [np]-split pages never softlock
    (0x00BACC, "sw $a3, 0x4010($v1)", "bal 0xb27c"),
    (0x0139DC, "lw $v1, 0x20b8($v0)", "bal 0xb2a0"),
    (0x013A54, "lw $v1, 0x20b8($s0)", "bal 0xb2b8"),
]


def extend_bss(raw, extra=0x10408):
    """Grow PHDR 1's p_memsz and .bss's sh_size for the 16 x 64-byte slot text table (seg1+0xF4D00)
    plus cur_msg_off (seg1+0xF5100) and ring_msg_off[0x4000] (seg1+0xF5104)."""
    phoff = u32(raw, 28)
    phent = u16(raw, 42)
    ph1 = phoff + phent
    msz = u32(raw, ph1 + 20)
    if msz != 0xF4CFC:
        raise ValueError(f"unexpected PHDR 1 p_memsz {msz:#x}")
    pack_into("<I", raw, ph1 + 20, msz + extra)
    shoff = u32(raw, 32)
    shent = u16(raw, 46)
    for i in range(u16(raw, 48)):
        sh = shoff + i * shent
        if u32(raw, sh + 4) == 8 and u32(raw, sh + 12) == 0xAE700:  # SHT_NOBITS .bss
            sz = u32(raw, sh + 20)
            if sz != 0xEC93C:
                raise ValueError(f"unexpected .bss sh_size {sz:#x}")
            pack_into("<I", raw, sh + 20, sz + extra)
            return
    raise ValueError(".bss section header not found")


def engine(boot):
    """BOOT.BIN with the patched readers and boxes."""
    raw = bytearray(boot)
    for start, end, source in (DRAW, WIDTH, TABS, TAB_BRACKET, SLOTS, SLOT_DRAW, BACKLOG_PUSH):
        replace(raw, start, end, source)
    for at, old, new in BOXES:
        if bytes(raw[at + TEXT_OFFSET:at + TEXT_OFFSET + 4]) != assemble([old], at):
            raise ValueError(f"{at:x} is not {old!r}")
        replace(raw, at, at + 4, [new])
    extend_bss(raw)
    return bytes(raw)
