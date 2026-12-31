# Hayarigami Portable: Keishichou Kaii Jiken File English translation

Unofficial English fan translation of **Hayarigami Portable: Keishichou Kaii Jiken File** (流行り神PORTABLE
警視庁怪異事件ファイル, PSP, Nippon Ichi Software, 2005): the source text, graphics/movie tools, and build pipeline that
produce the `xdelta3` patch.

This repository holds no game data you can play; you need your own dump of the Japanese game. Do not share pre-patched
ROMs.

**Found a bug?** [Report it](../../issues/new/choose): untranslated text, typos, overflow, crashes. Attaching a savestate
helps most.

## Screenshots

| | |
|---|---|
| ![Title screen](docs/screenshots/01-title.png) | ![Dialogue](docs/screenshots/02-dialogue.png) |
| ![Deduction Logic](docs/screenshots/03-logic.png) | ![F.O.A.F. File Database](docs/screenshots/04-database.png) |

## Translation status

| Part | Status |
|---|---|
| Dialogue and story (Prologue, Episodes 0–2, Finale, Kirisaki, Hitomi, Yuuka, Ranko) | Translated (100%; 15,919 text entries, 0 live Japanese runs remaining) |
| Menus, options, pause/shortcut UI, Deduction Logic, F.O.A.F. File Database | Translated (100%) |
| Name entry | Translated (`ABC` default tab, expanded to 8-letter names; original Kana/Kanji tabs remain available) |
| Title screen and graphics with text | Translated (451 redrawn textures). Title logo (`流行り神 PORTABLE`), company logos, kuji-in brush kanji, paper charms, and the hornless oni clue stay Japanese |
| Opening, trailer, and ending credits movies (`.pmf`) | Translated (overlaid captions and both staff rolls redrawn in English; writing on filmed live-action scenery stays Japanese, with subtitles where readable and plot-relevant) |
| PSP OS savedata dialog and XMB title | Translated (`PARAM.SFO` and UTF-8 savedata strings; OS dialog chrome is rendered by PSP firmware / PPSSPP) |

## Target dump

The build and patch require a clean dump of the Japanese PSP game (**ULJS00035**, version 1.01,
[Redump](http://redump.org/disc/38890/)):

- **File:** `rom/Hayarigami_Portable_JPN_PSP-Caravan.iso`
- **Size:** `429,522,944` bytes
- **CRC32:** `3F94385A`
- **MD5:** `800a26224837218e4a2cddc255ab20c5`
- **SHA-1:** `160ae0366ad8acecc43bef1b31a4366db9148554`

Any other dump is refused (`rom.sha1`).

## Patching and building

### Applying a release patch

Use `xdelta3` (or Delta Patcher / xdelta UI) on your clean dump:

```
xdelta3 -d -s Hayarigami_Portable_JPN_PSP-Caravan.iso Hayarigami_Portable_EN_v1.0.xdelta hayarigami_portable_en.iso
```

### Building from source

Requires Python 3.12+ and your own dump at `rom/Hayarigami_Portable_JPN_PSP-Caravan.iso`:

- Build the English ISO: `python -X utf8 tools/build.py` -> `build/hayarigami_portable_en.iso`
- Run the identity rebuild check: `python -X utf8 tools/build.py --identity`
- Run the test suite: `python -X utf8 tools/check.py`
- Build and verify a release zip: `python -X utf8 tools/release.py --version 1.0`

## Emulator and cold boot

- **Tested in PPSSPP only** (PPSSPP v2.0.2 and PPSSPPHeadless qa-4). Physical PSP hardware, XMB rendering, and PSP OS
  firmware savedata chrome have not been tested on console.
- **Cold-boot note:** Starting without existing system data displays a prompt asking whether to start without system
  data, with the cursor defaulting to **No**. Press **Left**, then **Circle** (Circle is Confirm in Japanese PSP games).

## Known issues and notes

- **Kept Japanese art:** The title logo (`流行り神 PORTABLE`) has no official English version and stays Japanese. Spell
  kanji (`臨兵闘者皆陳列在前`), paper charms, and the hornless oni character (`鬼` without its horn) are plot subjects
  and stay Japanese, as does incidental writing on filmed live-action objects in `op01.pmf` and `tokuhou.pmf`.
- **Deduction Logic Keyword List:** The blank selectable top row in the Keyword List matches the original Japanese game
  (it clears/unselects a slot).
- **Save notices:** A few single-line Memory Stick system notices are concisely phrased to fit their one-line display rows.
- **Staff roll readings:** Staff names shared with the DS patch follow its romanization; other staff names are best
  guesses from the Japanese kanji and corrections go into `gfx/credits.tsv`.
- **Movie captions:** A few live-action frames where large Japanese captions overlapped moving footage keep soft patches
  behind the English captions.

## What's here

| Path | What it is |
|---|---|
| `script/` | Translated JSON text banks (`boot`, `keyword`, `logic`, `occult`, `selecter`, `story_00..08`). |
| `glossary.md` | Binding names, terms and style rules. |
| `gfx/` | Texture manifest, redrawn English PNGs, movie caption/credit scripts. |
| `tools/` | Python build, fit, patch, QA, debug, and release tools. |
| `tests/` | pytest suite (ROM-dependent tests skip when the ROM is absent). |
| `docs/re/` | Reverse-engineering notes. |
| `docs/decisions.md`, `docs/status.md`, `docs/status.json` | Rulings with their reasons; current progress and open bugs; each phase's check and whether it passed. |
| `docs/fonts.md` | Fonts used and their licences. |
| `AGENTS.md` | Instructions for coding agents (`CLAUDE.md` points to it). |

## Support

If you enjoy this translation, you can support my work on Ko-fi:

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/minhnhattonthat)

## Credits and licence

- Terms and shared dialogue draw on the earlier **Hayarigami DS** (v1.1) and **Hayarigami 2 DS** (v1.0) English fan
  translations.
- Redrawn textures and movies use **Old Standard Bold** and **Caveat Brush** (SIL Open Font License 1.1; see `docs/fonts.md`).
- Tools and English translation: MIT. The original Japanese text is Nippon Ichi Software's. Hayarigami is (c) Nippon Ichi
  Software; this project is not affiliated with them. Do not share patched ROMs.

The translation is made with extensive AI assistance (Claude by Anthropic). Corrections are very welcome.
