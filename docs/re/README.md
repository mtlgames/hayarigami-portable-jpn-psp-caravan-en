# Reverse-engineering notes

One file per subsystem (archives/executable, script/text sources, font/text engine, graphics/video). Every finding is
marked **verified** (with how it was proven) or **guess** (with why).

Addresses are for the dump in `rom.sha1` (`ULJS00035`, version 1.01, SHA-1 pinned in `rom.sha1`). For `BOOT.BIN`
(the decrypted `EBOOT.BIN`), `file offset = vaddr + 0x80` in `PH[0]` (`.init`/`.text`/`.rodata`, `vaddr 0x0..0xa6318`)
and `file offset = 0xa63c0 + (vaddr - 0xa6340)` in `PH[1]` (`.data`, `vaddr 0xa6340..0xae6cc`).

| File | Covers | State |
|---|---|---|
| [archives.md](archives.md) | ISO layout, `EBOOT.BIN`/`BOOT.BIN`, `DATA.DAT`, `start.dat`, `tp*.dat`, `.pak`, Game Sharing PBPs | verified |
| [script.md](script.md) | `STORY.DAT`, `STORY.DID`, `LOGIC.DAT`, `OCCULTFILE.DAT`, `KEYWORD.DAT`, `SELECTER.DAT`, `BOOT.BIN` strings, DS overlap | verified |
| [text-engine.md](text-engine.md) | `FONTA/B/C.{FNT,FTX,FTD}`, `JIS2UCS.BIN`, built-in proportional VWF, menu/dialogue renderers | verified |
| [graphics.md](graphics.md) | `.TX2` format (8bpp CSM1 & 4bpp), full 1,114-texture survey, XMB/savedata PNGs, 4 `.pmf` movies | verified (static sweep; in-game marker check in phase 5) |
| [debug.md](debug.md) | `MainMode` table, `NmsCtl` runtime addresses, cold-boot warps, string viewer, save layout | verified (live in PPSSPPHeadless) |
