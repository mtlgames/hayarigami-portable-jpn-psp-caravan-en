# Skill gotchas

One line each: the skill reference file it belongs in, then the fact.

- pipeline.md (§Identity build) — Hayarigami Portable texture packs have nonzero table padding and a duplicate ID within a single pack. Preserve the padding and keep ordered entries so both copies survive.
- emulator-qa.md (§PPSSPP) — On a busy host a live PPSSPPHeadless process can miss the 30-second debugger startup deadline with an empty log. A later cold boot of the same ISO passed without changing the emulator slot limit.
- emulator-qa.md (§emu.py): `--selfcheck` reports "input doesn't reach the game" when the first screen is a Yes/No prompt whose default answer loops back to itself (Hayarigami Portable: left, then circle, gets past it).
- emulator-qa.md (§QA order): `--smoke` only fails a blank last frame, so a route that stops in the opening movie or on a boot prompt passes. Check something only the target screen has (here: the selected menu item's glow moves after a press).
- emulator-qa.md (§PPSSPP): calling `psp.Run(...)` directly leaves `WS` at its default 30 s socket timeout (whereas `psp.py main()` raises it to `--timeout`); scripts that decode H.264 `.pmf` movies in software rendering should call `run.ws.s.settimeout(300)` and retry `psp.Run` on startup `0xC0000142` / port-open errors.
- pipeline.md (§Extract): inspect runs outside message opcodes before discarding them. Hayarigami PSP puts 32 fragments in separate logic prompts, and every extra zero word belongs to opcode 0391.
- platform-psp.md (text): scan utility strings as UTF-8 even in a CP932 game. Savedata prompts and SDK example descriptions can share the same ELF region.
- platform-psp.md (font): a renderer can accept ASCII for dialogue but require pairs in its queue. Mirroring ASCII glyph IDs in a vacant SJIS row also avoids the literal > pixel-skip escape.
- pipeline.md (marker): check every short duplicate in context. SELECTER record+32 feeds the save header even though the chapter selection screen is a texture.
- emulator-qa.md (warp): choose the preceding logic diagram by the relocated label table. Fixed Japanese offsets can silently select the wrong diagram after a rebuild.
- pipeline.md (width gate): a page can fit horizontally and still lose the final rows. The Hayarigami ten-row diary stopped at about 300 displayed glyphs despite a 680-record page buffer. A 280-glyph page showed the tenth line and arrow.
- translation.md (reuse): a port of the same game that is already translated is the best translation memory. Match on NFKC-normalised Japanese (full-width Latin, ㌻ standing for a space, line breaks removed), then undo the shortenings the smaller screen forced.
- translation.md (§Story pass): a changed chapter is reviewed again, and a reviewer asked the same question keeps finding Importants. Give the second reading the first report and a stricter bar ("wrong for the player"): 35 of 36 chapters then passed (`tools/review.py again`).
- translation.md (§Story pass): a finding fixed in one chapter often has copies the reviewer did not list (the keyword, logic topics, other chapters). Grep the old term after every round.
- platform-psp.md (§Video): a staff roll over still pictures needs no inpainting. The background under a line is what the same pixels show a few frames before and after, between two lines. Only lines that stand still need it.
- platform-psp.md (§Video): measure a roll's scroll against its own stitched strip and keep the points as data. It is linear until it eases out at the end, where a straight line is 20 px off.
- pipeline.md (§Checks): test a table of letter widths against the font as the build changes it, not as the disc has it. Two glyphs redrawn by the build had stale widths.
- SKILL.md (guard): in-place `sed` is refused for any file, and also when a heredoc only mentions it. The Edit tool trims a blank at the end of a line.
- pipeline.md (skill paths): tools/skill.py exports SCRIPTS as a string. Join with pathlib.Path or an f-string.
- translation.md (§Story pass): `batches.py chapters` lets text with no story order (menus, keywords, database) out of the gate on the word that batch review covers it. 1,473 lines had no review at all. Give such lists files and verdicts of their own, cut at fixed ids so that an edit in one leaves the others valid.
- translation.md (§Story pass): writing `fixed` for a chapter whose corrections went in after the last reading hides that nobody read them, and one such late Minor brought back an error an earlier review had caught. Keep the hash of the chapter each report was written on, and take verdicts only from reports on the current text.
- graphics.md (§Survey): check each "kept: no Japanese on it" row against the survey and an 8x zoom. A 24 px seal on a sheet of Latin icons was waived that way.
- platform-psp.md §Video: PPSSPP stops at a re-encoded PSMF GOP (sceMpegAvcDecode 0x806101fe) when its SEIs differ from the stream's; keep the original's VUI and SEIs on x264's slices.
- platform-psp.md §Graphics: a TX2 256-colour palette is in PS2 order only when header byte 15 bit 1 is clear; assuming it for all gives speckles. An encode/decode roundtrip cannot catch this: compare with a game screenshot.
- emulator-qa.md (§PPSSPP): `psp.py` launches PPSSPPHeadless at `IDLE_PRIORITY_CLASS`; running normal-priority ONNX `ocr_jp.py` concurrently starves PPSSPPHeadless and causes WebSocket startup timeouts. Run OCR only when no PPSSPP workers are active.
- emulator-qa.md (§Visual QA): 2-column 480x272 contact sheets paired side-by-side with JP (1920 px wide) get downscaled by vision models into "unreadable at sheet scale"; use 1-column sheets (960 px paired) plus targeted 2x crops for small HUD bars and signs.
- platform-psp.md (§Engine patching): floating-text slot structs at `seg1+0x6C8E0` have stride `0x4A` (2-byte aligned, not 4-byte); storing a 32-bit pointer into slot+0 with `sw`/`lw` SIGSEGVs on odd slots — use `swl`/`swr` and `lwl`/`lwr`.
- pipeline.md (§Fit): both Hayarigami PSP `00d2` and `00d6` x-placement opcodes take 1:1 screen pixels relative to x=16, not 640x448 3/4 units; scaling `00d2` by 4/3 pushed centred lines visibly off-centre.
