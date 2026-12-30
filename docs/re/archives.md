# ISO layout, executable, and archives

## Disc image (`ULJS-00035`, v1.01)

- **Verified:** `rom/Hayarigami_Portable_JPN_PSP-Caravan.iso` is 429,522,944 bytes (209,728 sectors, 409.62 MiB).
- **Verified:** `PSP_GAME/PARAM.SFO` holds `DISC_ID = ULJS00035`, `DISC_VERSION = 1.01`, `PSP_SYSTEM_VER = 2.00`,
  `TITLE = '流行り神ＰＯＲＴＡＢＬＥ'` (37/128 bytes UTF-8).
- **Verified:** Unpacked tree (`work/iso/`, 534 files): 451 `.tx2` (38.56 MiB), 53 `.dat` (68.23 MiB), 7 `.ogm` (3D particle
  models), 6 `.prx` (Sony media modules), 5 `.bin` (`BOOT.BIN`, `EBOOT.BIN`, `UMD_DATA.BIN`, `UPDATE/*`), 4 `.pmf` movies
  (107.30 MiB), 3 `.pak` (139.65 MiB), 2 `.png` (`ICON0.PNG`, `PIC1.PNG`), 2 `.sfo`, 1 `.at3` (`SND0.AT3`).
- **Free space on disc:** ISO9660 images can grow past the original end when `iso9660.patch` relocates resized files
  (keep unchanged files at their original sectors so `xdelta3 -B` patches stay small and pass `patchaudit.py`).
- **Verified:** `python -X utf8 tools/build.py --identity` reads the pinned ISO directly, rebuilds the 51 archives
  and tables below, and writes all 534 files back through the vendored skill module `tools/iso9660.py`. It preserves
  the signed executable and all other untouched assets verbatim. Every byte matches, including sector padding.

## Executable (`SYSDIR/EBOOT.BIN` & `SYSDIR/BOOT.BIN`)

- **Verified:** `pyeboot.decrypt(EBOOT.BIN)` is byte-identical to the plain ELF `SYSDIR/BOOT.BIN` (884,840 bytes).
- **Verified:** `pyeboot.sign(BOOT.BIN, out, "1")` produces an 885,184-byte `~PSP` file (exact same size as original
  `EBOOT.BIN`) that decrypts back byte-identical to `BOOT.BIN`. Never ship a decrypted `EBOOT.BIN`; leave `BOOT.BIN`
  untouched on disc (real hardware boots `EBOOT.BIN` only).
- **Verified (ELF header):** relocatable PSP PRX/ELF (`e_type = 0xFFA0`, `e_entry = 0x128`), 2 `PT_LOAD` segments and
  relocation sections (`SHT_PRXRELOC = 0x700000A0`):
  - `PH[0]`: `off=0x80`, `vaddr=0x0`, `filesz=memsz=0xa6318` (`.init`, `.text` `0x40..0x5fd74`, `.sceStub.text`,
    `.rodata` `0x681a0..0xa6318`).
  - `PH[1]`: `off=0xa63c0`, `vaddr=0xa6340`, `filesz=0x838c`, `memsz=0xf4cfc` (`.data` `0xa6340..0xae6cc`, `.bss`
    `0xae700..0x19b03c`).
  - Relocations: `.rel.init` (`0xaeeb8`), `.rel.text` (`0xaeec8`, 17,184 entries), `.rel.rodata` (`0xd27e0`), `.rel.data`
    (`0xd46f8`).
- **Free space in executable:**
  - `.rodata` (`0x6ba40..0xa352f`, 228 KiB) holds 5 embedded savedata PNGs (see `graphics.md`), not free space.
  - To add new MIPS code or relocated English strings in Phase 5, extend `PH[1]` (give `.bss` tail file bytes + new
    code/string blob, shift relocation sections back, and extend `.rel.*` / `PT_PRXRELOC`), as in `platform-psp.md`.

## `USRDIR/DATA.DAT` (LIVE file-size table!)

- **Verified (disassembly `vaddr 0x5c38..0x5ce0` & size cross-check):**
  - Header: `u32 count` (`502`), followed by `502` 24-byte records `(char name[16], u32 offset, u32 size)`, padded with 12
    zero bytes to 16-byte alignment (`12,064` bytes total).
  - Lists 500 standalone files in `USRDIR/` plus `SNDPAK.PAK` (`sound/SndPak.pak`) and `SYS1.TX2` (`SYSTEM/sys1.tx2`),
    all with **0 size mismatches**. (Excludes `DATA.DAT`, the 4 `.pmf` movies, and `upload00/01.dat`.)
  - Offsets are cumulative sizes, starting at zero, in directory order. Recalculating them from the final ISO file
    lengths reproduces the original table exactly. They are independent of ISO sector placement.
  - **CRITICAL:** `vaddr 0x5c38` loads the entire `DATA.DAT` into RAM at boot. Before loading `start.dat` (e.g.
    `vaddr 0x85ac` calling `0x5ce0`), `vaddr 0x5ce0` looks up the basename in `DATA.DAT` and returns its `size` field,
    which the caller passes directly to `malloc` (`jal 0xd20`) and `read` (`jal 0x5dcc`). **Whenever any file listed in
    `DATA.DAT` changes size (including `start.dat` or `tp*.dat`), its `size` entry in `DATA.DAT` MUST be updated.**

## `USRDIR/start.dat` (core archive, 5,396,544 bytes)

- **Verified (unpacked all 34 entries cleanly to EOF, no compression):**
  - Same 24-byte directory format as `DATA.DAT`: `u32 count` (`34`), `34 * (char name[16], u32 offset, u32 size)`,
    12-byte zero pad to `0x340`, then all 34 files concatenated back-to-back on 16-byte boundaries (`last_end == file_len`).
  - Contents:
    - Scripts & data: `STORY.DAT` (2,649,504 B), `STORY.DID` (113,840 B), `SELECTER.DAT` (720 B), `LOGIC.DAT` (77,328 B),
      `KEYWORD.DAT` (10,080 B), `OCCULTFILE.DAT` (245,632 B).
    - Fonts: `FONTA.{FNT,FTX,FTD}`, `FONTB.{FNT,FTX,FTD}`, `FONTC.{FNT,FTX,FTD}`, `JIS2UCS.BIN` (131,072 B).
    - UI textures (19 `.TX2`): `SYS2.TX2`, `SELECTER0..7.TX2`, `SELECTERC.TX2`, `WFM0..2.TX2`, `WBG0..2.TX2`,
      `OFBG0.TX2`, `EMBEDBG.TX2`.

## `USRDIR/tp*.dat` (49 texture packs)

- **Verified (all 49 files rebuilt, 1,007 total entries, 630 unique IDs, no compression):**
  - Header: `u32 header_size` (`8 + count * 8`, padded to 16), `u32 count`, then `count` pairs `(u32 tex_id, u32 offset)`.
  - All 18 packs with even counts contain eight nonzero or partially nonzero padding bytes after the index. Keep
    these bytes from the source pack. `tp0699.dat` has two identical copies of ID 6606 at offsets 853040 and 881728.
    Preserve directory order and update both copies when redrawing the image.
  - Each slice `[offset : next_offset]` is a complete `.TX2` image (`texXXXX`, IDs `1..6830`).
  - **15 texture IDs have 2 distinct versions** across different `tp*.dat` packs (e.g. `tex3100..3110` at 480×272 vs
    352×200, `tex3112`, `tex5100`, `tex5101`, `tex2409`, `tex2500..2502`). Patchers must match by `(pack, id)` or content
    hash, not only by `tex_id`.

## Other archives and containers

- **`USRDIR/logic_dispos/logic_dispos.pak`** (4,144 B): **verified** — `u32 count` (`7`), `7` pairs `(u32 offset, u32 size)`
  padded to `0x40`, containing 7 `POST` layout tables for the logic diagrams (166 `POST` records, no Japanese text).
- **`USRDIR/3D_Data/gim0001.pak`** (90,284 B): **verified** — `u32 hdr_sz` (`0x38`), 7 pairs `(u32 id, u32 size)`, followed
  by 7 raw 32×32 / 64×64 RGBA32 particle textures (`16`-byte header + `w*h*4` pixels) used by `3D_Data/*.ogm`. No text.
- **`USRDIR/sound/SndPak.pak`** (146,340,352 B): audio pack (`u32 count = 449`, `(u32 offset, u32 size)` table).
- **`USRDIR/upload00.dat`** (8,075,616 B) & **`USRDIR/upload01.dat`** (7,865,760 B): **verified** — signed PSP Game
  Sharing `.PBP` executables (`流行り神ＰＯＲＴＡＢＬＥ　体験版` playable demo and `流行り神ＰＯＲＴＡＢＬＥ　特報` special
  preview), launched via `vaddr 0x2379c` for ad-hoc Game Sharing to another PSP.
- **Compression:** **none** in scripts, data tables, fonts, or `.TX2` textures. All assets in `start.dat`, `tp*.dat`, and
  `USRDIR/` are stored uncompressed.
