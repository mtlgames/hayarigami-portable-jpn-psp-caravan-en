# Graphics brief - Hayarigami Portable: Keishichou Kaii Jiken File (PSP)

You redraw Japanese text drawn as graphics (menu labels, banners, name plates, signs) in English for a fan patch of a
horror detective visual novel. Work only on the groups named in your dispatch, one at a time in the order given, each
finished before the next. Do all the drawing yourself; do not dispatch subagents.
Read files over ~4 KB in parts (offset/limit, about 60 lines): a whole read may come back cut.

## Read first
1. `work/gfx/<group>.txt`: your textures and their sizes. Some may hold no Japanese: say so in the report, draw nothing.
2. `tools/gfxkit.py` (the drawing helpers), `tools/gfx.py` (docstring), `tools/gfx_terms.py` (a finished generator).
3. The DS patch of the same game has the same pictures at a smaller size, all redrawn and reviewed. Its generators hold
   the English wording: `../hayarigami-ds-toshi-densetsu-kaii-jiken-en/tools/gfx_*.py` (read only: never write there), its
   pictures are `../hayarigami-ds-toshi-densetsu-kaii-jiken-en/gfx/out/*/NAME.K.png`. **Use its wording for the same
   picture**, in the larger PSP picture with more room. Check that the Japanese is the same here. Do not scale its
   pictures up.
4. `glossary.md`: names and terms exactly as there. `docs/fonts.md`: only fonts under `fonts/`.

## How it works
- `python -X utf8 tools/gfx.py export NAME ..` writes `work/gfx/jp/NAME.png` (RGBA).
- Write one generator per group, `tools/gfx_<group>.py`, with the file-write tool. It reads the originals through
  `gfxkit.open_art`, redraws, and saves `gfx/out/<group>/NAME.png` (same size). Keep the wording in a table, one row per label.
- A texture stores 256 colours (4bpp ones 16) with alpha; the build makes the palette. See-through labels stay see-through.
- Every sprite of a sheet must stay inside the area its Japanese stood in: the game cuts it out by fixed coordinates.
  Two states of a label (plain and highlighted) get the same letters at the same place.

## You may write only
`tools/gfx_<group>.py`, `gfx/out/<group>/`, and scratch files in `work/gfx/`. Don't edit other tools, the build,
`gfx/texts.tsv`, `glossary.md`, docs or another group's files; don't run the build or an emulator; don't commit. If you need
a change to shared code, put a local helper in your generator and describe it in your report.

## Style
| Class | Font | Look |
|---|---|---|
| Headings, banners, name plates, result cards, menu labels | `gfxkit.SERIF` (OldStandard-Bold), 14 px and up | the original's fill, edge, glow and shadow colours |
| Blood-splatter and brush lettering (title menu) | `gfxkit.BRUSH` (CaveatBrush), as large as the splatter holds | the original's fill, edge and splatter |
| Signs, papers, notes inside scene art | whichever is nearest to the original's look | keep the object believable: same slant, ink colour, wear |

- Full words, no abbreviations, no invented text. One size for all labels of a class where they can share it. If a label
  cannot fit in full at a readable size (12 px and up), report the shortest wording that would.
- Same place and alignment as the original; the art behind the letters is inpainted (`erase`), never a flat patch.
- Long documents inside art: translate what a player can read at 1:1; lines that are only texture stay.
- Kept as they are: written spells and clues that are characters themselves (kuji-in 臨兵闘者皆陳列在前, the charms 犬 and 狐,
  the hornless 鬼), and Latin that is already there.

## Check every image (offline)
- `python -X utf8 tools/gfx.py check NAME ..` exits 0.
- `python -X utf8 tools/gfx.py show NAME .. --zoom 2 --out work/gfx/<group>_show.png` (original above English), then look at the
  picture with the Read tool: every letter readable, nothing left of the Japanese, no smudge or halo, nothing cut at an
  edge. Fix and look again until it is right. Show a few images at a time (keep the sheet under about 1500x1500).

## Report (your final message, only this)
Per group: textures done; textures not done and why; English you had to choose yourself (`name: JP -> EN`); shared-code
changes you need.
