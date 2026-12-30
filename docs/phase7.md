# What phase 6 leaves to phases 7 and 8

Found while translating; each is engine or build work, or something only the running game can show. Tick or delete a
line when it is done.

## Build: insertion
- [ ] Text: `tools/fit.py` gives the stored form of every line (wrap, pages, placed lines); the build has to call it.
- [ ] Page breaks: `[np]` ends a page and opens another message with the same head (0004 + 0003). Keep STORY.DID's read
      flags right. Messages that play by themselves turn after about 3 s.
- [ ] A message with more than 3 lines of choices starts higher (y), as the original does.
- [ ] Placed lines that were centred on Japanese widths are centred on the English ones.
- [ ] `insert.latin`: the full-width symbols that stay (♪ ○ × ■ ㊨ ™ ㈱) as their own codes.
- [ ] `insert.system_text`: `[0D][0A]` and `[0A]`.
- [ ] Textures: `tools/gfx.py` (`english()`, `encode()`), in every pack a texture stands in.
- [ ] Movies: `tools/movies.py` `files()` returns {disc path: new movie}; same size as the originals.

## Text
- [ ] The polish pass: the open lines of `docs/polish.md`, then the changed files read again.

## Engine: boxes to enlarge (`PLANNED` in tools/fit.py; empty it as they are done)
- [ ] choice 350, logic_slot 444 (each banner starts further left), keyword 260, logic_topic 505, occult_title 330,
      name_default and the name grid (8 cells), name_confirm 210, menu 44, logic_menu 118, key_config 118, pause_menu 160,
      drama_title 190, drama_body 280.
- [ ] name_tab 81: the name entry's four tabs read Hiragana, Katakana, ABC, Kanji (74 + 81 + 39 + 40 px with their gaps and
      brackets, at x280-465 today). Start them further left, into the empty half of the bar, or draw them smaller.
- [ ] The menu readers have to accept single-byte ASCII: 46-byte logic topics, 15-byte short titles, 64-byte queue.
- [ ] The keyword's width between its brackets is measured for full-width letters.
- [ ] bg5557 (key configuration) is redrawn with longer rules: left labels' centre 117 -> 99, right ones' 363 -> 381.

## On screen (phase 8): look at these
- [ ] Placed lines: story 1b1b14, 1ea618, 214338, 21cefc, 1edb78, 05e050, 0644e0, 0645a0, 07a3c8, 07a7b4, 07a838, 07a980,
      07ac24, 07ae44, 07b25c, 07b480, 07b4e8, 0c6d9c, 0c6f2c, 0c7c80. Titles 04fd6c, 004680.
- [ ] Logic prompts 00c600, 01271c, 00c04c, 00c090, 00c0d0, 00e410, 014c74.
- [ ] Textures: the spacing of the cards tex5909-5915, the haiku tex5918-5921, the small lettering of bg0901, the pairs of
      case-file strips, tex5102 (the reading "Detective Tokonatsu" is a guess).
- [ ] The seal of sys1 ("Done", 24 x 24, 済 in the original): find the screen that stamps it and see that it reads there.
- [ ] The staff rolls and both caption movies, played in the emulator with sound.
