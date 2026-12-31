"""Dialogue string viewer for Hayarigami Portable (ULJS00035, PSP).

Boots cold (or loads a Story Mode savestate such as work/states/ep0_10001.ppst) and renders any
STORY.DAT message(s) or synthetic text strings through the game's own dialogue engine in RAM,
saving screenshots, a contact sheet, and `TEXT <id>` coverage logs for textcover.py.

    python -X utf8 tools/debug/msgview.py --state work/states/ep0_10001.ppst --out work/qa/msgview
        --ids 10001:0,20001:0,30001:0 --text "ASCII proportional check: The quick brown fox!"
        --sheet --verify-distinct
"""
import argparse
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parent))
import warp as warpmod  # noqa: E402
from paths import ROM, ROOT  # noqa: E402
from skill import SCRIPTS, SKILL  # noqa: E402

sys.path.append(str(Path(SKILL) / "scripts"))
import psp  # noqa: E402

# Scratch offset inside loaded STORY.DAT in RAM (label 8001 at 0x1f90 is unused during playback; saved & restored)
SCRATCH_OFF = 0x1F90
SCRATCH_MAX = 0x1800

# Prefix to clear current dialogue page without waiting, reset speed (00CF) and white color (00D8)
CLEAR_PREFIX = bytes([
    0xFF, 6, 0xCC, 0, 0, 3, 0, 0,                                # [e] clear page without waiting
    0xFF, 4, 4, 0,                                               # 0004 end previous message
    0xFF, 6, 0xCF, 0, 2, 0, 0, 0,                                # 00CF normal text speed
    0xFF, 12, 0xD8, 0, 0x80, 0x80, 0x80, 0x80, 0, 0, 0, 0,       # 00D8 white color
])
WAIT_SUFFIX = bytes([
    0xFF, 6, 0xCC, 0, 1, 3, 0, 0,                                # [p] wait for circle
    0xFF, 4, 4, 0,                                               # 0004 end message
])
CHOICE_SUFFIX = bytes([
    0xFF, 4, 4, 0,
    0xFF, 10, 0x72, 0, 0, 0, 0, 0, 2, 0, 0, 0,
    0xFF, 4, 0x73, 0,
    0xFF, 6, 0xCC, 0, 1, 3, 0, 0,
    0xFF, 4, 4, 0,
])
SYNTH_MSG_HDR = bytes([0xFF, 10, 3, 0, 0, 0, 0, 0, 1, 0, 0, 0])  # 0003 standard message header


def load_story_bytes(start_dat=None):
    path = Path(start_dat) if start_dat else ROOT / "work/iso/PSP_GAME/USRDIR/start.dat"
    sd = path.read_bytes()
    cnt, = struct.unpack_from("<I", sd, 0)
    for i in range(cnt):
        nm = sd[4 + i * 24 : 4 + i * 24 + 16].split(b"\x00")[0].decode("ascii")
        o, s = struct.unpack_from("<II", sd, 4 + i * 24 + 16)
        if nm == "STORY.DAT":
            return sd[o : o + s]
    raise RuntimeError(f"STORY.DAT not found in {path}")


def index_story_messages(story):
    """Walk STORY.DAT and return (by_label, by_offset, all_msgs).

    Each message entry is (msg_index, label_id, start_off, stop_off, has_choice).
    """
    start_off, lbl_cnt = struct.unpack_from("<II", story, 0)
    lbl_by_off = {}
    for i in range(lbl_cnt):
        lid, loff = struct.unpack_from("<II", story, 8 + i * 8)
        lbl_by_off[loff] = lid

    pos = start_off
    end = len(story) - 12
    cur_lbl = 0
    all_msgs = []
    by_label = {}
    by_offset = {}
    in_msg = None  # [start_off, label_id, has_choice]

    def close_msg(stop_off):
        nonlocal in_msg
        if in_msg is None:
            return
        s_off, lid, has_choice = in_msg
        idx = len(all_msgs)
        rec = (idx, lid, s_off, stop_off, has_choice)
        all_msgs.append(rec)
        by_label.setdefault(lid, []).append(rec)
        by_offset[s_off] = rec
        in_msg = None

    while pos < end:
        if pos in lbl_by_off:
            close_msg(pos)
            cur_lbl = lbl_by_off[pos]
        b = story[pos]
        if b == 0xFF:
            ln = story[pos + 1]
            op, = struct.unpack_from("<H", story, pos + 2)
            step = (ln + 3) & ~3
            if op == 0x0003:
                close_msg(pos)
                in_msg = [pos, cur_lbl, False]
            elif op == 0x0004:
                close_msg(pos)
            elif op in (0x0001, 0x0002):
                close_msg(pos)
            elif in_msg is not None and op in (0x0066, 0x0067, 0x0068, 0x0069):
                in_msg[2] = True
            pos += step
        elif b == 0x00:
            pos += 1
        else:
            while pos < end and story[pos] not in (0x00, 0xFF):
                pos += 1
    close_msg(end)
    return by_label, by_offset, all_msgs


def build_synthetic_msg(text):
    """Build a standalone 0003 message byte sequence for arbitrary ASCII/Shift-JIS text."""
    lines = text.split("\n")
    body = bytearray()
    for i, line in enumerate(lines):
        if i > 0:
            body += bytes([0xFF, 6, 0xCC, 0, 0, 0, 0, 0])  # [n] newline
        raw = line.encode("cp932", errors="replace")
        xored = bytes(b ^ 0xFF for b in raw)
        body += xored
        pad = (4 - (len(xored) % 4)) % 4
        if pad == 0 and len(xored) > 0:
            pad = 4
        body += b"\x00" * pad
    return SYNTH_MSG_HDR + bytes(body)


def parse_specs(id_specs, text_specs, story):
    """Return list of (item_id, raw_msg_bytes, has_choice)."""
    by_label, by_offset, all_msgs = index_story_messages(story)
    items = []
    for chunk in id_specs:
        for tok in chunk.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok.lower().startswith("0x"):
                off = int(tok, 16)
                if off not in by_offset:
                    raise ValueError(f"no 0003 message at offset {off:#x}")
                idx, lid, s_off, e_off, ch = by_offset[off]
                items.append((f"off_{s_off:06x}", story[s_off:e_off], ch))
            elif ":" in tok:
                head, rest = tok.split(":", 1)
                if "-" in rest:
                    lo, hi = (int(x, 0) for x in rest.split("-", 1))
                    indices = range(lo, hi + 1)
                else:
                    indices = [int(rest, 0)]
                if head.lower() == "msg":
                    for i in indices:
                        idx, lid, s_off, e_off, ch = all_msgs[i]
                        items.append((f"msg_{idx:05d}", story[s_off:e_off], ch))
                else:
                    lid = int(head, 0)
                    if lid not in by_label:
                        raise ValueError(f"no messages in label {lid}")
                    lst = by_label[lid]
                    for i in indices:
                        idx, _, s_off, e_off, ch = lst[i]
                        items.append((f"l{lid}_{i:03d}", story[s_off:e_off], ch))
            else:
                idx = int(tok, 0)
                _, lid, s_off, e_off, ch = all_msgs[idx]
                items.append((f"msg_{idx:05d}", story[s_off:e_off], ch))

    for i, txt in enumerate(text_specs):
        items.append((f"text_{i:02d}", build_synthetic_msg(txt), False))
    return items


def render_items(iso, out_dir, items, *, state=None, sheet=False, crop=None, verify_distinct=False, all_pages=False):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    run = warpmod.start_psp(iso, out, state=state)
    shots = []
    log_lines = []
    try:
        if state:
            cur = 10
            run.run_to(cur)
        else:
            cur = warpmod.boot_to_title(run, has_sysdata=False)
            cur = warpmod.warp_to_label(run, cur, 10001, wait_dialogue=True)

        story_ptr = warpmod.r32(run.ws, warpmod.STORY_PTR)
        orig_scratch = run.ws.mem(story_ptr + SCRATCH_OFF, SCRATCH_MAX)
        try:
            for item_id, msg_bytes, has_choice in items:
                suffix = CHOICE_SUFFIX if has_choice else WAIT_SUFFIX
                blob = CLEAR_PREFIX + msg_bytes + suffix
                if len(blob) > SCRATCH_MAX:
                    raise RuntimeError(f"{item_id}: message too large ({len(blob)} > {SCRATCH_MAX})")
                stop_pc = len(CLEAR_PREFIX) + len(msg_bytes)

                # Write synthetic/copied message block into scratch area and aim ctx0 at it
                warpmod.wbytes(run.ws, story_ptr + SCRATCH_OFF, blob)
                warpmod.w32(run.ws, warpmod.CTX0 + 0x0C, SCRATCH_OFF)
                warpmod.w32(run.ws, warpmod.CTX0 + 0x10, 0)
                warpmod.w8(run.ws, warpmod.CTX0 + 0x00, 1)
                warpmod.w8(run.ws, warpmod.CTX0 + 0x01, 0)

                # Step until the message reaches stop_pc (pressing circle on any internal [w]/[p] waits)
                done = False
                page_no = 0
                # A ten-line Latin diary entry may type for over 720 frames.
                for _ in range(180):
                    cur += 8
                    run.run_to(cur)
                    st, sub, lbl, off, pc, flg = warpmod.read_ctx0(run.ws)
                    if st == 2:
                        # 00C9 timed wait (e.g. chapter title cards or buttonless [np] page turns):
                        # if all_pages and the next command clears the page (00CC 00 03), capture this page first!
                        if all_pages and pc < stop_pc and blob[pc : pc + 8] == bytes([0xFF, 6, 0xCC, 0, 0, 3, 0, 0]):
                            page_no += 1
                            p_shot = Path(run.shot(f"v_{item_id}_p{page_no}.png"))
                            if not psp.blank(str(p_shot)):
                                shots.append((f"{item_id}_p{page_no}", p_shot))
                        warpmod.wbytes(run.ws, warpmod.CTX0 + 0x6E, b"\x00\x00")
                        continue
                    if st == 9 and sub == 1:
                        done = True
                        break
                    if st in (3, 7) and sub == 1:
                        if pc >= stop_pc:
                            done = True
                            break
                        if all_pages:
                            page_no += 1
                            p_shot = Path(run.shot(f"v_{item_id}_p{page_no}.png"))
                            if not psp.blank(str(p_shot)):
                                shots.append((f"{item_id}_p{page_no}", p_shot))
                        # Intermediate wait inside multi-page message: advance
                        cur = warpmod.run_route(run, cur, "6 circle;12 -")
                if not done:
                    st, sub, lbl, off, pc, flg = warpmod.read_ctx0(run.ws)
                    raise RuntimeError(f"{item_id}: timed out waiting for render (st={st} sub={sub} pc={pc:#x}/{stop_pc:#x})")

                cur += 6
                run.run_to(cur)
                shot_path = Path(run.shot(f"v_{item_id}.png"))
                if psp.blank(str(shot_path)):
                    raise RuntimeError(f"{item_id}: rendered blank screenshot")
                shots.append((item_id, shot_path))
                log_lines.append(f"TEXT {item_id}")

                # If a choice menu was left open, confirm it so the next item renders cleanly
                st, _, _, _, _, _ = warpmod.read_ctx0(run.ws)
                if st == 9:
                    cur = warpmod.run_route(run, cur, "6 circle;24 -")
        finally:
            warpmod.wbytes(run.ws, story_ptr + SCRATCH_OFF, orig_scratch)
    finally:
        run.close()

    (out / "textcover.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    if verify_distinct and len(shots) > 1:
        hashes = {}
        for item_id, sp in shots:
            h = hashlib.sha1(sp.read_bytes()).hexdigest()
            if h in hashes:
                raise RuntimeError(f"msgview --verify-distinct failed: {item_id} identical to {hashes[h]}")
            hashes[h] = item_id
        print(f"verify-distinct OK: {len(shots)} unique shots", flush=True)

    if sheet and shots:
        cmd = [sys.executable, "-X", "utf8", f"{SCRIPTS}/sheet.py",
               *(str(sp) for _, sp in shots), "--out", str(out / "sheet.png"), "--cols", "2"]
        if crop:
            cmd += ["--crop", crop, "--zoom", "2"]
        r = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            raise RuntimeError(f"sheet.py failed (exit {r.returncode})")
    print(f"msgview OK: rendered {len(shots)} item(s) -> {out}", flush=True)
    return shots


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", default=str(ROM))
    ap.add_argument("--state", help="optional Story Mode savestate (e.g. work/states/ep0_10001.ppst)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", action="append", default=[], help="STORY.DAT message specs: label:idx[-idx], msg:idx, or 0xOFFSET")
    ap.add_argument("--text", action="append", default=[], help="arbitrary text string to render in the game's box")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--crop", help="optional crop rect x,y,w,h for --sheet (e.g. 0,0,480,272)")
    ap.add_argument("--verify-distinct", action="store_true")
    a = ap.parse_args(argv)

    if not a.ids and not a.text:
        ap.error("provide at least one --ids or --text")
    story = load_story_bytes()
    items = parse_specs(a.ids, a.text, story)
    render_items(a.rom, a.out, items, state=a.state, sheet=a.sheet, crop=a.crop, verify_distinct=a.verify_distinct)


if __name__ == "__main__":
    main()
