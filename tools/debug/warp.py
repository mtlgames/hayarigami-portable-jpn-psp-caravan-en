"""Cold-boot scene warp, savestate regenerator, and edited-save boot verifier for ULJS00035 (PSP).

PPSSPP has no Lua API, so this drives PPSSPPHeadless over psp.py's WebSocket debugger API (memory.read/write).

    python -X utf8 tools/debug/warp.py regen tools/debug/scenes.tsv --rom ISO --out work/states [--jobs 3] [--resume]
                                             [--only a,b] [--make-test-saves] [--sav-cases "work/saves/test_*"]
    python -X utf8 tools/debug/warp.py run SCENE [--rom ISO] --out DIR [--unlock] [--nodes] [--shot-every N]
                                           [--save-state FILE] [--sav DIR] [--plain-save]
    python -X utf8 tools/debug/warp.py make-base-save [--rom ISO] [--out tests/saves/base]
"""
import argparse
import base64
import glob
import os
import re
import shutil
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path(__file__).resolve().parent))
import save as savemod  # noqa: E402
from paths import ROM, ROOT  # noqa: E402
from skill import SKILL  # noqa: E402

sys.path.append(str(Path(SKILL) / "scripts"))
import psp  # noqa: E402

# Verified runtime addresses on ULJS00035 v1.01 (module 'haya' base = 0x08804000)
BASE      = 0x08804000
BONUS_FLG = BASE + 0x0D7540    # u8: enables 3rd Bonus menu entry
MAIN_MODE = BASE + 0x112B00    # u32: MainMode dispatcher state
STORY_PTR = BASE + 0x1274F4    # u32: pointer to loaded STORY.DAT in RAM
CTX0      = BASE + 0x1274F8    # NmsCtl context 0 (0x414 bytes; +0 state, +1 sub, +8 label, +c off, +10 pc, +14 flg)
SYSDATA   = BASE + 0x12CB44    # SystemData (0x940 bytes; +0x800..+0x910 unlock flags, +0x910 max chapter)
SETTINGS  = BASE + 0x12D4C0    # Settings (0x140 bytes)
GAMESTATE = BASE + 0x12D600    # GameState (0xD40 bytes; +0x82 flags, +0x882 names, +0xd0c bits, +0xd12 ch, +0xd15 menu cur)
MENU_ST   = BASE + 0x1467B4    # u8: in-game menu state (1 = interactive)
SELECTER  = BASE + 0x14684C    # Selecter struct (+0x1c = ptr to 9 record ptrs; rec+0x30 = start_label, rec+0x44 = ch)
TITLE_ST  = BASE + 0x147C40    # Title struct (+0 state: 4 = interactive menu; +8 u32 cursor)
TITLE_CUR = BASE + 0x147C48    # u32: title menu cursor (0..11)
ED_RET    = BASE + 0x147C94    # u32: return MainMode after ending movie
ED_ID     = BASE + 0x147C98    # u32: 1 = hyarigami_ed01.pmf, 2 = hyarigami_ed02.pmf
ED_ARG    = BASE + 0x147C9C    # u32: ending movie arg
DB_ST     = BASE + 0x147D00    # u8: OccultFile Database state (1 = grid, 2 = detail view?)
PLAIN_SAVE_INI = Path(__file__).resolve().parent / "ppsspp_plain_save.ini"

# 07D8 logic diagram loads in STORY.DAT: (chapter, diagram_id, label_id, offset)
# Used to auto-preload the chapter's logic diagram when warping past its initial 07D8.
LOGIC_DIAGRAMS = [
    (1, 1,   10001, 0x006ECC),
    (1, 2,   16001, 0x0276FC),
    (1, 3,   11092, 0x02FF00),
    (2, 101, 20011, 0x051408),
    (2, 102, 21001, 0x079AF4),
    (3, 201, 30001, 0x0E6878),
    (3, 202, 36101, 0x13E278),
    (4, 301, 40001, 0x18E30C),
    (5, 401, 50101, 0x1BF780),
    (6, 501, 60001, 0x1EAC2C),
    (7, 601, 70001, 0x21F008),
]

# Named non-label scenes (any "<prefix>_<digits>" story label is also supported dynamically!)
SCENES = {
    # Title & Title submenus
    "title":         {"kind": "title"},
    "title_newgame": {"kind": "title_route", "route": "6 circle;30 -"},
    "title_select":  {"kind": "title_route", "unlock": True, "route": "6 circle;30 -;6 right;20 -;6 circle;180 -", "wait_mode": 0x321},
    "title_load":    {"kind": "title_route", "route": "6 right;20 -;6 circle;120 -", "wait_mode": 0x0B},
    "title_sharing": {"kind": "title_route", "route": "6 right;20 -;6 right;20 -;6 circle;30 -"},
    "title_bonus":   {"kind": "title_route", "unlock": True, "route": "6 right;20 -;6 right;20 -;6 right;20 -;6 circle;30 -"},
    "title_drama":   {"kind": "title_route", "unlock": True, "route": "6 right;20 -;6 right;20 -;6 right;20 -;6 circle;30 -;6 circle;120 -", "wait_mode": 0x12D},
    "title_option":  {"kind": "title_route", "route": "6 left;20 -;6 circle;120 -", "wait_mode": 0x259},

    # In-game Pause Menu & every submenu (entered cleanly from ep0_10001 dialogue)
    "menu_main":      {"kind": "ingame_menu", "item": None, "wait_mode": 0x461},
    "menu_save":      {"kind": "ingame_menu", "item": 0, "wait_mode": 0x0B},
    "menu_load":      {"kind": "ingame_menu", "item": 1, "wait_mode": 0x0B},
    "menu_delete":    {"kind": "ingame_menu", "item": 2, "wait_mode": 0x0B},
    "menu_option":    {"kind": "ingame_menu", "item": 3, "wait_mode": 0x259},
    "menu_db":        {"kind": "ingame_menu", "item": 4, "unlock": True, "wait_mode": 0x1F5},
    "menu_db_entry":  {"kind": "ingame_menu", "item": 4, "unlock": True, "wait_mode": 0x1F5, "post_route": "6 circle;90 -"},
    "menu_name":      {"kind": "ingame_menu", "item": 5, "wait_mode": 0x191},
    "menu_logic":     {"kind": "ingame_menu", "item": 6, "nodes": True, "wait_mode": 0x2BD},
    "menu_select":    {"kind": "ingame_menu", "item": 7, "unlock": True, "confirm_yes": True, "wait_mode": 0x321},
    "menu_title_ask": {"kind": "ingame_menu", "item": 8, "wait_mode": 0x461, "settle": 45},
    "shortcut_menu":  {"kind": "ingame_story", "post_route": "6 square;45 -"},

    # Ending / Credits Movies (.pmf)
    "ending_ed01": {"kind": "ending", "ed_id": 1},
    "ending_ed02": {"kind": "ending", "ed_id": 2},
}

STORY_RE = re.compile(r"^(?:op|ep[0-3]|kirisaki|hitomi|yuka|ranko|label)_(\d+)$")


def w32(ws, addr, val):
    ws.call("memory.write", address=addr, base64=base64.b64encode(struct.pack("<I", val & 0xFFFFFFFF)).decode())


def w8(ws, addr, val):
    ws.call("memory.write", address=addr, base64=base64.b64encode(bytes([val & 0xFF])).decode())


def wbytes(ws, addr, data):
    ws.call("memory.write", address=addr, base64=base64.b64encode(data).decode())


def r32(ws, addr):
    return struct.unpack("<I", ws.mem(addr, 4))[0]


def r8(ws, addr):
    return ws.mem(addr, 1)[0]


def read_ctx0(ws):
    d = ws.mem(CTX0, 24)
    lbl, off, pc, flg = struct.unpack_from("<IIII", d, 8)
    return d[0], d[1], lbl, off, pc, flg


def start_psp(iso, out, *, state=None, memstick=None, extra=(), retries=5):
    emu = psp.find_emu(None)
    last_err = None
    for attempt in range(retries):
        try:
            r = psp.Run(emu, str(iso), str(out), state=state, memstick=memstick, extra=extra)
            r.ws.s.settimeout(300)
            return r
        except (RuntimeError, TimeoutError, OSError) as e:
            last_err = e
            if attempt + 1 < retries:
                time.sleep(3)
    raise last_err


def run_route(run, cur, route_str, shot_every=0):
    for n, keys in psp.parse_route(route_str):
        run.press(keys)
        target = cur + n
        if shot_every > 0:
            nxt = ((cur // shot_every) + 1) * shot_every
            while nxt <= target:
                run.run_to(nxt)
                run.shot(f"f{nxt:06d}.png")
                nxt += shot_every
        run.run_to(target)
        cur = target
    run.press(set())
    return cur


def wait_ram(run, cur, addr, mask, want, max_frames=480, step=10):
    for _ in range(max_frames // step):
        if (r32(run.ws, addr) & mask) == want:
            return cur, True
        cur += step
        run.run_to(cur)
    return cur, (r32(run.ws, addr) & mask) == want


def boot_to_title(run, *, has_sysdata=False):
    """Cold-boot to the interactive Title Menu (MainMode == 0x65, TitleState == 4)."""
    cur = 0
    if not has_sysdata:
        # Handle "start without system data?" prompt (cursor defaults to No -> left, circle)
        cur = run_route(run, cur, "300 -;6 left;45 -;6 circle;45 -")
    else:
        cur = run_route(run, cur, "300 -")
    # Skip disclaimer/op01.pmf/title fade until MainMode == 0x65 and TitleState == 4
    for _ in range(80):
        mm = r32(run.ws, MAIN_MODE)
        ts = r8(run.ws, TITLE_ST)
        if mm == 0x65 and ts == 4:
            return cur
        if mm == 0x65 and ts == 3:
            # Title menu is fading in; do NOT press circle (could accidentally select New Game once state hits 4!)
            cur += 15
            run.run_to(cur)
        else:
            cur = run_route(run, cur, "6 circle;39 -")
    raise RuntimeError(f"boot never reached interactive title menu (mm={r32(run.ws, MAIN_MODE):#x}, ts={r8(run.ws, TITLE_ST)})")


def unlock_all(ws):
    """Unlock Scenario Select, all 200 Database entries, and Bonus features in live RAM."""
    wbytes(ws, SYSDATA + 0x800, b"\xFF" * 0x80)
    wbytes(ws, SYSDATA + 0x880, b"\x05" * 0x10)
    wbytes(ws, SYSDATA + 0x890, b"\xFF" * 0x80)
    w32(ws, SYSDATA + 0x910, 9)
    w8(ws, BONUS_FLG, 1)


def _find_story_label_offset(ws, story_ptr, label_id):
    """Search STORY.DAT header in RAM for label_id; return (table_entry_addr, label_offset)."""
    _, cnt = struct.unpack("<II", ws.mem(story_ptr, 8))
    tbl = ws.mem(story_ptr + 8, cnt * 8)
    for i in range(cnt):
        lid, loff = struct.unpack_from("<II", tbl, i * 8)
        if lid == label_id:
            return story_ptr + 8 + i * 8, loff
    raise ValueError(f"label {label_id} not found in STORY.DAT")


def _diagram_for_label(label_id, label_off, ws, story_ptr):
    """Return diagram id to preload if label_id is after a chapter's 07D8 load, else None."""
    ch = savemod.chapter_for_label(label_id)
    best = None
    for dch, did, dlbl, _ in LOGIC_DIAGRAMS:
        # Label order survives translation. Absolute offsets do not.
        if dch == ch and _find_story_label_offset(ws, story_ptr, dlbl)[1] < label_off:
            best = did
    return best


def warp_to_label(run, cur, label_id, *, wait_dialogue=True, all_flags=False, shot_every=0):
    """From interactive Title Menu (0x65/ts=4), launch any STORY.DAT label cleanly."""
    story_ptr = r32(run.ws, STORY_PTR)
    entry_addr, loff = _find_story_label_offset(run.ws, story_ptr, label_id)
    ch = savemod.chapter_for_label(label_id)

    # Preload chapter's logic diagram if warping past its 07D8 command
    diag = _diagram_for_label(label_id, loff, run.ws, story_ptr)
    saved_pre = None
    if diag is not None and loff >= 0x1FB0:
        preamble = bytes([
            0xFF, 4, 0xDC, 7,                              # 07DC: clear logic diagram
            0xFF, 6, 0xD8, 7, diag & 0xFF, diag >> 8, 0, 0,  # 07D8: load logic diagram
            0xFF, 6, 0xD7, 7, 1, 0, 0, 0,                  # 07D7: enable logic menu entry
        ])
        pre_off = loff - len(preamble)
        saved_pre = (entry_addr, loff, story_ptr + pre_off, run.ws.mem(story_ptr + pre_off, len(preamble)))
        wbytes(run.ws, story_ptr + pre_off, preamble)
        w32(run.ws, entry_addr + 4, pre_off)

    # Point SELECTER rec0 to target_label and chapter_id
    sel_arr = r32(run.ws, SELECTER + 0x1C)
    rec0 = r32(run.ws, sel_arr)
    orig_rec = run.ws.mem(rec0 + 0x30, 0x18)
    w32(run.ws, rec0 + 0x30, label_id)
    w8(run.ws, rec0 + 0x44, ch)

    # Press Circle (New Game -> submenu: cursor=5), wait until cursor==5, press Circle (Start!)
    cur = run_route(run, cur, "6 circle;24 -", shot_every=shot_every)
    cur, _ = wait_ram(run, cur, TITLE_CUR, 0xFFFFFFFF, 5, max_frames=120, step=10)
    cur = run_route(run, cur, "6 circle;60 -", shot_every=shot_every)

    # Wait until Story Mode (0xc9) or Logic (0x2bd) starts our label (or a sibling in the same chapter)
    reached = False
    for _ in range(40):
        mm = r32(run.ws, MAIN_MODE)
        st, sub, lbl, off, pc, flg = read_ctx0(run.ws)
        if mm in (0xC9, 0x2BD) and (lbl == label_id or (lbl != 0 and lbl // 1000 == label_id // 1000)):
            reached = True
            break
        cur = run_route(run, cur, "6 circle;24 -", shot_every=shot_every)

    # Restore SELECTER rec0 so Scenario Select remains unmodified
    wbytes(run.ws, rec0 + 0x30, orig_rec)
    if saved_pre is not None:
        e_addr, orig_loff, pre_addr, orig_bytes = saved_pre
        w32(run.ws, e_addr + 4, orig_loff)
        # Wait until pc moves past preamble before restoring those bytes
        for _ in range(10):
            _, _, _, _, pc, _ = read_ctx0(run.ws)
            if pc >= len(orig_bytes):
                break
            cur += 5
            run.run_to(cur)
        wbytes(run.ws, pre_addr, orig_bytes)

    if not reached:
        st, sub, lbl, off, pc, flg = read_ctx0(run.ws)
        raise RuntimeError(f"warp to label {label_id} failed: mm={r32(run.ws, MAIN_MODE):#x} lbl={lbl}")

    if all_flags:
        wbytes(run.ws, GAMESTATE + 0x82, b"\xFF" * 0x400)
        w32(run.ws, GAMESTATE + 0xD0C, r32(run.ws, GAMESTATE + 0xD0C) | 0x0D)

    if wait_dialogue:
        # Advance through title card / fades until first dialogue box or choice is open and ready
        for _ in range(45):
            st, sub, lbl, off, pc, flg = read_ctx0(run.ws)
            mm = r32(run.ws, MAIN_MODE)
            if mm != 0xC9:
                break
            if st in (3, 7, 9) and sub == 1:
                break
            cur = run_route(run, cur, "6 circle;24 -", shot_every=shot_every)
        cur += 15
        run.run_to(cur)
    else:
        cur += 90
        run.run_to(cur)
    return cur


def parse_flag(expr):
    lhs, val_s = expr.split("=")
    if "&" in lhs:
        addr_s, mask_s = lhs.split("&")
        return int(addr_s, 0), int(mask_s, 0), int(val_s, 0)
    return int(lhs, 0), 0xFFFFFFFF, int(val_s, 0)


def resolve_scene(name):
    if name in SCENES:
        return SCENES[name]
    m = STORY_RE.match(name)
    if m:
        return {"kind": "story", "label": int(m.group(1))}
    raise ValueError(f"unknown scene {name!r}")


def read_scenes(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) not in (2, 3):
            sys.exit(f"{path}: bad line {line!r}: want scene<TAB>addr[&mask]=val[<TAB>frames]")
        name, fexpr = parts[0], parts[1]
        resolve_scene(name)  # validate
        addr, mask, val = parse_flag(fexpr)
        frames = int(parts[2]) if len(parts) == 3 else 3600
        rows.append((name, addr, mask, val, frames))
    return rows


def run_scene(scene_name, iso, out_dir, *, unlock=False, nodes=False, shot_every=0,
              save_state=None, sav=None, plain_save=False, check_flag=None, after=None):
    spec = resolve_scene(scene_name)
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    ms = out / "memstick"
    if sav:
        psp.seed_saves(str(ms), str(sav))
    extra = [f"--appendconfig={PLAIN_SAVE_INI}"] if plain_save else []
    has_sys = (ms / "PSP/SAVEDATA/ULJS00035HDATA00/DATA.BIN").is_file()

    t0 = time.time()
    run = start_psp(iso, out, memstick=str(ms), extra=extra)
    try:
        cur = boot_to_title(run, has_sysdata=has_sys)
        if unlock or spec.get("unlock"):
            unlock_all(run.ws)

        kind = spec["kind"]
        if kind == "title":
            cur += 15
            run.run_to(cur)
        elif kind == "title_route":
            cur = run_route(run, cur, spec["route"], shot_every=shot_every)
            if "wait_mode" in spec:
                cur, ok = wait_ram(run, cur, MAIN_MODE, 0xFFFFFFFF, spec["wait_mode"], max_frames=360, step=10)
                if not ok:
                    raise RuntimeError(f"{scene_name}: expected mode {spec['wait_mode']:#x}, got {r32(run.ws, MAIN_MODE):#x}")
                cur += 30
                run.run_to(cur)
        elif kind == "story":
            cur = warp_to_label(run, cur, spec["label"], wait_dialogue=True, all_flags=nodes, shot_every=shot_every)
        elif kind == "ingame_story":
            cur = warp_to_label(run, cur, 10001, wait_dialogue=True, all_flags=nodes, shot_every=shot_every)
            if spec.get("post_route"):
                cur = run_route(run, cur, spec["post_route"], shot_every=shot_every)
        elif kind == "ingame_menu":
            cur = warp_to_label(run, cur, 10001, wait_dialogue=True, all_flags=(nodes or spec.get("nodes")), shot_every=shot_every)
            cur = run_route(run, cur, "6 triangle;15 -", shot_every=shot_every)
            cur, ok = wait_ram(run, cur, MAIN_MODE, 0xFFFFFFFF, 0x461, max_frames=240, step=10)
            if not ok:
                raise RuntimeError(f"{scene_name}: failed to open in-game menu (mm={r32(run.ws, MAIN_MODE):#x})")
            cur, _ = wait_ram(run, cur, MENU_ST, 0xFF, 1, max_frames=180, step=10)
            item = spec.get("item")
            if item is not None:
                # Set pause menu cursor cleanly and press Circle
                w8(run.ws, GAMESTATE + 0xD15, item)
                cur += 10
                run.run_to(cur)
                cur = run_route(run, cur, "6 circle;30 -", shot_every=shot_every)
                if spec.get("confirm_yes"):
                    cur = run_route(run, cur, "6 left;20 -;6 circle;60 -", shot_every=shot_every)
            if "wait_mode" in spec:
                cur, ok = wait_ram(run, cur, MAIN_MODE, 0xFFFFFFFF, spec["wait_mode"], max_frames=360, step=10)
                if not ok:
                    raise RuntimeError(f"{scene_name}: expected mode {spec['wait_mode']:#x}, got {r32(run.ws, MAIN_MODE):#x}")
            cur += spec.get("settle", 45)
            run.run_to(cur)
            if spec.get("post_route"):
                cur = run_route(run, cur, spec["post_route"], shot_every=shot_every)
        elif kind == "ending":
            # Run the game's own ending-movie sequence (0389 fade BGM -> 038A stop BGM -> 051A hide box -> 07D9 play)
            # so at3_thread_0 stops cleanly, 0x7868 passes, and hyarigami_ed01/02.pmf decodes and displays.
            cur = warp_to_label(run, cur, 10001, wait_dialogue=True, shot_every=shot_every)
            story_ptr = r32(run.ws, STORY_PTR)
            scratch_off = 0x1F90
            ed_id = spec["ed_id"]
            seq = bytes([
                0xFF, 6, 0xCC, 0, 0, 3, 0, 0,       # clear page
                0xFF, 4, 4, 0,                       # end message
                0xFF, 8, 0x89, 3, 1, 0, 0, 0,        # 0389 fade BGM to 0 in 1 frame
                0xFF, 6, 0xC9, 0, 15, 0, 0, 0,       # 00C9 wait 15 frames
                0xFF, 4, 0x8A, 3,                    # 038A stop BGM
                0xFF, 6, 0x1A, 5, 0, 0, 0, 0,        # 051A hide message box
                0xFF, 6, 0xD9, 7, ed_id, 1, 0, 0,    # 07D9 play ending movie (skippable)
            ])
            wbytes(run.ws, story_ptr + scratch_off, seq)
            w32(run.ws, CTX0 + 0x0C, scratch_off)
            w32(run.ws, CTX0 + 0x10, 0)
            w8(run.ws, CTX0 + 0x00, 1)
            w8(run.ws, CTX0 + 0x01, 0)
            cur, _ = wait_ram(run, cur, MAIN_MODE, 0xFFFFFFFF, 0x47F, max_frames=240, step=10)
            # ed01 has a 20.2s black intro (1212f); ed02 has a 3.1s black intro (186f)
            cur += 1350 if ed_id == 1 else 300
            run.run_to(cur)
            for _ in range(10):
                probe = run.shot("_probe.png")
                if not psp.blank(probe):
                    break
                cur += 60
                run.run_to(cur)
            Path(out / "_probe.png").unlink(missing_ok=True)
        else:
            raise ValueError(f"unsupported scene kind {kind!r}")

        shot_path = Path(run.shot("final.png"))
        if psp.blank(str(shot_path)):
            # Give a short extra settle in case a fade just finished
            cur += 90
            run.run_to(cur)
            shot_path = Path(run.shot("final.png"))
        if psp.blank(str(shot_path)):
            raise RuntimeError(f"{scene_name}: final.png is blank")

        if check_flag is not None:
            addr, mask, want = check_flag
            got = r32(run.ws, addr) & mask
            if got != want:
                raise RuntimeError(f"{scene_name}: proof flag {addr:#x}&{mask:#x} got {got:#x}, want {want:#x}")

        if save_state:
            run.save_state(str(save_state))
        if after:
            after(run, cur)

        elapsed = time.time() - t0
        return True, f"OK {scene_name:18s} f={cur:4d} mm={r32(run.ws, MAIN_MODE):#05x} ({elapsed:.1f}s)", shot_path
    finally:
        run.close()


def make_base_save(iso, out_dir):
    """Create game-written plain saves (ULJS00035HDATA00 + ULJS00035HDATA01) into out_dir."""
    out = Path(out_dir)
    run_dir = ROOT / "work/qa/make_base_save"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    ms = run_dir / "memstick"
    run = start_psp(iso, run_dir, memstick=str(ms), extra=[f"--appendconfig={PLAIN_SAVE_INI}"])
    try:
        cur = boot_to_title(run, has_sysdata=False)
        cur = warp_to_label(run, cur, 10001, wait_dialogue=True)
        # Open in-game menu -> Save (item 0)
        cur = run_route(run, cur, "6 triangle;15 -")
        cur, _ = wait_ram(run, cur, MAIN_MODE, 0xFFFFFFFF, 0x461, max_frames=240, step=10)
        cur, _ = wait_ram(run, cur, MENU_ST, 0xFF, 1, max_frames=180, step=10)
        w8(run.ws, GAMESTATE + 0xD15, 0)
        cur += 10
        run.run_to(cur)
        cur = run_route(run, cur, "6 circle;120 -")
        # Prompt: "create new system data?" defaults to No -> press left, circle!
        cur = run_route(run, cur, "6 left;30 -;6 circle;120 -")
        # Step through PSP savedata UI to create HDATA00 (System Data), press cross on "Save completed", then HDATA01 (Play Data)
        closed_sys = False
        for _ in range(20):
            h0 = ms / "PSP/SAVEDATA/ULJS00035HDATA00/DATA.BIN"
            h1 = ms / "PSP/SAVEDATA/ULJS00035HDATA01/DATA.BIN"
            if h0.is_file() and not closed_sys:
                # Dismiss "Save completed" (× Back) so the game proceeds to Play Data save
                cur = run_route(run, cur, "60 -;6 cross;120 -")
                closed_sys = True
                continue
            if h0.is_file() and h1.is_file():
                cur += 90
                run.run_to(cur)
                break
            cur = run_route(run, cur, "6 circle;90 -")
        run.shot("saved.png")
    finally:
        run.close()

    h0_dir = ms / "PSP/SAVEDATA/ULJS00035HDATA00"
    h1_dir = ms / "PSP/SAVEDATA/ULJS00035HDATA01"
    if not (h0_dir / "DATA.BIN").is_file() or not (h1_dir / "DATA.BIN").is_file():
        sys.exit(f"failed to create both HDATA00 and HDATA01 in {ms / 'PSP/SAVEDATA'}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(h0_dir, out / "ULJS00035HDATA00")
    shutil.copytree(h1_dir, out / "ULJS00035HDATA01")
    savemod.cmd_info(out)
    print(f"wrote base saves to {out}")


def verify_save_case(iso, sav_dir, out_root):
    """Cold-boot an edited plain save through Continue -> Load Slot 1 and prove RAM matches."""
    sav_path = Path(sav_dir)
    play_bin = sav_path / "ULJS00035HDATA01/DATA.BIN"
    if not play_bin.is_file():
        play_bin = sav_path / "DATA.BIN"
    info = savemod.inspect_play(play_bin.read_bytes())
    case_name = sav_path.name
    run_dir = Path(out_root) / "_run" / f"sav_{case_name}"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    ms = run_dir / "memstick"
    psp.seed_saves(str(ms), str(sav_path))
    has_sys = (ms / "PSP/SAVEDATA/ULJS00035HDATA00/DATA.BIN").is_file()

    t0 = time.time()
    run = start_psp(iso, run_dir, memstick=str(ms), extra=[f"--appendconfig={PLAIN_SAVE_INI}"])
    try:
        cur = boot_to_title(run, has_sysdata=has_sys)
        # Title Menu: right -> item 1 (Continue / 続きから) -> circle -> Load dialog (0x0b)
        # Note: when HDATA00+HDATA01 exist, cursor might already default to Continue (item 1)! Check TITLE_CUR!
        if r32(run.ws, TITLE_CUR) == 0:
            cur = run_route(run, cur, "6 right;24 -")
        cur = run_route(run, cur, "6 circle;90 -")
        cur, ok = wait_ram(run, cur, MAIN_MODE, 0xFFFFFFFF, 0x0B, max_frames=240, step=10)
        if not ok:
            raise RuntimeError(f"sav {case_name}: failed to enter Load screen (mm={r32(run.ws, MAIN_MODE):#x})")
        # Step through PSP savedata Load dialog until MainMode enters Story Mode (0xc9)
        # Note: after "Load completed", PSP firmware dialog waits on cross (× Back)
        loaded = False
        for step_i in range(20):
            if r32(run.ws, MAIN_MODE) == 0xC9:
                loaded = True
                break
            btn = "cross" if step_i >= 4 and step_i % 2 == 1 else "circle"
            cur = run_route(run, cur, f"6 {btn};60 -")
        if not loaded:
            run.shot("fail.png")
            raise RuntimeError(f"sav {case_name}: never loaded into Story Mode (mm={r32(run.ws, MAIN_MODE):#x})")
        # Let loaded label render its first visible frame
        for _ in range(25):
            st, sub, lbl, off, pc, flg = read_ctx0(run.ws)
            if st in (3, 7, 9) and sub == 1:
                break
            cur = run_route(run, cur, "6 circle;24 -")
        cur += 15
        run.run_to(cur)
        shot = Path(run.shot("final.png"))
        if psp.blank(str(shot)):
            raise RuntimeError(f"sav {case_name}: blank final shot after load")

        # Verify RAM state matches the edited save!
        _, _, got_lbl, _, _, _ = read_ctx0(run.ws)
        got_ch = r8(run.ws, GAMESTATE + savemod.OFF_CHAPTER)
        got_sur = run.ws.mem(GAMESTATE + savemod.OFF_NAMES_BASE + 8 * 32, 32).split(b"\x00")[0].decode("cp932", "replace")
        got_giv = run.ws.mem(GAMESTATE + savemod.OFF_NAMES_BASE + 9 * 32, 32).split(b"\x00")[0].decode("cp932", "replace")
        if got_ch != info["chapter"]:
            raise RuntimeError(f"sav {case_name}: chapter got {got_ch}, want {info['chapter']}")
        if got_lbl // 1000 != info["label_id"] // 1000:
            raise RuntimeError(f"sav {case_name}: label got {got_lbl}, want ~{info['label_id']}")
        if got_sur != info["surname"] or got_giv != info["given"]:
            raise RuntimeError(f"sav {case_name}: name got {got_sur!r}/{got_giv!r}, want {info['surname']!r}/{info['given']!r}")

        dest_png = Path(out_root) / f"sav_{case_name}.png"
        shutil.copy2(shot, dest_png)
        elapsed = time.time() - t0
        return True, f"OK sav:{case_name:14s} ch={got_ch} lbl={got_lbl} name={got_sur}/{got_giv} ({elapsed:.1f}s)"
    finally:
        run.close()


def cmd_regen(args):
    iso = Path(args.rom)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = read_scenes(args.scenes)
    if args.only:
        want = {x.strip() for x in args.only.split(",") if x.strip()}
        rows = [r for r in rows if r[0] in want]
        if not rows:
            sys.exit(f"no scenes matched --only {args.only!r}")

    iso_mtime = iso.stat().st_mtime
    todo = []
    skipped = 0
    for name, addr, mask, val, frames in rows:
        st_path = out / f"{name}.ppst"
        png_path = out / f"{name}.png"
        if args.resume and st_path.is_file() and png_path.is_file() and st_path.stat().st_mtime >= iso_mtime:
            skipped += 1
            continue
        todo.append((name, addr, mask, val, frames))

    print(f"regen: {len(todo)} to run, {skipped} cached (--jobs {args.jobs})", flush=True)
    failed = []

    def worker(row):
        name, addr, mask, val, _frames = row
        run_dir = out / "_run" / name
        st_path = out / f"{name}.ppst"
        png_path = out / f"{name}.png"
        last_err = None
        for attempt in range(2):
            try:
                ok, msg, shot = run_scene(
                    name, iso, run_dir,
                    save_state=st_path, check_flag=(addr, mask, val),
                )
                shutil.copy2(shot, png_path)
                return True, msg
            except Exception as e:
                last_err = e
                if attempt == 0:
                    time.sleep(2)
        return False, f"FAIL {name}: {last_err}"

    if todo:
        with ThreadPoolExecutor(max_workers=args.jobs) as ex:
            futs = [ex.submit(worker, r) for r in todo]
            for fut in as_completed(futs):
                ok, msg = fut.result()
                print(msg, flush=True)
                if not ok:
                    failed.append(msg)

    sav_patterns = list(args.sav_cases or [])
    if args.make_test_saves:
        base = ROOT / "tests/saves/base"
        if not (base / "ULJS00035HDATA01/DATA.BIN").is_file():
            print("creating tests/saves/base first...", flush=True)
            make_base_save(iso, base)
        test_dir = ROOT / "work/saves"
        test_dir.mkdir(parents=True, exist_ok=True)
        savemod.main(["edit", str(base), str(test_dir / "test_ep2"),
                      "--label", "30001", "--surname", "田中", "--given", "太郎",
                      "--playtime", "12:34:56", "--unlock-sys"])
        savemod.main(["edit", str(base), str(test_dir / "test_stress"),
                      "--label", "20001", "--stress"])
        sav_patterns.append(str(test_dir / "test_*"))

    sav_dirs = []
    for pat in sav_patterns:
        sav_dirs.extend(sorted(Path(p) for p in glob.glob(pat) if Path(p).is_dir()))
    if sav_dirs:
        print(f"verifying {len(sav_dirs)} edited save case(s)...", flush=True)
        with ThreadPoolExecutor(max_workers=min(args.jobs, len(sav_dirs))) as ex:
            futs = [ex.submit(verify_save_case, iso, sd, out) for sd in sav_dirs]
            for fut in as_completed(futs):
                try:
                    ok, msg = fut.result()
                    print(msg, flush=True)
                    if not ok:
                        failed.append(msg)
                except Exception as e:
                    msg = f"FAIL sav: {e}"
                    print(msg, flush=True)
                    failed.append(msg)

    if failed:
        print(f"\nREGEN FAILED ({len(failed)} errors):", flush=True)
        for f in failed:
            print("  " + f, flush=True)
        sys.exit(1)
    print(f"REGEN OK ({len(rows)} scenes, {len(sav_dirs)} save cases)", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run")
    p_run.add_argument("scene")
    p_run.add_argument("--rom", default=str(ROM))
    p_run.add_argument("--out", required=True)
    p_run.add_argument("--unlock", action="store_true")
    p_run.add_argument("--nodes", action="store_true")
    p_run.add_argument("--shot-every", type=int, default=0)
    p_run.add_argument("--save-state")
    p_run.add_argument("--sav")
    p_run.add_argument("--plain-save", action="store_true")

    p_regen = sub.add_parser("regen")
    p_regen.add_argument("scenes")
    p_regen.add_argument("--rom", default=str(ROM))
    p_regen.add_argument("--out", default=str(ROOT / "work/states"))
    p_regen.add_argument("--jobs", type=int, default=3)
    p_regen.add_argument("--resume", action="store_true")
    p_regen.add_argument("--only")
    p_regen.add_argument("--make-test-saves", action="store_true")
    p_regen.add_argument("--sav-cases", action="append")

    p_base = sub.add_parser("make-base-save")
    p_base.add_argument("--rom", default=str(ROM))
    p_base.add_argument("--out", default=str(ROOT / "tests/saves/base"))

    a = ap.parse_args(argv)
    if a.cmd == "run":
        _, msg, _ = run_scene(
            a.scene, a.rom, a.out, unlock=a.unlock, nodes=a.nodes,
            shot_every=a.shot_every, save_state=a.save_state, sav=a.sav, plain_save=a.plain_save,
        )
        print(msg)
    elif a.cmd == "regen":
        cmd_regen(a)
    elif a.cmd == "make-base-save":
        make_base_save(a.rom, a.out)


if __name__ == "__main__":
    main()
