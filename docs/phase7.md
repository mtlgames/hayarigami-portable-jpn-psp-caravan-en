# What phase 7 leaves to phase 8

Phase 7's own list (insertion, the polish pass, the boxes and the menu readers) is done; `python -X utf8 tools/phase7.py`
is its check. What only playing can show is left. Tick or delete a line when it is done.

## Look at these in the running game
- [x] Placed lines: story 1b1b14, 1ea618, 214338, 21cefc, 1edb78, 05e050, 0644e0, 0645a0, 07a3c8, 07a7b4, 07a838, 07a980,
      07ac24, 07ae44, 07b25c, 07b480, 07b4e8, 0c6d9c, 0c6f2c, 0c7c80. Titles 04fd6c, 004680. (Verified in `checks/placed_a/b/c`; fixed `00d2`/`00d6` 1:1 screen-pixel centring and line wraps.)
- [x] Logic prompts 00c600, 01271c, 00c04c, 00c090, 00c0d0, 00e410, 014c74, with their answers filled in. (Verified in `checks/logic_prompts`; fixed `0x0579` slot buffer to 64 B and Self-Question prompt line wraps.)
- [x] A registration banner sliding in during a chapter (the debug tool only showed it parked). (Verified live in `checks/reg_banner` at `label_10111`; fixed `0x0579` 30-byte truncation via `.bss` slot buffer.)
- [x] The database's lower strip with a long title, and the logic topic line with a long answer. (Verified in `menus/database` entry #83/#89 and `menus/logic_detail`.)
- [x] Textures: the spacing of the cards tex5909-5915, the haiku tex5918-5921, the small lettering of bg0901, the pairs of
      case-file strips, tex5102 (the reading "Detective Tokonatsu" is a guess). (Verified in `checks/scene_art` and `checks/scene_art_2`; cleaned residual pixels on bus stop `bg1500`/`bg1501`.)
- [x] The seal of sys1 ("Done", 24 x 24, 済 in the original): find the screen that stamps it and see that it reads there. (Stamped via opcode `0x00d9 0e` next to already-picked choices when `SystemData+0x890` read-choice bits are set; verified at 2x zoom on Prologue `story:005704`.)
- [x] The opening and the trailer's captions, and both staff rolls, with sound. (Verified live in `movies/op01_ingame`, `movies/tokuhou_ingame`, `movies/ed01_ingame`, `movies/ed02_ingame`; `tools/movies.py check` confirms audio preserved.)
