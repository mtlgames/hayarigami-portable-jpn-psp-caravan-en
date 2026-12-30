# Debug tool: MainMode, warps, string viewer, and saves

All addresses are **verified** live in PPSSPPHeadless on `ULJS00035` v1.01 (`tools/debug/verify.py`, module `haya`
load base **`0x08804000`**). `PH[0]` (`.text`/`.rodata`) and `PH[1]` (`.data`/`.bss`) both sit at `0x08804000 + vaddr`.

## MainMode dispatcher (`vaddr 0x81bc`, state at `0x08916B00` = `BASE + 0x112B00`)

| Mode (init / active) | Subsystem | Handler (`vaddr`) |
|---|---|---|
| `0x0a` / `0x0b` | Save / Load / Delete / Boot System Data | `0x1fafc` / `0x21054` |
| `0x64` / `0x65` | Title Screen / Title Menu (`TITLE_ST` `0x0894BC40`, `TITLE_CUR` `0x0894BC48`) | `0x21284` / `0x21730` |
| `0xc8` / `0xc9` | Main Story / Script Gameplay (`NmsCtl`) | `0x1cc1c` / `0x1d0d8` |
| `0x12c` / `0x12d` | Audio Drama (`task/Drama.cpp`, PSP-exclusive 6 Nights) | `0x23074` / `0x231e4` |
| `0x190` / `0x191` | Name Change / Entry keyboard | `0x24cd4` / `0x24d54` |
| `0x1f4` / `0x1f5` | F.O.A.F. Database Grid & Entry Viewer (`task/OccultFile.cpp`) | `0x238f8` / `0x23938` |
| `0x258` / `0x259` | Options | `0x22414` / `0x22480` |
| `0x2bc` / `0x2bd` | Reasoning Logic Board (`task/DetectLogic.cpp`) | `0x269fc` / `0x26ae8` |
| `0x320` / `0x321` | Scenario Select (`task/Selecter.cpp`) | `0x1e360` / `0x1e48c` |
| `0x384` / `0x385` | Game Sharing (`upload00.dat` / `upload01.dat`) | `0x236e4` / `0x236fc` |
| `0x460` / `0x461` | In-Game Pause Menu (`MENU_ST` `0x0894A7B4`, cursor `GAMESTATE+0xD15`) | `0x1da3c` / `0x1daa0` |
| `0x47e` / `0x47f` | Ending Credits Movie (`ED_RET` `0x0894BC94`, `ED_ID` `0x0894BC98`: `1`=ed01, `2`=ed02) | `0x22f98` / `0x22fa8` |
| `0x2328` | Cold-boot init (runs `STORY.DAT` label `8999`, then transitions to `0x0a`) | `0x8474` |

## Script interpreter (`main/NmsCtl.cpp`) & live globals

| What | RAM address (`0x08804000 + vaddr`) | Notes |
|---|---|---|
| `STORY.DAT` pointer | `0x0892B4F4` (`0x1274F4`) | Points to loaded uncompressed `STORY.DAT` buffer on heap |
| Script contexts (`10 × 0x414` B) | `0x0892B4F8` (`0x1274F8`) | `ctx0`: `+0` u8 state (`1`=run, `2`=timed wait `00C9`, `3`/`7`=wait circle, `9`=choice, `0x0c`=auto-skip), `+1` u8 substate (`1`=typing done), `+8` u32 `label_id`, `+0xc` u32 `label_off`, `+0x10` u32 `pc`, `+0x14` u32 `flags`, `+0x6e` u16 timed-wait limit |
| `SystemData` (`0x940` B) | `0x08930B44` (`0x12CB44`) | `+0x800..+0x880` flags 2000..2999, `+0x880..+0x890` clear ranks, `+0x890..+0x910` flags 4300+, `+0x910` u32 max chapter |
| `Settings` (`0x140` B) | `0x089314C0` (`0x12D4C0`) | `+0x105` read %, `+0x106` DB %, `+0x108..+0x10F` shortcut slots, `+0x110` BGM vol, `+0x111` SE vol |
| `GameState` (`0xD40` B) | `0x08931600` (`0x12D600`) | `+0x82..+0x882` story flags, `+0x882+slot*0x20` player names (8=surname, 9=given), `+0xd0c` menu bitmask, `+0xd12` chapter, `+0xd15` pause menu cursor, `+0xd16` playtime |
| `SELECTER` record array ptr | `0x0894A868` (`0x146868`) | `rec0 = *(*0x0894A868)`: `+0x30` u32 `start_label` (originally `1`), `+0x44` u8 `chapter_id` |
| Bonus menu unlock byte | `0x088DB540` (`0x0D7540`) | Non-zero unlocks 3rd Bonus menu entry |

## Scene warp (`tools/debug/warp.py`, `tools/debug/scenes.tsv`)

- **Clean cold-boot warp:** boots past the empty-memstick prompt (`left`, `circle`), skips `op01.pmf` and the title intro
  until `MainMode == 0x65` and `TitleState == 4` (~550–950 frames, ~9 s).
- **Any of the 1,009 `STORY.DAT` labels:** overwrites `*(rec0 + 0x30) = target_label` and `*(rec0 + 0x44) = chapter_id`
  before pressing New Game -> Prologue, then restores `rec0` once `MainMode == 0xC9`. When warping past a chapter's
  `07D8` logic-diagram load, prepends `07DC + 07D8 <diagram> + 07D7 1` in front of `label_off` in RAM so the Logic Board
  is populated, then restores those bytes after execution passes them.
- **Unlocks & menus:** `unlock_all()` sets `SystemData` unlock flags and `max_chapter = 9` so Scenario Select, all 200
  Database entries, and Audio Drama open cleanly. In-game menus warp into `ep0_10001`, open the pause menu (`triangle`),
  wait for `MENU_ST == 1`, set cursor `GAMESTATE+0xD15`, and confirm.
- **Ending credits movies (`hyarigami_ed01.pmf`, `hyarigami_ed02.pmf`):** triggered cleanly by executing `038A` (stop
  BGM) + `051A` + `07D9 <1|2> 01` in Story Mode so `0x7868` (audio idle check) passes immediately.

## String viewer (`tools/debug/msgview.py`)

Loads a Story Mode savestate (e.g. `work/states/ep0_10001.ppst`) or cold-boots, copies any `STORY.DAT` `0003` message
(or a synthetic `0003` block from `--text`) into the safe scratch region at `STORY_PTR + 0x1F90` (saved and restored)
wrapped in `00CC 0003` (instant clear page) + `0004` + `00CF 0002` + `00D8 80808080` ... `00CC 0103` + `0004`, zeroes
any `00C9` timed-wait limit at `CTX0 + 0x6E` so title cards finish immediately, shoots each message, logs `TEXT <id>`
to `textcover.log`, and checks `--verify-distinct`.

## Save editor (`tools/debug/save.py`, `tools/debug/save_layout.md`)

Uses `tools/debug/ppsspp_plain_save.ini` (`EncryptSave = False`). Base game-written plain saves live in
`tests/saves/base/` (`ULJS00035HDATA00` System Data `0xA80` B + `ULJS00035HDATA01` Play Data `0x2806C` B).
`warp.py regen --make-test-saves` edits copies to another chapter/name/playtime (`test_ep2`) and max-width stress values
(`test_stress`), cold-boots both through Title -> Continue -> Load, and proves RAM matches.
