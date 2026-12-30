# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 1. Research and recon, not started. Phase 0 (setup) passed 2026-12-30. No build yet.
- **Done:** repo wired (hooks, `tools/check.py`, `tools/smoke.py`), dump pinned in `rom.sha1`, PPSSPP v2.0.2 and xdelta3 in
  `tools/`, headless fork qa-4 boots the game to the title menu and takes input (`tools/smoke.py rom`).
- **Next:** phase 1. Leads seen so far, none of them checked further:
  - `../hayarigami-ds-toshi-densetsu-kaii-jiken-en` (released v1.1: 18,133 strings, 437 pictures, `script/*.tsv`,
    `glossary.md`, `docs/style-reference.md`, `docs/synopsis.md`) looks like the same game on DS. Measure how many of this
    game's strings match its Japanese before planning phase 6.
  - `../genso-suikoden-tsumugareshi-hyakunen-no-toki-en` is a PSP repo further along, a model for the build and tools.
  - The disc (unpacked in `work/iso/`) has a plain `SYSDIR/BOOT.BIN` beside `EBOOT.BIN`, 451 `.tx2` textures, 52 `.dat`,
    `USRDIR/DATA.DAT`, 3 `.pak`, 4 `.pmf` movies.
  - The boot log (`ppsspp.log`) prints the name of each file the game loads.
  - Japanese seen on screen that is probably graphics or video: the title menu items, the fiction disclaimer, and captions
    inside the opening movie.
- **Open bugs:** none.
- **Not checked:** keyboard input in the PPSSPP window (`tools/ppsspp/`, default settings), because the run is unattended.
  Input through `emu.py` is proven. The skill's `emu.py --selfcheck` fails on this game (see AGENTS.md, Rulings).
- **Waiting on the user:** nothing.
