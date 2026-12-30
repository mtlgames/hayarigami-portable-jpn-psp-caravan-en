# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 2. Debug tool, not started. Phase 1 (research and recon) passed 2026-12-30. No build yet.
- **Done:**
  - Phase 0: repo wired (hooks, `tools/check.py`, `tools/smoke.py`), dump pinned in `rom.sha1`, PPSSPP v2.0.2 and xdelta3 in `tools/`, headless fork qa-4 boots to title menu (`tools/smoke.py rom`).
  - Phase 1: full reverse engineering recorded in `docs/re/` (`archives.md`, `script.md`, `text-engine.md`, `graphics.md`):
    - `BOOT.BIN == pyeboot.decrypt(EBOOT.BIN)` (884,840 B), `pyeboot.sign` roundtrips byte-exact (885,184 B).
    - `DATA.DAT` (502 entries) is **live** (`vaddr 0x5c38`/`0x5ce0`): supplies file sizes to `malloc`/`read`; must be updated whenever any listed file (`start.dat`, `tp*.dat`, `.tx2`) resizes.
    - `start.dat` (34 uncompressed entries) holds all scripts (`STORY.DAT` 1,009 labels / 14,228 messages, `STORY.DID`), `LOGIC.DAT` (671), `OCCULTFILE.DAT` (400), `KEYWORD.DAT` (227), `SELECTER.DAT` (9), all 3 fonts (`FONTA` 24×24, `FONTB` 16×16, `FONTC` 10×10 + `JIS2UCS.BIN`), and 19 UI `.TX2` textures.
    - `FONTA`/`FONTB` already include all 95 halfwidth ASCII glyphs (`0x20..0x7E`) and per-glyph proportional bearings (`.FTD`), used natively by the dialogue engine (`0x14878..0x1491c`, 680-char buffer); menu `draw_str`/`str_width` (`0x4180`/`0x4bb8`) currently step 2 bytes/char and need a 1-byte ASCII hook in Phase 5.
    - `BOOT.BIN` holds ~135 referenced Shift-JIS UI/system strings (incl. 6 PSP-only Audio Drama intros, Memory Stick Duo™, Game Sharing) + a 10-entry fixed menu table (`0xa8348`, 24-byte stride) + name-entry keyboard (`0xa84e0..0xab400`).
    - Measured overlap with `../hayarigami-ds-toshi-densetsu-kaii-jiken-en` v1.1: `KEYWORD` 100%, `SELECTER` 100%, `LOGIC` 99.9%, `OCCULTFILE` 93.5%, `STORY` 86.8% raw (mostly line-break/punctuation diffs).
    - Graphics survey complete across all 1,114 unique `.TX2` textures (8bpp CSM1 + 14 4bpp `u8=0x10` with 32-px row stride), 5 embedded savedata PNGs in `BOOT.BIN`, XMB PNGs, `gim0001.pak`, and all 4 `.pmf` movies (`op01.pmf` holds the boot fiction disclaimer; `hyarigami_ed01/02.pmf` hold scrolling Japanese credits).
- **Next:** Phase 2 — build the debug tool (scene warp to any `STORY.DAT` label/chapter/ending/logic board/menu/audio drama/movie, save editor, and string viewer) and pass `scene_states.py regen tools/debug/scenes.tsv ...`.
  - Check `../genso-suikoden-tsumugareshi-hyakunen-no-toki-en/docs/re/debug.md` for PSP debug-tool patterns (PPSSPP has no Lua; use CWCheat/debugger or a debug-patched ISO/EBOOT).
- **Open bugs:** none.
- **Not checked:** keyboard input in the PPSSPP GUI window (`tools/ppsspp/`, unattended run); `emu.py --selfcheck` fails by design on this game (see `AGENTS.md`).
- **Waiting on the user:** nothing.
