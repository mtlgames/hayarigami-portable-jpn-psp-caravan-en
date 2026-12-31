"""Phase 8 Emulator QA tour for Hayarigami Portable (ULJS00035, PSP).

Runs cold-boot PPSSPPHeadless tours across every menu, all 9 chapters (full frames + 2x dialogue crops),
every docs/phase7.md check (placed lines, logic prompts, registration banner, scene art, long strips),
stress saves (WWWWWWWW/999:59:59, A/B 00:00:01, plus 2x zoomed field crops), and all 4 movies.

    python -X utf8 tools/qa_tour.py --rom build/hayarigami_portable_en.iso --out work/qa/tour --frames work/qa/frames_en --cover work/qa/cover
    python -X utf8 tools/qa_tour.py --rom rom/Hayarigami_Portable_JPN_PSP-Caravan.iso --out work/qa/tour_jp --frames work/qa/frames_jp
    python -X utf8 tools/qa_tour.py --only menus_title,menus_name --rom build/hayarigami_portable_en.iso --out work/qa/tour --frames work/qa/frames_en --cover work/qa/cover

Every job runs in an isolated subprocess managed by $SKILL/scripts/pool.py (worker cap 4, per-job timeout
with process-tree kill, automatic retry on failure). Contact sheets land directly under --out (for qa_gate.py);
raw frames land under --frames (for inkbox.py / ocr_jp.py / debugging).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent / "debug"))
import archives  # noqa: E402
import english as engmod  # noqa: E402
import insert  # noqa: E402
import iso9660  # noqa: E402
import msgview  # noqa: E402
import save as savemod  # noqa: E402
import textbanks  # noqa: E402
import warp  # noqa: E402
from paths import BUILD, ROM, ROOT  # noqa: E402
from skill import SCRIPTS, SKILL  # noqa: E402

sys.path.append(str(Path(SKILL) / "scripts"))
import pool  # noqa: E402
import psp  # noqa: E402

PY = [sys.executable, "-X", "utf8"]
SHEET = str(Path(SCRIPTS) / "sheet.py")
DLG_CROP = "0,148,480,124"

PLACED_IDS = [
    "story:004680", "story:04fd6c", "story:04fcb4",
    "story:05e050", "story:0644e0", "story:0645a0", "story:07a3c8", "story:07a7b4",
    "story:07a838", "story:07a980", "story:07ac24", "story:07ae44", "story:07b25c",
    "story:07b480", "story:07b4e8", "story:0c6d9c", "story:0c6f2c", "story:0c7c80",
    "story:1b1b14", "story:1ea618", "story:1edb78", "story:214338", "story:21cefc",
]

LOGIC_PROMPT_SPECS = [
    ("p_00c600", 10041, "story:00c600"),
    ("p_01271c", 10044, "story:01271c"),
    ("p_00c04c", 18002, "story:00c04c"),
    ("p_00c090", 18002, "story:00c090"),
    ("p_00c0d0", 18002, "story:00c0d0"),
    ("p_00e410", 10072, "story:00e410"),
    ("p_014c74", 10065, "story:014c74"),
]

# Chapter tour definitions: (job_name, sheet_stem, [(label_name, steps_to_advance), ...])
CHAPTERS = [
    ("ch0_prologue", "ch0_prologue", [("op_1", 10)]),
    ("ch1_ep0", "ch1_ep0", [("ep0_10001", 6), ("ep0_11001", 5), ("ep0_16001", 5), ("ep0_18001", 5)]),
    ("ch2_ep1", "ch2_ep1", [("ep1_20001", 6), ("ep1_21001", 5), ("ep1_29000", 5)]),
    ("ch3_ep2", "ch3_ep2", [("ep2_30001", 6), ("ep2_31001", 5), ("ep2_39000", 5)]),
    ("ch4_finale", "ch4_finale", [("ep3_40001", 6), ("ep3_41001", 5), ("ep3_41052", 5)]),
    ("ch5_kirisaki", "ch5_kirisaki", [("kirisaki_50001", 7), ("kirisaki_51001", 6)]),
    ("ch6_hitomi", "ch6_hitomi", [("hitomi_60001", 7), ("hitomi_69902", 6)]),
    ("ch7_yuuka", "ch7_yuuka", [("yuka_70001", 7), ("yuka_79902", 6)]),
    ("ch8_ranko", "ch8_ranko", [("ranko_80001", 7), ("ranko_80091", 9)]),
]


def is_english_iso(iso_path):
    return Path(iso_path).resolve() != ROM.resolve()


def load_story_from_iso(iso_path):
    with Path(iso_path).open("rb") as f:
        for name, lba, size, _ in iso9660.listing(f):
            if name.lower().endswith("/start.dat"):
                f.seek(lba * 2048)
                return archives.unpack_start(f.read(size))["STORY.DAT"]
    raise RuntimeError(f"start.dat not found in {iso_path}")


def story_entry_spans(iso_path):
    """Return (story_bytes, {entry_id: (pos, end)}) for either the original JP ISO or the built English ISO."""
    story = load_story_from_iso(iso_path)
    orig_story = load_story_from_iso(ROM)
    bank = textbanks.Story(orig_story)
    if not is_english_iso(iso_path):
        return story, {e.id: (e.pos, e.end) for e in bank.entries if not e.data}

    # Replay insert.story's exact offset tracking against the current English translations
    texts = engmod.translations()
    for e in bank.entries:
        if not e.data and texts.get(e.id) is None:
            texts[e.id] = e.jp
    slots = {}
    for e in bank.entries:
        if e.box in ("msg", "logic_prompt", "residue"):
            continue
        op = struct.unpack_from("<H", bank.raw, e.pos + 2)[0]
        from textcodec import ARG_TEXT, command, pad
        header = bank.raw[e.pos + 4 : e.pos + 4 + ARG_TEXT[op][1]]
        if op == 0x3E9:
            import fit
            header = header[:2] + bytes([fit.CELLS]) + header[3:]
        raw = (insert.latin(texts[e.id], wide=False, invert=True) if op == 0x579
               else insert.latin(texts[e.id], invert=True)) + b"\0"
        slots[e.pos] = command(op, header + (pad(raw, 2) if op == 0x579 else raw))

    out_len = 0
    cursor = 0
    spans = {}
    for e in bank.entries:
        if e.data or e.start < cursor:
            continue
        delta = out_len - cursor
        out_len += e.start - cursor
        cursor = e.start
        new_pos = e.pos + delta
        if e.pos in slots:
            blob = slots[e.pos]
            out_len += len(blob)
            spans[e.id] = (new_pos, out_len)
        elif e.box == "msg":
            size = e.start - e.pos
            head = bytearray(bank.raw[e.pos : e.start])
            used = insert.choice_lines(texts[e.id])
            if used > 3:
                y = struct.unpack_from("<H", head, 6)[0]
                struct.pack_into("<H", head, 6, max(0, y - insert.LINE_PX * (used - 3)))
            blob = insert.pages(texts[e.id], bytes(head), slots, False)
            out_len += len(blob)
            spans[e.id] = (new_pos, out_len)
        else:
            blob = insert.message(texts[e.id], slots, e.box == "logic_prompt")
            out_len += len(blob)
            spans[e.id] = (new_pos, out_len)
        cursor = e.end
    return story, spans


def make_sheet(shots, out_png, *, cols=2, crop=None, zoom=1):
    shots = [str(p) for p in shots if Path(p).is_file()]
    if not shots:
        raise RuntimeError(f"no screenshots to build {out_png}")
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    cmd = [*PY, SHEET, *shots, "--out", str(out_png), "--cols", str(cols)]
    if crop:
        cmd += ["--crop", crop]
    if zoom > 1:
        cmd += ["--zoom", str(zoom)]
    r = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"sheet.py failed for {out_png}: {r.stderr or r.stdout}")


def write_cover(cover_dir, job_name, ids):
    if not cover_dir:
        return
    d = Path(cover_dir) / job_name
    d.mkdir(parents=True, exist_ok=True)
    lines = [f"TEXT {engmod.string_key(i):08X} {i}" for i in sorted(set(ids))]
    (d / "log.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def unique_shots(shots):
    """Drop byte-identical consecutive shots so sheets stay compact."""
    out, last = [], None
    for p in shots:
        h = hashlib.sha1(Path(p).read_bytes()).hexdigest()
        if h != last:
            out.append(p)
            last = h
    return out


def ids_for_boxes(*boxes):
    out = []
    for fn in sorted((ROOT / "script").glob("*.json")):
        for e in json.loads(fn.read_text(encoding="utf-8")):
            if e.get("status") != "data" and e.get("box") in boxes:
                out.append(e["id"])
    return out


def ids_for_labels(*labels):
    want = set(labels)
    out = []
    for fn in sorted((ROOT / "script").glob("story_*.json")):
        for e in json.loads(fn.read_text(encoding="utf-8")):
            if e.get("status") != "data" and e.get("label") in want:
                out.append(e["id"])
    return out


# ---------------- Job implementations ----------------

def job_menus_title(iso, out, frames, cover):
    fdir = frames / "menus_title"
    shots = []
    for sc in ("title", "title_newgame", "title_sharing", "title_bonus"):
        _, _, sp = warp.run_scene(sc, iso, fdir / sc, unlock=True)
        shots.append(sp)
    # Also capture WLAN-off warning on Sharing
    def wlan_after(run, cur):
        cur = warp.run_route(run, cur, "6 circle;120 -")
        cur, ok = warp.wait_ram(run, cur, warp.MAIN_MODE, 0xFFFFFFFF, 0x385, max_frames=240, step=1)
        if ok:
            state = warp.BASE + 0x147CF0
            cur, ok2 = warp.wait_ram(run, cur, state, 0xFF, 1, max_frames=90, step=1)
            if ok2:
                warp.w8(run.ws, state, 10)
            cur = warp.run_route(run, cur, "100 -")
            run.shot("wlan_warn.png")
    warp.run_scene("title_sharing", iso, fdir / "wlan", unlock=True, after=wlan_after)
    if (fdir / "wlan/wlan_warn.png").is_file():
        shots.append(fdir / "wlan/wlan_warn.png")
    make_sheet(shots, out / "menus/title_main.png", cols=2)
    write_cover(cover, "menus_title", ids_for_boxes("sharing"))


def job_menus_options(iso, out, frames, cover):
    fdir = frames / "menus_options"
    shots = []
    def opt_after(run, cur):
        shots.append(Path(run.shot("01_opt.png")))
        cur = warp.run_route(run, cur, "6 up;25 -;6 circle;60 -")
        shots.append(Path(run.shot("02_toggle.png")))
        cur = warp.run_route(run, cur, "6 circle;60 -")
        shots.append(Path(run.shot("03_keycfg.png")))
    warp.run_scene("title_option", iso, fdir / "opt", after=opt_after)
    make_sheet(shots, out / "menus/options_config.png", cols=1)
    write_cover(cover, "menus_options", ids_for_boxes("key_config"))


def job_menus_select(iso, out, frames, cover):
    fdir = frames / "menus_select"
    shots = []
    def sel_after(run, cur):
        shots.append(Path(run.shot("00_ep0.png")))
        for i in range(1, 8):
            cur = warp.run_route(run, cur, "6 right;35 -")
            shots.append(Path(run.shot(f"{i:02d}_ch.png")))
    warp.run_scene("title_select", iso, fdir / "sel", unlock=True, after=sel_after)
    make_sheet(shots, out / "menus/scenario_select.png", cols=2)
    write_cover(cover, "menus_select", ids_for_boxes("chapter_title", "chapter_short"))


def job_menus_drama(iso, out, frames, cover):
    fdir = frames / "menus_drama"
    shots = []
    def drama_after(run, cur):
        shots.append(Path(run.shot("00_n1.png")))
        for i in range(1, 6):
            cur = warp.run_route(run, cur, "6 down;30 -")
            shots.append(Path(run.shot(f"{i:02d}_n{i+1}.png")))
        # Start playing Night 6 to capture trplay overlay ("Playing", "x Stop")
        cur = warp.run_route(run, cur, "6 circle;90 -")
        shots.append(Path(run.shot("06_playing.png")))
    warp.run_scene("title_drama", iso, fdir / "drama", unlock=True, after=drama_after)
    make_sheet(shots[:4], out / "menus/audio_drama.png", cols=1)
    if len(shots) > 4:
        make_sheet(shots[4:], out / "menus/audio_drama_2.png", cols=1)
    write_cover(cover, "menus_drama", ids_for_boxes("drama_title", "drama_body"))


def job_menus_pause(iso, out, frames, cover):
    fdir = frames / "menus_pause"
    shots = []
    for sc in ("menu_main", "menu_title_ask", "shortcut_menu"):
        _, _, sp = warp.run_scene(sc, iso, fdir / sc)
        shots.append(sp)
    # Backlog + hidden-panel return hint
    def extra_after(run, cur):
        cur = warp.run_route(run, cur, "6 circle;90 -;6 circle;80 -;6 square;20 -;6 up;50 -")
        shots.append(Path(run.shot("backlog_top.png")))
        cur = warp.run_route(run, cur, "6 left;40 -")
        shots.append(Path(run.shot("backlog_open.png")))
        cur = warp.run_route(run, cur, "6 cross;30 -")
        warp.wbytes(run.ws, warp.BASE + 0x146748, bytes([3, 2]))
        cur = warp.run_route(run, cur, "45 -")
        shots.append(Path(run.shot("panel_hint.png")))
    warp.run_scene("ep0_10001", iso, fdir / "extra", after=extra_after)
    make_sheet(shots, out / "menus/pause_shortcut.png", cols=1)
    write_cover(cover, "menus_pause", ids_for_boxes("pause_menu", "shortcut", "dialog", "answer", "menu"))


def job_menus_name(iso, out, frames, cover):
    fdir = frames / "menus_name"
    shots = []
    def name_after(run, cur):
        shots.append(Path(run.shot("00_init.png")))
        for i in range(1, 4):
            cur = warp.run_route(run, cur, "6 rtrigger;25 -")
            shots.append(Path(run.shot(f"{i:02d}_tab.png")))
        # Return to initial tab (one more R trigger), press start for confirm dialog
        cur = warp.run_route(run, cur, "6 rtrigger;25 -;6 start;45 -")
        shots.append(Path(run.shot("04_confirm.png")))
    warp.run_scene("menu_name", iso, fdir / "name", after=name_after)
    # Also test story-triggered name entry prompt (03E9)
    def story_name_after(run, cur):
        story = load_story_from_iso(iso)
        marker = bytes.fromhex("e9030800") if is_english_iso(iso) else bytes.fromhex("e90308000501")
        pos = story.index(marker) - 2
        blob = msgview.CLEAR_PREFIX + story[pos : pos + 160]
        story_ptr = warp.r32(run.ws, warp.STORY_PTR)
        warp.wbytes(run.ws, story_ptr + msgview.SCRATCH_OFF, blob)
        warp.w32(run.ws, warp.CTX0 + 0x0C, msgview.SCRATCH_OFF)
        warp.w32(run.ws, warp.CTX0 + 0x10, 0)
        warp.w8(run.ws, warp.CTX0, 1)
        warp.w8(run.ws, warp.CTX0 + 1, 0)
        cur = warp.run_route(run, cur, "90 -")
        shots.append(Path(run.shot("05_story_prompt.png")))
    warp.run_scene("ep0_10001", iso, fdir / "story_name", after=story_name_after)
    # Add a 2x zoom crop of the top-right tab row ("Hiragana Katakana [ABC] Kanji") so tabs are crystal clear
    z_tab = fdir / "tabs_2x.png"
    if (fdir / "name/00_init.png").is_file():
        subprocess.run([*PY, SHEET, str(fdir / "name/00_init.png"),
                        "--crop", "240,18,240,48", "--zoom", "2", "--out", str(z_tab)],
                       cwd=ROOT, check=True, stdin=subprocess.DEVNULL, capture_output=True)
    make_sheet(shots + ([z_tab] if z_tab.is_file() else []), out / "menus/name_entry.png", cols=1)
    write_cover(cover, "menus_name", ids_for_boxes("name_default", "name_prompt", "name_tab", "name_menu", "name_confirm"))


def job_menus_database(iso, out, frames, cover):
    fdir = frames / "menus_database"
    shots = []
    def db_after(run, cur):
        shots.append(Path(run.shot("00_grid.png")))
        # Open entry #1
        cur = warp.run_route(run, cur, "6 circle;90 -")
        shots.append(Path(run.shot("01_entry1.png")))
        cur = warp.run_route(run, cur, "6 cross;45 -")
        # Navigate to entry #83 (row 4, col 2 on 20-col grid? Actually DB grid is 20 cols x 10 rows -> 0-based 82 = row 4, col 2)
        # Wait: let's check longest entry #89 (marker_tour used 8 right + 4 down -> index 4*20+8 = 88 -> #89!)
        # So #83 (0-based 82) is 4 down + 2 right!
        cur = warp.run_route(run, cur, "6 down;12 -;" * 4 + "6 right;12 -;" * 2 + "15 -")
        shots.append(Path(run.shot("02_long_title_83.png")))
        cur = warp.run_route(run, cur, "6 circle;90 -")
        shots.append(Path(run.shot("03_entry83_open.png")))
        cur = warp.run_route(run, cur, "6 cross;45 -")
        # Move right 6 more to #89 (longest body)
        cur = warp.run_route(run, cur, "6 right;12 -;" * 6 + "15 -")
        shots.append(Path(run.shot("04_entry89_grid.png")))
        cur = warp.run_route(run, cur, "6 circle;90 -")
        shots.append(Path(run.shot("05_entry89_top.png")))
        cur = warp.run_route(run, cur, "950 down;45 -")
        shots.append(Path(run.shot("06_entry89_end.png")))
    warp.run_scene("menu_db", iso, fdir / "db", unlock=True, after=db_after)
    make_sheet(shots, out / "menus/database.png", cols=2)
    write_cover(cover, "menus_database", ids_for_boxes("database", "digit", "occult_title", "occult_body"))


def job_menus_logic(iso, out, frames, cover):
    fdir = frames / "menus_logic"
    shots = []
    def logic_after(run, cur):
        shots.append(Path(run.shot("00_board.png")))
        cur = warp.run_route(run, cur, "6 select;40 -")
        shots.append(Path(run.shot("01_kw_list.png")))
        cur = warp.run_route(run, cur, "6 down;20 -;6 circle;40 -")
        shots.append(Path(run.shot("02_kw_pick.png")))
        cur = warp.run_route(run, cur, "6 cross;25 -;6 square;40 -")
        shots.append(Path(run.shot("03_mode_toggle.png")))
        cur = warp.run_route(run, cur, "6 circle;40 -")
        shots.append(Path(run.shot("04_topic_line.png")))
        cur = warp.run_route(run, cur, "6 square;40 -;10 left;6 up;25 -;6 circle;60 -")
        shots.append(Path(run.shot("05_profile.png")))
        cur = warp.run_route(run, cur, "6 circle;60 -")
        shots.append(Path(run.shot("06_profile_detail.png")))
    warp.run_scene("menu_logic", iso, fdir / "ep0_logic", nodes=True, after=logic_after)

    # Also open Logic Board in Episode 1 (21001, diagram 102) where the longest 45-char logic_topic lives!
    def ep1_logic_after(run, cur):
        cur = warp.run_route(run, cur, "6 triangle;15 -")
        cur, ok = warp.wait_ram(run, cur, warp.MAIN_MODE, 0xFFFFFFFF, 0x461, max_frames=240, step=10)
        if ok:
            cur, _ = warp.wait_ram(run, cur, warp.MENU_ST, 0xFF, 1, max_frames=180, step=10)
            warp.w8(run.ws, warp.GAMESTATE + 0xD15, 6)  # Logic menu
            cur += 10
            run.run_to(cur)
            cur = warp.run_route(run, cur, "6 circle;60 -")
            cur, ok2 = warp.wait_ram(run, cur, warp.MAIN_MODE, 0xFFFFFFFF, 0x2BD, max_frames=240, step=10)
            if ok2:
                cur = warp.run_route(run, cur, "45 -;6 square;40 -;6 circle;40 -")
                shots.append(Path(run.shot("07_ep1_long_topic.png")))
    warp.run_scene("ep1_21001", iso, fdir / "ep1_logic", nodes=True, after=ep1_logic_after)
    make_sheet(shots[:4], out / "menus/logic_board.png", cols=1)
    if len(shots) > 4:
        # Also include a 2x zoom crop of the top "[square] Change Mode" header from tile 03_mode_toggle
        z_hdr = fdir / "mode_hdr_2x.png"
        if (fdir / "ep0_logic/03_mode_toggle.png").is_file():
            subprocess.run([*PY, SHEET, str(fdir / "ep0_logic/03_mode_toggle.png"),
                            "--crop", "0,0,480,75", "--zoom", "2", "--out", str(z_hdr)],
                           cwd=ROOT, check=True, stdin=subprocess.DEVNULL, capture_output=True)
        make_sheet(shots[4:] + ([z_hdr] if z_hdr.is_file() else []), out / "menus/logic_detail.png", cols=1)
    write_cover(cover, "menus_logic", ids_for_boxes("keyword", "logic_profile", "logic_topic", "logic_mode", "logic_menu"))


def job_menus_save(iso, out, frames, cover):
    fdir = frames / "menus_save"
    shots = []
    for sc, route in [
        ("menu_save", "260 -|6 circle;120 -"),
        ("title_load", "220 -|6 circle;90 -"),
        ("menu_delete", "220 -"),
    ]:
        def mk_after(rt, tag):
            def fn(run, cur):
                for idx, part in enumerate(rt.split("|")):
                    cur = warp.run_route(run, cur, part)
                    shots.append(Path(run.shot(f"{tag}_{idx}.png")))
            return fn
        warp.run_scene(sc, iso, fdir / sc, after=mk_after(route, sc))
    make_sheet(shots, out / "menus/save_load.png", cols=1)
    write_cover(cover, "menus_save", ids_for_boxes("save", "save_question", "save_stat", "scenario"))


def job_chapter(ch_job, stem, scene_specs, iso, out, frames, cover):
    fdir = frames / ch_job
    full_shots = []
    dlg_shots = []
    seen_labels = set()
    for sc_name, steps in scene_specs:
        def mk_after(sn, n_steps):
            def fn(run, cur):
                p0 = Path(run.shot(f"{sn}_00.png"))
                full_shots.append(p0)
                st, sub, lbl, _, _, _ = warp.read_ctx0(run.ws)
                seen_labels.add(lbl)
                if st in (3, 7, 9):
                    dlg_shots.append(p0)
                for i in range(1, n_steps + 1):
                    cur = warp.run_route(run, cur, "6 circle;75 -")
                    st, sub, lbl, _, _, _ = warp.read_ctx0(run.ws)
                    seen_labels.add(lbl)
                    sp = Path(run.shot(f"{sn}_{i:02d}.png"))
                    if not psp.blank(str(sp)):
                        full_shots.append(sp)
                        if st in (3, 7, 9):
                            dlg_shots.append(sp)
            return fn
        warp.run_scene(sc_name, iso, fdir / sc_name, after=mk_after(sc_name, steps))
    full_u = unique_shots(full_shots)[:6]
    dlg_u = unique_shots(dlg_shots)[:10] or full_u[:6]
    if stem == "ch2_ep1":
        # Explicitly capture the Enryo Inoue moon attribution card (story:04fcb4) at full alpha so EN and JP align
        story, spans = story_entry_spans(iso)
        s_off, e_off = spans["story:04fcb4"]
        raw_card = _trim_fadeout(story[s_off:e_off]).replace(bytes.fromhex("ff0cd8000000000000000000"), b"")
        card = msgview.render_items(iso, fdir / "moon_card", [("04fcb4", raw_card, False)])
        if card:
            full_u = (full_u[:4] + [card[0][1]] + full_u[4:])[:6]
    if stem == "ch7_yuuka" and full_u:
        # Add a 2x zoom crop of the Mount Kohiko bus stop sign so the sign art is crystal clear
        z_bus = fdir / "bus_sign_2x.png"
        subprocess.run([*PY, SHEET, str(full_u[0]), "--crop", "210,15,140,115", "--zoom", "2", "--out", str(z_bus)],
                       cwd=ROOT, check=True, stdin=subprocess.DEVNULL, capture_output=True)
        full_u = full_u[:5] + [z_bus]
    make_sheet(full_u, out / f"story/{stem}.png", cols=1)
    crop = "0,55,480,217" if stem == "ch5_kirisaki" else DLG_CROP
    make_sheet(dlg_u, out / f"story/dlg_{stem}.png", cols=2, crop=crop, zoom=2)
    write_cover(cover, ch_job, ids_for_labels(*seen_labels))


def _trim_fadeout(msg_bytes):
    """Stop a placed message before a fade-to-zero text alpha (00D8 .. 00) after text so msgview captures visible text."""
    for pat in (bytes.fromhex("ff0cd80080808000"), bytes.fromhex("ff0cd80000000000")):
        idx = msg_bytes.rfind(pat)
        # Keep an initial alpha-0 setup at offset < 24; only strip a trailing fade-out after text
        if idx > 24:
            msg_bytes = msg_bytes[:idx]
    return msg_bytes


def job_checks_placed(part, ids_slice, iso, out, frames, cover):
    fdir = frames / f"checks_placed_{part}"
    story, spans = story_entry_spans(iso)
    items = []
    for eid in ids_slice:
        s_off, e_off = spans[eid]
        raw = _trim_fadeout(story[s_off:e_off])
        # Strip long inline [wait:N] (> 30) so placed lines settle quickly while staying visible
        items.append((eid.replace(":", "_"), raw, False))
    shots_pairs = msgview.render_items(iso, fdir, items, verify_distinct=False, all_pages=True)
    make_sheet(unique_shots([sp for _, sp in shots_pairs]), out / f"checks/placed_{part}.png", cols=1)
    write_cover(cover, f"checks_placed_{part}", ids_slice)


def job_checks_logic_prompts(iso, out, frames, cover):
    fdir = frames / "checks_logic_prompts"
    shots = []
    # Warp to each logic prompt label with all_flags=True and raise the question panel so prompt + green answer draw!
    seen_labels = set()
    for tag, lid, eid in LOGIC_PROMPT_SPECS:
        if lid in seen_labels:
            continue
        seen_labels.add(lid)
        def mk_after(t, lbl_id):
            def fn(run, cur):
                panel = warp.BASE + 0xA6340 + 0x9E270
                warp.w32(run.ws, panel + 0x3FC, (-200) & 0xFFFFFFFF)
                # Label 18002 has 3 prompts in a row (00c04c, 00c090, 00c0d0)
                n_shots = 4 if lbl_id == 18002 else 2
                for i in range(n_shots):
                    cur = warp.run_route(run, cur, "160 -" if i == 0 else "6 circle;160 -")
                    warp.w32(run.ws, panel + 0x3FC, (-200) & 0xFFFFFFFF)
                    cur = warp.run_route(run, cur, "20 -")
                    sp = Path(run.shot(f"{t}_{i}.png"))
                    if not psp.blank(str(sp)):
                        shots.append(sp)
            return fn
        warp.run_scene(f"label_{lid}", iso, fdir / tag, nodes=True, after=mk_after(tag, lid))
    make_sheet(unique_shots(shots)[:6], out / "checks/logic_prompts.png", cols=1)
    write_cover(cover, "checks_logic_prompts", [e for _, _, e in LOGIC_PROMPT_SPECS] + ids_for_boxes("logic_prompt", "bracket"))


def job_checks_reg_banner(iso, out, frames, cover):
    fdir = frames / "checks_reg_banner"
    shots = []
    # Label 10111 fires a live registration banner (057b) right near the start!
    def banner_after(run, cur):
        # Advance dialogue a few clicks while shooting frequently to catch the banner sliding in and parked
        for step in range(12):
            cur = warp.run_route(run, cur, "6 circle;25 -")
            sp = Path(run.shot(f"b_{step:02d}.png"))
            if not psp.blank(str(sp)):
                shots.append(sp)
    warp.run_scene("label_10111", iso, fdir / "live", after=banner_after)
    make_sheet(unique_shots(shots)[:5], out / "checks/reg_banner.png", cols=1)
    write_cover(cover, "checks_reg_banner", ids_for_boxes("logic_slot") + ids_for_labels(10111))


def job_checks_scene_art(iso, out, frames, cover):
    fdir = frames / "checks_scene_art"
    shots = []
    # Cold-boot warp to labels showing phase7 textures & major scene art textures
    art_scenes = [
        ("haiku_80001", "label_80001", "6 circle;60 -|6 circle;60 -"),
        ("cards_80011", "label_80011", "6 circle;90 -|6 circle;90 -"),
        ("hosp_40011", "label_40011", "60 -"),
        ("chain_10401", "label_10401", "6 circle;90 -|6 circle;90 -"),
        ("kokkuri_20071", "label_20071", "6 circle;90 -"),
        ("paper_70002", "label_70002", "6 circle;90 -"),
        ("clinic_36621", "label_36621", "6 circle;90 -"),
        ("lamp_60011", "label_60011", "6 circle;90 -"),
        ("book_60043", "label_60043", "6 circle;90 -"),
        ("tokonatsu_8024", "label_8024", "90 -"),
    ]
    for tag, sc, route in art_scenes:
        def mk_after(t, rt):
            def fn(run, cur):
                for idx, part in enumerate(rt.split("|")):
                    cur = warp.run_route(run, cur, part)
                    sp = Path(run.shot(f"{t}_{idx}.png"))
                    if not psp.blank(str(sp)):
                        shots.append(sp)
            return fn
        try:
            warp.run_scene(sc, iso, fdir / tag, after=mk_after(tag, route))
        except Exception as e:
            print(f"scene_art {tag} note: {e}", flush=True)
    u = unique_shots(shots)
    make_sheet(u[:5], out / "checks/scene_art.png", cols=1)
    if len(u) > 5:
        make_sheet(u[5:10], out / "checks/scene_art_2.png", cols=1)
    write_cover(cover, "checks_scene_art", ids_for_labels(80001, 80011, 40011, 10401, 20071, 70002, 36621, 60011, 60043))


def _boot_stress_save(iso, sav_dir, run_dir, shots, tag, *, extra_menus=False):
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    ms = run_dir / "memstick"
    psp.seed_saves(str(ms), str(sav_dir))
    run = warp.start_psp(iso, run_dir, memstick=str(ms), extra=[f"--appendconfig={warp.PLAIN_SAVE_INI}"])
    try:
        cur = warp.boot_to_title(run, has_sysdata=True)
        # Continue -> Load screen (shows player name, chapter title, playtime, read %, DB %)
        if warp.r32(run.ws, warp.TITLE_CUR) == 0:
            cur = warp.run_route(run, cur, "6 right;24 -")
        cur = warp.run_route(run, cur, "6 circle;90 -")
        cur, ok = warp.wait_ram(run, cur, warp.MAIN_MODE, 0xFFFFFFFF, 0x0B, max_frames=240, step=10)
        if not ok:
            raise RuntimeError(f"{tag}: failed to open Load screen")
        cur = warp.run_route(run, cur, "120 -")
        shots.append((f"{tag}_load", Path(run.shot(f"{tag}_00_load.png"))))

        # Load slot 1 into Story Mode (label 10501 -> has "[name:9] [name:8]")
        loaded = False
        for step_i in range(20):
            if warp.r32(run.ws, warp.MAIN_MODE) == 0xC9:
                loaded = True
                break
            btn = "cross" if step_i >= 4 and step_i % 2 == 1 else "circle"
            cur = warp.run_route(run, cur, f"6 {btn};60 -")
        if not loaded:
            raise RuntimeError(f"{tag}: failed to load into Story Mode")
        for _ in range(25):
            st, sub, _, _, _, _ = warp.read_ctx0(run.ws)
            if st in (3, 7, 9) and sub == 1:
                break
            cur = warp.run_route(run, cur, "6 circle;24 -")
        # Inject story:012ebc ("I'm a police officer. My name is [name:9] [name:8].") directly so both names show!
        story, spans = story_entry_spans(iso)
        s_off, e_off = spans["story:012ebc"]
        blob = msgview.CLEAR_PREFIX + story[s_off:e_off] + msgview.WAIT_SUFFIX
        story_ptr = warp.r32(run.ws, warp.STORY_PTR)
        warp.wbytes(run.ws, story_ptr + msgview.SCRATCH_OFF, blob)
        warp.w32(run.ws, warp.CTX0 + 0x0C, msgview.SCRATCH_OFF)
        warp.w32(run.ws, warp.CTX0 + 0x10, 0)
        warp.w8(run.ws, warp.CTX0, 1)
        warp.w8(run.ws, warp.CTX0 + 1, 0)
        # Advance past first pause ("I'm a police officer. [pause]") so "My name is [name:9] [name:8]." draws fully
        cur = warp.run_route(run, cur, "90 -;6 circle;120 -")
        shots.append((f"{tag}_dlg_name", Path(run.shot(f"{tag}_01_dlg_name.png"))))

        # Open Pause Menu -> Name Entry to verify max-length / 1-letter name in Name Entry
        cur = warp.run_route(run, cur, "6 triangle;15 -")
        cur, ok = warp.wait_ram(run, cur, warp.MAIN_MODE, 0xFFFFFFFF, 0x461, max_frames=240, step=10)
        if ok:
            cur, _ = warp.wait_ram(run, cur, warp.MENU_ST, 0xFF, 1, max_frames=180, step=10)
            shots.append((f"{tag}_pause", Path(run.shot(f"{tag}_02_pause.png"))))
            warp.w8(run.ws, warp.GAMESTATE + 0xD15, 5)  # Name Change
            cur += 10
            run.run_to(cur)
            cur = warp.run_route(run, cur, "6 circle;60 -")
            shots.append((f"{tag}_name", Path(run.shot(f"{tag}_03_name.png"))))
            if extra_menus:
                # Cancel name entry -> Database (100% full 200 entries) -> Scenario Select (all 8 + Class S)
                cur = warp.run_route(run, cur, "6 select;45 -")
                cur, ok2 = warp.wait_ram(run, cur, warp.MAIN_MODE, 0xFFFFFFFF, 0x461, max_frames=180, step=10)
                if ok2:
                    warp.w8(run.ws, warp.GAMESTATE + 0xD15, 4)  # Database
                    cur += 10
                    run.run_to(cur)
                    cur = warp.run_route(run, cur, "6 circle;75 -")
                    shots.append((f"{tag}_db", Path(run.shot(f"{tag}_04_db.png"))))
                    cur = warp.run_route(run, cur, "6 cross;45 -")
                    warp.w8(run.ws, warp.GAMESTATE + 0xD15, 7)  # Scenario Select
                    cur += 10
                    run.run_to(cur)
                    cur = warp.run_route(run, cur, "6 circle;30 -;6 left;20 -;6 circle;90 -")
                    shots.append((f"{tag}_select", Path(run.shot(f"{tag}_05_select.png"))))
    finally:
        run.close()


def job_stress(iso, out, frames, cover):
    fdir = frames / "stress"
    base = ROOT / "tests/saves/base"
    if not (base / "ULJS00035HDATA01/DATA.BIN").is_file():
        raise RuntimeError("missing tests/saves/base")
    en = is_english_iso(iso)
    sroot = ROOT / ("work/saves" if en else "work/saves_jp")
    sroot.mkdir(parents=True, exist_ok=True)

    # 1. stress_max: 8-letter WWWWWWWW/WWWWWWWW (or 5 full-width W on JP), 999:59:59, 100% unlocked, label 10501
    max_dir = sroot / "stress_max"
    savemod.main([
        "edit", str(base), str(max_dir),
        "--label", "10501", "--chapter", "4", "--stress", "--unlock-sys", "--rom", str(iso),
        *(["--english"] if en else []),
    ])
    # 2. stress_one: 1-letter A/B, 00:00:01, label 10501
    one_dir = sroot / "stress_one"
    savemod.main([
        "edit", str(base), str(one_dir),
        "--label", "10501", "--chapter", "1",
        "--surname", "A" if en else "あ", "--given", "B" if en else "い",
        "--playtime", "00:00:01", "--unlock-sys", "--rom", str(iso),
        *(["--english"] if en else []),
    ])

    max_shots, one_shots = [], []
    _boot_stress_save(iso, max_dir, fdir / "max", max_shots, "max", extra_menus=True)
    _boot_stress_save(iso, one_dir, fdir / "one", one_shots, "one", extra_menus=False)

    make_sheet([p for _, p in max_shots], out / "stress/max_names.png", cols=1)
    make_sheet([p for _, p in one_shots], out / "stress/one_letter.png", cols=1)

    # Zoomed 2x crops of name, playtime, percentage, and dialogue name-insertion fields
    zdir = fdir / "zoom"
    zdir.mkdir(parents=True, exist_ok=True)
    zoom_tiles = []
    by_tag = dict(max_shots + one_shots)
    crop_specs = [
        ("max_name", "0,0,480,90", "max_name_hdr"),
        ("max_dlg_name", DLG_CROP, "max_dlg_name"),
        ("max_db", "0,195,480,77", "max_db_strip"),
        ("max_select", "0,0,480,90", "max_sel_pct"),
        ("one_name", "0,0,480,90", "one_name_hdr"),
        ("one_dlg_name", DLG_CROP, "one_dlg_name"),
    ]
    for tag, rect, name in crop_specs:
        if tag in by_tag and by_tag[tag].is_file():
            dst = zdir / f"{name}.png"
            subprocess.run([*PY, SHEET, str(by_tag[tag]), "--crop", rect, "--zoom", "2", "--out", str(dst)],
                           cwd=ROOT, check=True, stdin=subprocess.DEVNULL, capture_output=True)
            zoom_tiles.append(dst)
    make_sheet(zoom_tiles, out / "stress/zoom_fields.png", cols=1)
    write_cover(cover, "stress", ids_for_labels(10501))


def job_movies(movie_key, iso, out, frames, cover):
    fdir = frames / f"movies_{movie_key}"
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir(parents=True, exist_ok=True)
    shots = []
    if movie_key == "op01":
        # Cold-boot op01.pmf: answer "start without system data?" -> disclaimer + captions
        run = warp.start_psp(iso, fdir)
        try:
            cur = warp.run_route(run, 0, "300 -;6 left;45 -;6 circle;45 -")
            # Disclaimer is right at boot (~f420..650), then op01 captions across ~150s (let's shoot key moments)
            for delta in (80, 120, 300, 400, 450, 450, 450, 450):
                cur += delta
                run.run_to(cur)
                sp = Path(run.shot(f"op_{cur:05d}.png"))
                if not psp.blank(str(sp)):
                    shots.append(sp)
        finally:
            run.close()
    elif movie_key == "tokuhou":
        def tok_after(run, cur):
            # Bonus submenu: item 0 = Audio Drama, item 1 = Tokuhou trailer (press right, circle)
            cur = warp.run_route(run, cur, "6 right;25 -;6 circle;120 -")
            for k in range(8):
                cur += 320
                run.run_to(cur)
                sp = Path(run.shot(f"tok_{k:02d}.png"))
                if not psp.blank(str(sp)):
                    shots.append(sp)
        warp.run_scene("title_bonus", iso, fdir / "run", unlock=True, after=tok_after)
    elif movie_key in ("ed01", "ed02"):
        def ed_after(run, cur):
            shots.append(Path(run.shot("ed_00.png")))
            for k in range(1, 8):
                cur += 720
                run.run_to(cur)
                sp = Path(run.shot(f"ed_{k:02d}.png"))
                if not psp.blank(str(sp)):
                    shots.append(sp)
        warp.run_scene(f"ending_{movie_key}", iso, fdir / "run", after=ed_after)
    else:
        raise ValueError(movie_key)
    make_sheet(unique_shots(shots)[:8], out / f"movies/{movie_key}_ingame.png", cols=2)


# ---------------- Job registry ----------------

JOBS = {
    "menus_title": job_menus_title,
    "menus_options": job_menus_options,
    "menus_select": job_menus_select,
    "menus_drama": job_menus_drama,
    "menus_pause": job_menus_pause,
    "menus_name": job_menus_name,
    "menus_database": job_menus_database,
    "menus_logic": job_menus_logic,
    "menus_save": job_menus_save,
    "checks_placed_a": lambda iso, out, fr, cv: job_checks_placed("a", PLACED_IDS[:8], iso, out, fr, cv),
    "checks_placed_b": lambda iso, out, fr, cv: job_checks_placed("b", PLACED_IDS[8:15], iso, out, fr, cv),
    "checks_placed_c": lambda iso, out, fr, cv: job_checks_placed("c", PLACED_IDS[15:], iso, out, fr, cv),
    "checks_logic_prompts": job_checks_logic_prompts,
    "checks_reg_banner": job_checks_reg_banner,
    "checks_scene_art": job_checks_scene_art,
    "stress": job_stress,
    "movies_op01": lambda iso, out, fr, cv: job_movies("op01", iso, out, fr, cv),
    "movies_tokuhou": lambda iso, out, fr, cv: job_movies("tokuhou", iso, out, fr, cv),
    "movies_ed01": lambda iso, out, fr, cv: job_movies("ed01", iso, out, fr, cv),
    "movies_ed02": lambda iso, out, fr, cv: job_movies("ed02", iso, out, fr, cv),
}
for _job, _stem, _specs in CHAPTERS:
    JOBS[_job] = lambda iso, out, fr, cv, j=_job, s=_stem, sp=_specs: job_chapter(j, s, sp, iso, out, fr, cv)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", default=str(BUILD))
    ap.add_argument("--out", default=str(ROOT / "work/qa/tour"))
    ap.add_argument("--frames", default=str(ROOT / "work/qa/frames_en"))
    ap.add_argument("--cover", default="")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", help="comma-separated job names")
    ap.add_argument("--one", help="run exactly one job in-process (used by pool workers)")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)

    if a.list:
        print("\n".join(sorted(JOBS)))
        return 0

    iso = Path(a.rom)
    out = Path(a.out)
    frames = Path(a.frames)
    cover = Path(a.cover) if a.cover else None

    if a.one:
        if a.one not in JOBS:
            sys.exit(f"unknown job {a.one!r}")
        t0 = time.time()
        JOBS[a.one](iso, out, frames, cover)
        print(f"OK {a.one} ({time.time() - t0:.1f}s)", flush=True)
        return 0

    names = [x.strip() for x in a.only.split(",") if x.strip()] if a.only else list(JOBS)
    bad = [n for n in names if n not in JOBS]
    if bad:
        sys.exit(f"unknown jobs: {bad}")

    if cover:
        cover.mkdir(parents=True, exist_ok=True)
        strings_src = ROOT / "build/strings.tsv"
        if strings_src.is_file():
            shutil.copy2(strings_src, cover / "strings.tsv")

    logs = frames / "_logs"
    logs.mkdir(parents=True, exist_ok=True)

    def run_one(name):
        cmd = [*PY, str(Path(__file__).resolve()), "--one", name,
               "--rom", str(iso), "--out", str(out), "--frames", str(frames)]
        if cover:
            cmd += ["--cover", str(cover)]
        return pool.run_cmd(cmd, logs / f"{name}.log", timeout=360)

    t0 = time.time()
    res = pool.run_pool(names, run_one, workers=a.jobs, retries=1)
    failed = [n for n, st in res.items() if st != "ok" and st != "skipped"]
    for n in names:
        print(f"  {n:22s} {res[n]}", flush=True)
    print(f"qa_tour done: {len(names) - len(failed)}/{len(names)} ok in {time.time() - t0:.1f}s", flush=True)
    if failed:
        for n in failed:
            log = logs / f"{n}.log"
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-8:] if log.is_file() else []
            print(f"\n--- FAIL {n} ---\n" + "\n".join(tail), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
