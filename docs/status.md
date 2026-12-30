# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 5. Engine spike and marker build, not started. Phase 4 passed 2026-12-30. The current build is still Japanese.
- **Done:**
  - Phase 0: repo wired (hooks, `tools/check.py`, `tools/smoke.py`), dump pinned in `rom.sha1`, PPSSPP v2.0.2 and xdelta3 in `tools/`, headless fork qa-4 boots to title menu (`tools/smoke.py rom`).
  - Phase 1: full reverse engineering recorded in `docs/re/` (`archives.md`, `script.md`, `text-engine.md`, `graphics.md`).
  - Phase 2: debug tool complete and verified (`python -X utf8 tools/debug/verify.py` exited 0; runtime map in `docs/re/debug.md`):
    - `tools/debug/warp.py` + `tools/debug/scenes.tsv`: 44 cold-boot scenes (all Title submenus, PSP-exclusive Audio Drama, all 9 scenarios + mid-chapter logic diagrams + endings, every in-game pause menu & submenu incl. opened Database entry, populated Logic Board, Name Change, Shortcut menu, and both `.pmf` credits movies `ending_ed01` / `ending_ed02`), plus dynamic `label_<N>` warp to any of the 1,009 `STORY.DAT` labels.
    - `tools/debug/save.py` + `tools/debug/save_layout.md` + `tools/debug/ppsspp_plain_save.ini` + game-written base fixture `tests/saves/base/` (`ULJS00035HDATA00` `0xA80` B + `ULJS00035HDATA01` `0x2806C` B). Two edited save cases (`test_ep2`, `test_stress`) cold-boot through Continue -> Load and match RAM.
    - `tools/debug/msgview.py`: renders any `STORY.DAT` `0003` message (`label:idx`, `msg:idx`, `0xHEX`) or synthetic ASCII/Shift-JIS string (`--text`) in the game's own dialogue engine, writes `textcover.log`, builds contact sheets, and passes `--verify-distinct`.
    - `tests/test_debug.py` added to `tools/check.py` (all tests green).
  - Phase 3: `python -X utf8 tools/build.py --identity` exited 0. The ISO matches all 429,522,944 bytes of the pinned dump (SHA-1 `160ae0366ad8acecc43bef1b31a4366db9148554`). The build works directly from `rom/`, independent of `work/iso/`. All 12 tests passed, including a fresh rebuild in a temporary directory.
    - `tools/archives.py` rebuilds `start.dat`, all 49 `tp*.dat` packs and the live `DATA.DAT` allocation table. Preserve duplicate IDs and nonzero padding (see `docs/re/archives.md`). The vendored `tools/iso9660.py` writes all 534 files. Identity mode retains the original signed EBOOT verbatim. It does not exercise signing a changed executable.
    - `python -X utf8 tools/smoke.py` exited 0 after retrying PPSSPP startup. The built ISO cold-booted to the title menu and responded to Right (first-item glow 13.5% to 0.0%, proof in `work/qa/smoke/`).
  - Phase 4: `python -X utf8 tests/test_extract.py` exited 0 (7 tests). All 19 tests passed via `python -X utf8 tools/check.py`, including the identity rebuild. The tracked `script/*.json` files roundtrip against seven original files read directly from the pinned ISO. 16,102 rows include 15,910 translation candidates and 192 data rows. See `docs/re/script.md` for the schema, range checks and exclusions. `tools/extract.py --out work/fresh-script` dumps to a new directory without overwriting edits.
    - Newly identified text includes 14 logic prompts outside regular messages, five earlier shortcuts, UTF-8 savedata strings and the XMB title. Preserve nested `[slot:offset]` commands, the extra word after `0391`, shortcut pixel skips, and post-NUL topic bytes. No English text inserted yet.
- **Next:** Phase 5 — read the marker and PSP notes. Test the existing proportional font and two-byte menu stepping (`docs/re/text-engine.md`), implement relocation and an ID marker build, verify text vs data in game and measure every box with proof shots for `boxes.py`. Include the logic prompts, name entry, PSP save UI and Audio Drama. Original-layout replay does not test relocation or rendering.
- **Open bugs:** none.
- **Not checked:** keyboard input in the PPSSPP GUI window (`tools/ppsspp/`, unattended run); `emu.py --selfcheck` fails by design on this game (see `AGENTS.md`).
- **Waiting on the user:** nothing.
