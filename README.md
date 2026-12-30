# Hayarigami Portable: Keishichou Kaii Jiken File English translation

Unofficial English fan translation of **Hayarigami Portable: Keishichou Kaii Jiken File** (流行り神PORTABLE
警視庁怪異事件ファイル, PSP, Nippon Ichi Software, 2005): the source text and tools that build the patch.

**Work in progress:** there is no patch to download yet. This repository holds no game data you can play; you need your
own dump of the Japanese game.

**Found a bug?** [Report it](../../issues/new/choose): untranslated text, typos, overflow, crashes. Attaching a savestate
helps most.

## Translation status

| Part | Status |
|---|---|
| Dialogue / story | Not started |
| Menus and system messages | Not started |
| Title screen and graphics with text | Not started |

## What's here

| Path | What it is |
|---|---|
| `glossary.md` | Binding names, terms and style rules. |
| `tools/` | Python tools. |
| `tests/` | pytest suite (ROM-dependent tests skip when the ROM is absent). |
| `docs/re/` | Reverse-engineering notes. |
| `docs/decisions.md`, `docs/status.md`, `docs/status.json` | Rulings with their reasons; current progress and open bugs; each phase's check and whether it passed. |
| `docs/fonts.md` | Fonts used and their licences. |
| `AGENTS.md` | Instructions for coding agents (`CLAUDE.md` points to it). |
| `.codex/agents/`, `.opencode/agents/` | Subagent types (translator, reviewer, visual QA, playtester, graphics) for Codex and opencode; Claude Code gets them from the plugin. |

## Your own dump

The tools need Python 3.12+ and your own dump of the Japanese game (ULJS00035, version 1.01), copied to
`rom/Hayarigami_Portable_JPN_PSP-Caravan.iso` (429,522,944 bytes, SHA-1 `160ae0366ad8acecc43bef1b31a4366db9148554`). Any
other dump is refused, see `rom.sha1`.

Run `python -X utf8 tools/build.py --identity` from the repository root to unpack and rebuild the disc, then compare
every byte with your dump. The rebuilt image at `build/hayarigami_portable_en.iso` still contains the original
Japanese text. Run `python -X utf8 tools/check.py` with pytest installed to run the test suite.

## Support

If you enjoy this translation, you can support my work on Ko-fi:

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/minhnhattonthat)

## Licence

Tools and English translation: MIT. The original Japanese text is Nippon Ichi Software's. Hayarigami is (c) Nippon Ichi
Software; this project is not affiliated with them. Do not share patched ROMs.

The translation is made with extensive AI assistance (Claude by Anthropic). Corrections are very welcome.
