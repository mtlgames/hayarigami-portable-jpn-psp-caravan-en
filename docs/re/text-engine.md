# Font format and text engine

All font assets live uncompressed inside `USRDIR/start.dat` (`FONTA`, `FONTB`, `FONTC`, `JIS2UCS.BIN`), loaded by
`BOOT.BIN` at `vaddr 0x7e68..0x7f28` (`jal 0x87dc` -> `jal 0x49a0`). Everything below is **verified** by binary parsing,
rendering glyphs to PNG, and disassembling `BOOT.BIN`.

## Font files (`start.dat`)

| Font | Cell | Glyphs | `.FNT` entries | `.FTX` size | `.FTD` size | Use |
|---|---|---|---|---|---|---|
| `FONTA` | 24×24, 4bpp | 3,603 | 11,049 | 1,038,704 B | 7,216 B | Main dialogue (scaled in-game) |
| `FONTB` | 16×16, 4bpp | 3,468 | 11,049 | 444,944 B | 6,944 B | Menus, prompts, logic, database |
| `FONTC` | 10×10, 4bpp | 166 | 566 | 9,344 B | 336 B | Ruby (kana only) |
| `JIS2UCS.BIN` | — | — | 65,536 × `u16` | 131,072 B | — | ASCII/JIS -> UCS-2 table (`vaddr 0x39208`, likely OSK/savedata) |

### Binary formats (**verified** pixel-exact on all 3 fonts)

- **`.FTX` (glyph atlas):**
  - 16-byte header: `u32 glyph_w`, `u32 glyph_h`, `u8 log2_tex_w`, `u8 log2_tex_h`, `u8[6] flags` (`00 01 01 00 04 00`).
  - `0x010..0x410` (1,024 B): 256-entry RGBA palette (only entries `0..15` used for 4bpp anti-aliased glyphs).
  - `0x410..EOF`: `glyph_count` sequential linear 4bpp bitmaps (low nibble = even pixel, high nibble = odd pixel),
    `glyph_w * glyph_h / 2` bytes each (`FONTA`: 288 B, `FONTB`: 128 B, `FONTC`: 50 B, padded to 16 at EOF).
- **`.FNT` (character-code -> glyph-ID table):**
  - `u16 count`, followed by `count` `u16` glyph IDs (`0xFFFF` = missing).
  - Exact lookup formula (**verified** at `vaddr 0x4530`, file `0x45b0`):
    - Given `u16 ch` (`lo = ch & 0xFF`, `hi = ch >> 8`):
    - If `0x20 <= lo <= 0x7E` (ASCII): `idx = lo - 0x20` (`0..94`).
    - Else (2-byte Shift-JIS): `row = (lo - 0x81)` if `0x81 <= lo <= 0x9F` else `(lo + 0x3F) & 0xFF`;
      `idx = row * 192 + ((hi - 0x40) & 0xFF) + 0x5F`.
    - Missing glyphs fall back to Shift-JIS `0x819C` (`0x9C81`).
  - **All 95 halfwidth ASCII characters (`0x20..0x7E`) already have glyphs in both `FONTA` and `FONTB`!**
- **`.FTD` (per-glyph proportional metrics):**
  - `u16 glyph_count`, followed by `glyph_count` pairs of **signed bytes** `(i8 left_trim, i8 right_trim)` at offset
    `2 + gid * 2` (**verified** at `vaddr 0x43c0` / `0x4478`, file `0x4440` / `0x44f8`).
  - Effective unscaled advance = `cell_w - left_trim - right_trim` (e.g. `FONTA`: `'I'` = `24 - 9 - 9 = 6 px`,
    `'A'` = `24 - 3 - 3 = 18 px`, `'W'` = `24 - 0 - 0 = 24 px`; `FONTB`: `'I'` = `16 - 1 - 12 = 3 px`,
    `'i'` = `16 - 1 - 11 = 4 px`, `'A'` = `16 - 0 - 2 = 14 px`).

### Special glyphs (**verified** by rendering `FONTA`/`FONTB`)

- `㊤` (`87 85`), `㊥` (`87 86`), `㊦` (`87 87`): left/mid/right horizontal bar segments forming a continuous em-dash
  `───` in both `FONTA` and `FONTB`.
- `㈱` (`87 8A`): `(株)` in `FONTA`, **`™`** in `FONTB` (used in `メモリースティック㌻デュオ㈱`).
- `㌻` (`87 6E`): missing in `FONTA`, placeholder in `FONTB`; hardcoded as a special narrow-space character alongside
  `0x20` and `0x8140` in `char_w` / `left_trim` / `right_trim` (`0x431c`, `0x43c0`, `0x4478`).

## Rendering paths (`BOOT.BIN`)

All text goes through the font manager at `vaddr 0x3ab4..0x4f80` and its wrapper layer `0x8b00..0x91f0`:

- **Width / trim queries (scaled by `% / 100` via magic `0x51eb851f`):**
  - `0x431c` (`char_w`), `0x43c0` (`left_trim`), `0x4478` (`right_trim`), `0x4530` (`sjis2gid`).
  - Wrapped by `0x8d7c` (`char_w`), `0x8dc4` (`char_h`), `0x8e28` (`left_trim`), `0x8e70` (`right_trim`).
- **Dialogue engine (`vaddr 0x14500..0x149a0`, verified):**
  - **Already has full proportional VWF!** Each typed character is stored as a 10-byte record in the page buffer at
    `$s0 = 0x83a88` (capacity `0x1a90 / 10 = 680` glyphs per page, vs DS's 220).
  - At `0x14878..0x1491c`: `x -= left_trim(ch)`, stores `rec.x`, `x += char_w(ch) - right_trim(ch)`, stores `rec.y`.
  - Uses `FONTA` (font 0) for main text and `FONTC` (font 2) for ruby.
- **Menu / UI string renderer (`draw_str` `vaddr 0x4180`, `str_width` `vaddr 0x4bb8`, `queue_str` `vaddr 0x4a44`, verified):**
  - `queue_str` copies up to **64 bytes** (`slti $v0, $t4, 0x40` at file `0x4c04`) into a 0x58-byte slot (max 300 queued
    strings per frame, `0x12c`).
  - **IMPORTANT for Phase 5:** both `draw_str` (`lhu` + `sll $s4, 1`) and `str_width` (`lbu` + `lbu 1($v1)` + `addiu $s4, 2`)
    **always advance 2 bytes per character**, even when `lo < 0x80`! (They also check `lo == 0x3E` `>` as a 2-byte pixel-skip
    control code, e.g. `>\n高速スキップ`.)
  - Therefore, to render compact 1-byte ASCII English cleanly across menus, prompts, logic diagrams, and the database,
    Phase 5 should patch `draw_str` and `str_width` (and verify the dialogue reader's 1-byte vs 2-byte step + `queue_str`'s
    64-byte cap) so bytes `< 0x80` advance by 1 byte (`ch = byte`) while bytes `>= 0x80` advance by 2 bytes, and optionally
    tune `FONTA`/`FONTB` ASCII glyph bitmaps and `.FTD` bearings for crisp English typography.
