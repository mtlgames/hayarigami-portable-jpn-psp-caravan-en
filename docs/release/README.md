# Hayarigami Portable: Keishichou Kaii Jiken File — English Translation v{VERSION}

Unofficial English fan translation patch for **Hayarigami Portable: Keishichou Kaii Jiken File**
(流行り神PORTABLE 警視庁怪異事件ファイル, PSP, ULJS00035 v1.01, Nippon Ichi Software, 2005).

This package contains only an `xdelta3` patch and this README. No game files or pre-patched ROMs are included.

## Translation status

| Part | Status |
|---|---|
| Dialogue and story (Prologue, Episodes 0–2, Finale, Kirisaki, Hitomi, Yuuka, Ranko) | Translated (100%, 0 live Japanese runs remaining) |
| Menus, options, pause/shortcut UI, Deduction Logic, F.O.A.F. File Database | Translated (100%) |
| Name entry | Translated (`ABC` default tab, expanded to 8-letter names; original Kana/Kanji tabs remain available) |
| Title screen and in-game graphics with text | Translated (451 redrawn textures). Title logo (`流行り神 PORTABLE`), company logos, kuji-in brush kanji, paper charms, and the hornless oni clue stay Japanese |
| Opening, trailer, and ending credits movies (`.pmf`) | Translated (overlaid captions and both staff rolls redrawn in English; writing on filmed live-action scenery stays Japanese, with subtitles where readable and plot-relevant) |
| PSP OS savedata dialog and XMB title | Translated (`PARAM.SFO` and UTF-8 savedata strings; OS dialog chrome is rendered by PSP firmware / PPSSPP) |

## Target dump

Apply the patch to a clean Japanese ISO dump matching the following checksums:

- **Base ISO:** `Hayarigami_Portable_JPN_PSP-Caravan.iso` (ULJS00035, v1.01)
  - {BASE}
  - MD5: `800a26224837218e4a2cddc255ab20c5`
  - Redump entry: http://redump.org/disc/38890/
- **Patched ISO:**
  - {PATCHED}

## How to patch

Use **xdelta3** (v3.1.0 or compatible) or a GUI front end such as **Delta Patcher** / **xdelta UI**:

```
xdelta3 -d -s Hayarigami_Portable_JPN_PSP-Caravan.iso Hayarigami_Portable_EN_v{VERSION}.xdelta hayarigami_portable_en.iso
```

## Emulator and cold boot

- **Tested in PPSSPP only** (PPSSPP v2.0.2 and PPSSPPHeadless qa-4). Not tested on physical PSP hardware.
- **Cold-boot note:** Starting without existing system data displays a prompt asking whether to start without system data, with the cursor defaulting to **No**. Press **Left**, then **Circle** (Circle is Confirm in Japanese PSP games).

## Known issues and notes

- **Kept Japanese art:** The title logo (`流行り神 PORTABLE`) has no official English logo and remains Japanese. Spell kanji (`臨兵闘者皆陳列在前`), paper charms, and the hornless oni character (`鬼` without its horn) are plot subjects and remain Japanese, as does incidental writing on filmed live-action objects in the opening and trailer movies.
- **Deduction Logic Keyword List:** The blank selectable top row in the Keyword List is original game behavior (it clears/unselects a slot).
- **Save notices:** A few single-line Memory Stick system notices were concisely worded to fit their one-line display rows.
- **Staff roll readings:** Staff names shared with the DS patch follow its romanization; remaining staff names are best-effort readings from the Japanese kanji and corrections are welcome.
- **Movie captions:** A few live-action frames where large Japanese captions overlapped moving footage retain soft background patches behind the English captions.

## Credits and licence

- Terms and shared dialogue draw on the earlier **Hayarigami DS** (v1.1) and **Hayarigami 2 DS** (v1.0) English fan translations.
- Fonts used for redrawn textures and movies: **Old Standard Bold** and **Caveat Brush** (SIL Open Font License 1.1).
- Tools and English translation: MIT licence. Original game and Japanese text are copyright Nippon Ichi Software. This is an unofficial fan project not affiliated with Nippon Ichi Software. Do not distribute pre-patched ROMs.
- This translation was produced with extensive AI assistance (Claude by Anthropic and OpenAI/Google models during review and QA). Bug reports and wording corrections are very welcome at the project repository.
