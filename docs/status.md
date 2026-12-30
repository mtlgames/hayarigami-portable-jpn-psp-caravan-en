# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 3. Identity build, not started. Phase 2 (debug tool) passed 2026-12-30. No build yet.
- **Done:**
  - Phase 0: repo wired (hooks, `tools/check.py`, `tools/smoke.py`), dump pinned in `rom.sha1`, PPSSPP v2.0.2 and xdelta3 in `tools/`, headless fork qa-4 boots to title menu (`tools/smoke.py rom`).
  - Phase 1: full reverse engineering recorded in `docs/re/` (`archives.md`, `script.md`, `text-engine.md`, `graphics.md`).
  - Phase 2: debug tool complete and verified (`python -X utf8 tools/debug/verify.py` exited 0; runtime map in `docs/re/debug.md`):
    - `tools/debug/warp.py` + `tools/debug/scenes.tsv`: 44 cold-boot scenes (all Title submenus, PSP-exclusive Audio Drama, all 9 scenarios + mid-chapter logic diagrams + endings, every in-game pause menu & submenu incl. opened Database entry, populated Logic Board, Name Change, Shortcut menu, and both `.pmf` credits movies `ending_ed01` / `ending_ed02`), plus dynamic `label_<N>` warp to any of the 1,009 `STORY.DAT` labels.
    - `tools/debug/save.py` + `tools/debug/save_layout.md` + `tools/debug/ppsspp_plain_save.ini` + game-written base fixture `tests/saves/base/` (`ULJS00035HDATA00` `0xA80` B + `ULJS00035HDATA01` `0x2806C` B). Two edited save cases (`test_ep2`, `test_stress`) cold-boot through Continue -> Load and match RAM.
    - `tools/debug/msgview.py`: renders any `STORY.DAT` `0003` message (`label:idx`, `msg:idx`, `0xHEX`) or synthetic ASCII/Shift-JIS string (`--text`) in the game's own dialogue engine, writes `textcover.log`, builds contact sheets, and passes `--verify-distinct`.
    - `tests/test_debug.py` added to `tools/check.py` (all tests green).
- **Next:** Phase 3 — build the identity build (`tools/build.py`): call `tools/check_rom.py` first, unpack & repack `start.dat`, `DATA.DAT`, `tp*.dat`, `EBOOT.BIN` (`pyeboot.decrypt`/`sign`), and the ISO via `iso9660.patch`, proving a byte-identical rebuild (`--identity`) as a test and booting it with `tools/smoke.py`.
- **Open bugs:** none.
- **Not checked:** keyboard input in the PPSSPP GUI window (`tools/ppsspp/`, unattended run); `emu.py --selfcheck` fails by design on this game (see `AGENTS.md`).
- **Waiting on the user:** nothing.
