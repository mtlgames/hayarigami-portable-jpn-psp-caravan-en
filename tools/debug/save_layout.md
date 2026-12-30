# ULJS00035 Save Data Layout (`EncryptSave = False`)

Verified against game-written plain saves (`tools/debug/ppsspp_plain_save.ini`) and `BOOT.BIN`
`McCtrl.cpp` (`0x1a1ac..0x1a7f0`) and `commondata.cpp` (`0x157e0..0x16180`).
PSP `sceUtilitySavedata` handles save integrity on hardware; neither `DATA.BIN` carries an inner CRC.

## System Data (`ULJS00035HDATA00/DATA.BIN`, `0x0A80` = 2,688 bytes)

| Offset | Size | Live RAM (`BASE + vaddr`) | Holds |
|---|---|---|---|
| `0x0000` | `0x0140` | `0x089314C0` (`0x12D4C0`) | Settings (`+0x105` read %, `+0x106` DB %, `+0x108..0x10F` shortcuts, `+0x110` BGM vol, `+0x111` SE vol) |
| `0x0140` | `0x0800` | `0x08930B44` (`0x12CB44`) | Read-message bitset (`STORY.DID`) |
| `0x0940` | `0x0080` | `0x08931344` (`+0x800`) | System unlock flags `2000..2999` (database, scenario unlocks) |
| `0x09C0` | `0x0010` | `0x089313C4` (`+0x880`) | 16 signed byte counters (clear ranks) |
| `0x09D0` | `0x0080` | `0x089313D4` (`+0x890`) | System unlock flags `4300+` |
| `0x0A50` | `0x0004` | `0x08931454` (`+0x910`) | `u32` highest unlocked chapter (`9` = all) |

## Play Data (`ULJS00035HDATA01..15/DATA.BIN`, `0x2806C` = 163,948 bytes)

| Offset | Size | Live RAM (`BASE + vaddr`) | Holds |
|---|---|---|---|
| `0x0000` | `0x0D40` | `0x08931600` (`0x12D600`) | `GameState` struct: |
| `0x000C` | `0x0005` | `+0x00C` | Save-slot header playtime (`u16` hours, `u8` min, `u8` sec, `u8` frame) |
| `0x0012` | `0x002C` | `+0x012` | Save-slot header Shift-JIS player name (`surname　given`) |
| `0x003E` | `0x0042` | `+0x03E` | Save-slot header Shift-JIS chapter title |
| `0x0082` | `0x0800` | `+0x082` | Story flags bitset (`0..1999`, `3000..4299`) |
| `0x0982` | `0x0020` | `+0x982` (`+0x882 + 8*0x20`) | Player surname (Shift-JIS, NUL-terminated) |
| `0x09A2` | `0x0020` | `+0x9A2` (`+0x882 + 9*0x20`) | Player given name (Shift-JIS, NUL-terminated) |
| `0x0D0C` | `0x0004` | `+0xD0C` | Feature bitmask (bit 0 = Logic Board, bit 2 = input, bit 3 = pause menu) |
| `0x0D12` | `0x0001` | `+0xD12` | Current chapter index (`0..8`) |
| `0x0D16` | `0x0005` | `+0xD16` | Live playtime (`u16` hours, `u8` min, `u8` sec, `u8` frame) |
| `0x0D40` | `0xD398` | subsystems | Saved BG (`0x16c90`), sprites (`0x185f8`), sound (`0x1b194`), fade (`0x1908c`), screen (`0x19e0c`) |
| `0xE0D8` | `0x28C8` | `0x0892B4F8` (`0x1274F8`) | `NmsCtl` 10 script contexts (`0x414` B each): `ctx0+0x00` state, `+0x08` label_id, `+0x0C` label_off, `+0x10` pc, `+0x14` flags |
| `0x109A0` | `0x14018` | `0x089174DC` (`0x1134DC`) | Backlog history buffer |
| `0x249B8` | `0x36B4` | subsystems | Logic board (`0xb424`), keywords (`0x1c6b4`), trailing state (`0x2d33c`) |
