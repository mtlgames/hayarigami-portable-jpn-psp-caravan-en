# Skill gotchas

One line each: the skill reference file it belongs in, then the fact.

- emulator-qa.md (§emu.py): `--selfcheck` reports "input doesn't reach the game" when the first screen is a Yes/No prompt whose default answer loops back to itself (Hayarigami Portable: left, then circle, gets past it).
- emulator-qa.md (§QA order): `--smoke` only fails a blank last frame, so a route that stops in the opening movie or on a boot prompt passes. Check something only the target screen has (here: the selected menu item's glow moves after a press).
