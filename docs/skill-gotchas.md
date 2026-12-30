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
- pipeline.md (skill paths): tools/skill.py exports SCRIPTS as a string. Join with pathlib.Path or an f-string.
