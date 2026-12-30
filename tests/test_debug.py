"""Unit tests for Phase 2 debug tools: save editor, scene list, and string viewer indexing."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))
sys.path.append(str(ROOT / "tools/debug"))

import msgview  # noqa: E402
import save as savemod  # noqa: E402
import warp as warpmod  # noqa: E402


def test_scenes_tsv_valid():
    rows = warpmod.read_scenes(ROOT / "tools/debug/scenes.tsv")
    names = [r[0] for r in rows]
    assert len(names) >= 35
    assert len(names) == len(set(names)), "duplicate scene names in scenes.tsv"
    for must in ("title", "title_select", "title_drama", "op_1", "ep0_10001", "ep1_20001",
                 "ep2_30001", "ep3_40001", "kirisaki_50001", "hitomi_60001", "yuka_70001",
                 "ranko_80001", "menu_main", "menu_db", "menu_db_entry", "menu_name",
                 "menu_logic", "ending_ed01", "ending_ed02"):
        assert must in names, f"missing required scene {must}"
    # Dynamic arbitrary label resolution works too
    assert warpmod.resolve_scene("label_10001") == {"kind": "story", "label": 10001}


def test_base_save_fixture_and_edit():
    base = ROOT / "tests/saves/base"
    sys_bin = base / "ULJS00035HDATA00/DATA.BIN"
    play_bin = base / "ULJS00035HDATA01/DATA.BIN"
    assert sys_bin.is_file(), "missing base system save"
    assert play_bin.is_file(), "missing base play save"

    sys_raw = sys_bin.read_bytes()
    play_raw = play_bin.read_bytes()
    assert len(sys_raw) == savemod.SYS_SIZE
    assert len(play_raw) == savemod.PLAY_SIZE

    sys_edited = savemod.edit_sys_data(sys_raw, unlock=True)
    assert len(sys_edited) == savemod.SYS_SIZE
    sinfo = savemod.inspect_sys(sys_edited)
    assert sinfo["read_pct"] == 100 and sinfo["db_pct"] == 100 and sinfo["max_chapter"] == 9
    assert sinfo["flags2000_set"] == 0x80 * 8

    lmap = {10001: 0x6EA0, 30001: 0xE6748, 20001: 0x4F9A4}
    play_edited = savemod.edit_play_data(
        play_raw, label=30001, surname="田中", given="太郎", playtime="12:34:56",
        all_flags=True, labels_map=lmap,
    )
    assert len(play_edited) == savemod.PLAY_SIZE
    pinfo = savemod.inspect_play(play_edited)
    assert pinfo["label_id"] == 30001
    assert pinfo["label_off"] == 0xE6748
    assert pinfo["pc"] == 0
    assert pinfo["ctx0_state"] == 1
    assert pinfo["chapter"] == 3
    assert pinfo["surname"] == "田中"
    assert pinfo["given"] == "太郎"
    assert pinfo["playtime"] == "12:34:56"

    stress_edited = savemod.edit_play_data(play_raw, label=20001, stress=True, labels_map=lmap)
    stinfo = savemod.inspect_play(stress_edited)
    assert stinfo["chapter"] == 2
    assert stinfo["playtime"] == "999:59:59"
    assert stinfo["surname"] == "ＷＷＷＷＷ"

    with pytest.raises(ValueError):
        savemod.edit_play_data(b"short", labels_map=lmap)
    with pytest.raises(ValueError):
        savemod.edit_play_data(play_raw, label=999999, labels_map=lmap)


def test_msgview_story_index():
    start_dat = ROOT / "work/iso/PSP_GAME/USRDIR/start.dat"
    if not start_dat.is_file():
        pytest.skip("unpacked work/iso not present")
    story = msgview.load_story_bytes(start_dat)
    by_label, by_offset, all_msgs = msgview.index_story_messages(story)
    assert len(all_msgs) == 14228
    assert 10001 in by_label and 20001 in by_label and 30102 in by_label
    items = msgview.parse_specs(["10001:0-1", "msg:0", f"0x{by_label[10001][0][2]:x}"], ["Hello\nWorld"], story)
    assert len(items) == 5
    assert items[-1][0] == "text_00"
    assert items[-1][1].startswith(msgview.SYNTH_MSG_HDR)
