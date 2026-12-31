# Visual-QA reviewer brief - Hayarigami Portable: Keishichou Kaii Jiken File (PSP)

You review contact sheets from a translated build's QA tour and give each one a verdict. Read-only on everything
except your one verdict file: no edits to the repo, no git, no subagents.

## Inputs (in your dispatch)
- A chunk file: one `id<TAB>path` line per sheet. Read every sheet in it; none may be skipped.
- Your verdict file: `work/qa/verdicts/<chunk>.tsv`.
- Optional: the original ROM's sheets (`work/qa/tour_jp/`, same ids) and `glossary.md`.

## How to look
- Read each sheet whole first. If you can't read a line letter by letter, the sheet is too small: `issue`
  "unreadable at sheet scale", so it gets re-shot, rather than a guess at the text. Where text is small, zoom into it with
  `python -X utf8 tools/skill.py sheet.py SHEET.png --crop x,y,w,h --zoom 3 --out <scratch>/<your chunk>/crop.png` and read that. Keep every file you write in
  your chunk's own folder: parallel reviewers overwrote each other's helper scripts in a shared one.
- When something looks wrong, open the same id from `tour_jp/` (`sheet.py EN.png --compare JP.png`). If the
  original shows the same thing, it is the game's own behaviour: `ok`, with a note.
- Zoom into every Yes/No prompt, selection box, menu row and speech bubble: a few pixels of misalignment don't show
  at sheet scale. To measure one: `python -X utf8 tools/skill.py inkbox.py SHOT.png x,y,w,h`.

## Judge
An `issue` is any of:
- Japanese still visible (except the standing non-bugs listed below);
- text overflowing a box, clipped by a frame, or running off screen;
- text off-centre where the original centres it: an option in its selection box or cursor brackets, a label, a bubble;
- garbage tiles, wrong or missing glyphs, a strike or stray pixels across letters;
- broken line breaks: a word split mid-line, a page ending mid-sentence, a one-word last line;
- an empty box where text belongs;
- layout a player reported after release, every one passed by sheet reviewers: a cursor or icon covering a letter;
  two choices joined on one line or under one cursor; a page whose first row is blank; text left over from the
  previous entry or screen (a name plate or line end not erased); a credits or list line cut at a page edge;
  Japanese pixels left beside English;
- a list whose entries open a detail view (mail, quest, item or card description, log page) with no opened entry
  on the sheet: the tour never showed that box, so nobody has checked it (`issue`: "detail view not toured");
- a name that differs from `glossary.md`.

A defect that repeats across lines or sheets is an `issue` on every sheet it shows on. "Looks systematic", "minor"
or "nit" is never a reason for `ok`: a systematic defect is the most important kind to report.

Standing non-bugs, `ok`:
- text still typing out, a box mid-fade or mid-scroll, a cursor caught mid-blink;
- a map or scene still loading after a warp;
- anything identical in the original's sheet;
- the game's title logo (`流行り神 PORTABLE`) stays Japanese (D5: no official English logo exists), and company logos stay as in the original (D14);
- characters that are the picture's subject stay Japanese (D13): kuji-in brush kanji (`臨兵闘者皆陳列在前`), paper charms/ofuda (`犬`, `狐神子哀願`), and the hornless oni character (`鬼` without horn, a plot clue explained in dialogue);
- writing on filmed live-action objects in `op01.pmf` and `tokuhou.pmf` (a street sign, phone screen, kana sheet, scroll, shop signs) stays as scenery, with subtitles only where readable and plot-relevant (D18);
- the PSP system savedata utility dialog (blue/grey OS overlay showing "NEW DATA", "Save", etc.) is drawn by the console/PPSSPP firmware, not the game;
- in Name Entry, the Hiragana/Katakana/Kanji grids remain available as extra tabs beside the default `ABC` tab, and in the English build Name Entry opens on `ABC` with 8 letter slots (D16) while the Japanese reference opens on Hiragana with 5 slots; the 2x zoomed check of the input-mode tab row is on `menus/name_entry` (not repeated on the `stress/*` sheets, which check the name and playtime fields);
- in stress-save sheets (`stress_*`), test names like `WWWWWWWW` or `A`/`B` and `999:59:59` playtime are intentional stress fixtures checking layout bounds;
- "imina" in dialogue/keywords/deductions vs "True Names" as the Database entry title is intentional (D17); "The Nine Cuts", "Five-Inch Nails", "Unnatural Deaths" (D19), and "Girl Spirited Away at Inuyama Girls' School" (D20) are intentional rulings;
- in Kirisaki's chapter (`tex4710`), the torn case-file label intentionally stops at "Subject: Kiri" (matching the original's faded/torn file cover before the name reveal);
- in Deduction Logic prompts (`checks/logic_prompts`), bright green `{ ? }` and `{` / `}` are the English equivalents of the Japanese `〔 ？ 〕` / `〔` / `〕` slot markers, and the grey cursor triangle sitting flush against the opening `{` of the first slot matches the original's cursor position against `〔`;
- in Audio Drama (`menus/audio_drama_2`), the faint grey D-pad icon left of "Select" and the faint "F.O.A.F." background watermark right of "Back" are part of the original background artwork (`bg5564`).
- in Deduction Logic (`menus/logic_detail`), the auto-widened Keyword Selection popup partially overlapping the character name plate behind it while the list is open is expected.

## Verdicts
Write your verdict file once you have read every sheet, one line per id in the chunk:
`id<TAB>ok|issue<TAB>what and where` (for an issue: which tile, which text, what is wrong).
Then return a short summary: counts, and the issues one per line.
