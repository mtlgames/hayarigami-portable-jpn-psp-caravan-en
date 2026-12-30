# Script bytecode, text sources, and DS overlap

All script and database files live uncompressed inside `USRDIR/start.dat` (see `archives.md`). System/UI strings live
in `SYSDIR/BOOT.BIN` (`EBOOT.BIN`). Same engine family as `../hayarigami-ds-toshi-densetsu-kaii-jiken-en` (DS port of
this game), with the PSP-specific differences verified below.

## Summary of all text sources

| Source | Location | Encoding | Count | Roundtrip |
|---|---|---|---|---|
| `STORY.DAT` | `start.dat` | XOR `0xFF` Shift-JIS | 14,446 entries (14,169 `msg`, 255 `logic_slot`, 6 `name_default`, 2 `name_prompt`, 14 `logic_prompt`) + 89 residue rows | **verified** |
| `LOGIC.DAT` | `start.dat` | XOR `0xFF` Shift-JIS | 671 entries (165 `logic_profile`, 506 `logic_topic`) | **verified** (byte-exact, 77,328 B) |
| `OCCULTFILE.DAT` | `start.dat` | XOR `0xFF` Shift-JIS | 400 entries (200 titles + 200 bodies) | **verified** (byte-exact, 245,632 B) |
| `KEYWORD.DAT` | `start.dat` | **plain** Shift-JIS | 227 entries (+ kana readings) | **verified** (byte-exact, 10,080 B) |
| `SELECTER.DAT` | `start.dat` | XOR `0xFF` Shift-JIS | 9 chapter titles (+ 9 unused short names) | **verified** (byte-exact, 720 B) |
| `BOOT.BIN` `.rodata`/`.data` | `EBOOT.BIN` | plain CP932 and UTF-8 | 140 CP932 UI strings + 10 menu records + 6 UTF-8 save strings, 10 data rows | **verified** (ELF relocs + raw scan) |
| `PARAM.SFO` | `PSP_GAME` | UTF-8 | 1 XMB title | **verified** (SFO key index) |

## Extraction and coverage (Phase 4)

`python -X utf8 tools/extract.py --out work/fresh-script` reads the pinned ISO and writes a fresh dump. It refuses
to overwrite any existing document. The tracked `script/*.json` files have 16,102 rows, including 192 marked
`data`. The 15,910 other rows are candidates for the marker build. `python -X utf8 tests/test_extract.py`
checks the Japanese, IDs and layout against the original, re-encodes the fields from the committed JSON and
compares all seven reconstructed files byte for byte. It also checks the command, record and pointer counts,
scans for uncovered CP932 runs and names, and checks UTF-8 strings in the ELF. This proves original-layout
replay. Relocation and whether a string is actually displayed need the marker build.

- `id` is bank plus hexadecimal file offset. `story_00` covers labels below 10000, then one file per 10000 labels.
  `label` is the enclosing script label. `slots` are decimal half-open byte ranges. For messages the ID points
  at the opening command, the range covers the body, and embedded `[slot:hexOffset]` tokens expand from separate
  `logic_slot` rows. Do not insert the latter twice. `ptr` lists file offsets of pointer fields for the containing
  record, or arrays of ELF relocation sites (word or HI16/LO16 pair). Check shared HI16s before moving strings.
  `max` is a fixed capacity in bytes without the NUL, or null where no such field applies. Widths still need measuring.
- `jp` retains spaces and punctuation. `[XX]` preserves a byte, including `[0D][0A]` in Audio Drama descriptions.
  `[|]` separates independently padded adjacent runs. Profiles and encyclopedia bodies use `[n]` for NUL-delimited
  lines. UTF-8 rows use literal Unicode with JSON newline escapes. `en` starts empty (`--lang` selects the target).
  Use stable IDs for translation memory. Do not merge rows by Japanese text.
- Verified scan exceptions in `tests/test_extract.py` include ID arrays under `0321`, a double and two binary
  sequences in BOOT, and the stale ends of logic topics. The remaining start archive files were also scanned for
  names and kana in both encodings. Only a texture and the JIS conversion table gave kana-like matches.
  Graphics, the keyboard grid, separate Game Sharing programs and the PSP firmware updater are outside this check.

## `STORY.DAT` (2,649,504 bytes)

- **Verified (full walk `0x1f90..0x286d94`, 0 unreadable bytes, 12 zero pad bytes to `0x286da0`):**
  - Header: `u32 start_offset` (`0x1f90`), `u32 label_count` (`1,009`), then `1,009` pairs `(u32 label_id, u32 file_offset)`.
    Offsets are absolute inside `STORY.DAT` and must be rewritten whenever text length changes.
  - All 9 scenarios are combined into this single file:
    - `1..99`: Prologue (`序章`)
    - `8001..8999`: Opening / common subroutines
    - `10001..19999`: Ep. 0 Chain Mail (`第零話 チェーンメール`)
    - `20001..29999`: Ep. 1 Kokkuri-san (`第一話 コックリさん`)
    - `30001..39999`: Ep. 2 Oni (`第二話 鬼`)
    - `40001..49999`: Final Ep. The Nameless Station (`最終話 名前の無い駅`)
    - `50001..59999`: Kirisaki Route (`霧崎編 さとるくん`)
    - `60001..69999`: Hitomi Route (`人見編 カシマレイコ`)
    - `70001..79999`: Yuka Route (`ゆうか編 神隠し`)
    - `80001..89999`: Ranko Inudo (`退魔師 犬童蘭子`)
    - (No `隙間録` — that was a DS-only addition; PSP instead has the 6 Audio Drama tracks in `BOOT.BIN`/`trtx.tx2`.)
  - Commands: `FF <u8 len> <u16 opcode> <args...>` padded to 4-byte alignment; `len` includes the 4-byte header.
    107 unique opcodes, 42,656 text runs (612,362 characters).
  - Text runs: XOR `0xFF` Shift-JIS (with occasional 1-byte ASCII such as `.` in `Ｆ.Ｏ.Ａ.Ｆ.` and spaces), terminated by
    `0x00` or the next command's `0xFF`, padded to 4 bytes.
- **Verified PSP vs DS differences:**
  - Opcode `0001` (label): `len = 12` (`ff 0c 01 00 <u32 label_id> <u32 0>`), vs DS `len = 8`. All 1,009 label offsets
    land on `ff 0c 01 00`.
  - Opcode `0003` (message start, 14,228 occurrences): `len = 10` (`ff 0a 03 00 <6 arg bytes>`, padded with 2 zero bytes to
    12 bytes), vs DS `len = 12`. Message body begins at `offset + 12` (`(4 + len(args) + 3) & ~3`).
  - All 744 six-byte `0391` commands occupy 12 bytes. The extra zero word (e.g. `0xfcb8`) follows the aligned
    command in 36 cases inside messages and 708 outside. This is independent of text length.
  - 121 nonempty runs lie outside `0003..0004`. Of these, 32 belong to 14 logic prompts in `0835..0836`,
    interleaved with `0837` ID lists. The fifteenth prompt at `0xc8bc` only contains an ID list. Keep all 89
    other runs (authoring fragments and whitespace) as data. 59 ordinary messages contain controls alone.
  - String-carrying opcodes (verified by scanning all opcodes with `max_len > 16` or variable length):
    - `00D0`: ruby text (`u8 len`, XOR SJIS, NUL), closed by `00D1` (651 occurrences).
    - `0323`: default player name (`u8 slot`, XOR SJIS, NUL; 6 occurrences: slots 0/8 `風海`, slots 1/9 `純也`).
    - `03E9`: name-entry prompt (8 header bytes + XOR SJIS + NUL; 2 occurrences: `苗字を入力してください`, `名前を入力してください`).
    - `0579`: F.O.A.F. registration banner (4 header bytes + XOR SJIS + 1–2 NULs to even length; 255 occurrences).
    - Variable-length `0321`, `07DB`, `0837` hold only 16-bit ID arrays, no text (verified).
  - Control codes inside messages: `00CC` (`0000` `[n]`, `0100` `[w]`, `0103` `[p]`, `0003` `[e]`), `00C9` `[wait:N]`,
    `00CA` `[pause:hex]`, `00CF` text speed, `00D0`/`00D1` ruby, `00D2` left margin, `00D4` y-offset, `00D5` player name
    (`[name:8]`/`[name:9]`), `00D6` x-skip, `00D8` color, `00D9` inline icon, `0066`/`0067`/`0068`/`0069` choices, `07D1`
    keyword `[var:XXXX]`, `07D7`/`07D8`/`07DC` logic diagram control.

## `STORY.DID` (113,840 bytes)

- **Verified:** `u32 count` (`14,228` — exact match to `0003` message count in `STORY.DAT`!), followed by `14,228` pairs
  `(u32 label_id, u32 msg_index_packed)` (`4 + 14228*8 = 113,828`, 12-byte pad to 16). Stores read-flag IDs, no file offsets.

## `LOGIC.DAT` (77,328 bytes)

- **Verified (byte-exact roundtrip):** 11 sections (`u32 count = 11`, `(u32 id, u32 offset)` pairs). Same record structure
  as DS (`logic_profile`: 165 multi-line XOR strings; `logic_topic`: 506 fixed 46-byte slots, max 45 bytes), with two PSP
  differences:
  1. Topic record header bytes `+2..+3` are non-zero (`0x7c83`), not `0x0000`. Identify topic records by
     `record[1] > 0 and len(record) == 4 + 0x30 * record[1]`.
  2. Profile records pad to 4 bytes with `pad(body, 4)` (0 pad bytes when already 4-aligned), and untouched 46-byte topic
     slots can hold stale bytes after their NUL terminator.

## `OCCULTFILE.DAT` (245,632 bytes)

- **Verified (byte-exact roundtrip):** 200 records (`u32 count = 200`, `(u32 id, u32 offset)` pairs). Identical layout to DS
  (70-byte XOR title at `+8`, `u16 line_count` at `+6`, NUL-terminated XOR body lines from `+92`, padded to 4), except the
  final record (`id=100`, index 199) has a 12-byte trailing pad (`7ebb` = stray `．` + 10 zero bytes) to align the file to 16.

## `KEYWORD.DAT` (10,080 bytes) & `SELECTER.DAT` (720 bytes)

- **Verified (byte-exact roundtrip with DS parser unchanged):**
  - `KEYWORD.DAT`: 228 rows (`0xE4`), 227 non-empty plain Shift-JIS keywords + family/given kana readings.
  - `SELECTER.DAT`: 9 indexed records, first two spaced `0x48` apart, then `0x4c`. Read the offsets rather than
    assuming a stride. Each has a 32-byte XOR title, 16-byte XOR short name and metadata (including
    start/end `STORY.DAT` label IDs: `1..99`, `10001..19999`, ..., `80001..89999`).

**Phase 5 correction** — All 18 fields are player text. The database footer calls `1f804` from
  `24b2c` to fetch the full title. The save header calls `1f87c` from `1fbc0` to copy record+32.
  A marked long title showed in the database while the save screen still showed 序章. The nine
  short titles are now translation rows, bringing the counts to 15,919 candidates and 183 data rows.
  Scenario Select itself uses the separate chapter textures.

## `BOOT.BIN` (`EBOOT.BIN`) text ranges

- **Verified (ELF relocation walk + unreferenced scan):**
  - **`.rodata` cluster 0 (`0x68a00..0x68ea4`):** dialog buttons (`はい`, `いいえ`, `戻る`), shortcuts (`バックログ`,
    `キャンセル`, `高速スキップ`), name-change labels & defaults (`風海`, `純也`), scenario-select prompts, read error.
  - **`.rodata` cluster 1 (`0x690bc..0x69b24`, inclusive starts):**
    - Eight shortcuts beginning with a two-byte pixel skip (`3e xx`). Preserve that prefix outside the text span,
      including the first five shortcuts before `0x69104`.
    - Shortcut/menu strings (`>\n高速スキップ`, `メッセージパネル`, etc.)
    - **PSP-exclusive Audio Drama (6 Nights) titles & descriptions (`0x69224..0x695b4`):** `第一夜 『笑顔の男』` ..
      `第六夜 『肉』` plus 6 multi-line (`\r\n`) introductions.
    - Wireless LAN / Game Sharing warning (`0x6960c`, `\n`-delimited).
    - Database labels (`Ｆｉｌｅ`, `Ｎｏ．`, `不明`, `未取得`), name-entry UI (`かな`, `カナ`, `英数`, `漢字`, `中止`,
      `決定`, `削除`, `入力`, `初期値`, `戻る`, confirmations), logic-mode labels (`フリーカーソルモード`, `キーワード一覧`,
      `ズームアウト`/`ズームイン`, `解説モード`, `検証？`, `前送り`/`後送り`).
  - **`.rodata` cluster 2 (`0x6a6f8..0x6ae6c`):** save/load & Memory Stick Duo prompts (51 strings, including boot prompt
    `システムデータをロードせずにゲームを開始しますか？`, `プレイ時間 %s`, `既読率 %s　取得率 %s`, Memory Stick Duo™
    messages using `㌻` and `㈱`).
  - **UTF-8 savedata strings (`0x6b73c..0x6b920`):** six save prompts included for marker verification, four SDK
    example game descriptions marked as data. Five `亜` glyph samples and the writable `悪悪` debug buffer
    (`0x68ea4`, stores at vaddr `0x20600` and `0x20608`) are also data.
  - **`.rodata` Game Sharing abort (`0xa3ce4`):** `シェアリングが中断されました。`
  - **`.data` fixed menu table (`0xa8348..0xa8438`, 10 × 24-byte slots):** only entry 0 (`セーブ`) has a direct relocation;
    entries 1..9 (`ロード`, `データ削除`, `オプション`, `データベース`, `氏名変更`, `推理ロジック`, `シナリオ選択`,
    `タイトルへ戻る`, `戻る`) are indexed by `base + i * 0x18`.
  - **`.data` name-entry keyboard (`0xa84e0..0xab400`):** kana/kanji character grid (engine work for English entry, not
    translated as dialogue).

## Overlap with DS translation (`../hayarigami-ds-toshi-densetsu-kaii-jiken-en`)

- **Verified (measured against all DS `script/*.tsv`, 15,709 unique JP strings):**
  - `KEYWORD.DAT`: **227 / 227 (100.0%)** exact match.
  - `SELECTER.DAT`: **9 / 9 (100.0%)** exact match.
  - `LOGIC.DAT`: **670 / 671 (99.9%)** normalized text match.
  - `OCCULTFILE.DAT`: **200 / 200 (100.0%)** titles exact, **374 / 400 (93.5%)** normalized match (diffs are line breaks).
  - `STORY.DAT`: **12,524 / 14,432 (86.8%)** normalized text match; spot-checking the 1,908 remaining entries shows most
    are the same prose with PSP-vs-DS line breaks (`[n]`), punctuation (`Ｆ.Ｏ.Ａ.Ｆ.` vs `Ｆ．Ｏ．Ａ．Ｆ．`, `㊤㊥㊦` vs
    `――`), or PSP-specific control explanations (`[c:00d9]` button icons, 200-entry DB notes).
  - **Conclusion for Phase 6:** reusing the verified DS v1.1 glossary (`glossary.md`) and translations where the Japanese
    matches (after adapting line wraps and PSP button names) will cover ~90%+ of the game consistently under decision D11,
    leaving only PSP-specific lines (`BOOT.BIN` Audio Drama / Memory Stick / Game Sharing prompts and differing script lines)
    to translate fresh.
