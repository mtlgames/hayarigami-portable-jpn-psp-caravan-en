# Decisions

The user's rulings on scope, style and trade-offs, newest last. Read before asking the user anything; if a later
decision replaces one, mark the old one "replaced by D<n>" instead of deleting it. Binding term spellings live in
`glossary.md`; this file holds the why.

| # | Date | Question | Options offered | Decision and reason |
|---|---|---|---|---|
| D1 | 2026-12-30 | Honorifics and name order | keep (-san), drop; JP or Western order | Keep honorifics; Western name order (given name first). Owner's standing answer. |
| D2 | 2026-12-30 | Romanization source for names | official art, earlier patch, Hepburn | Official English names where they exist, else an earlier fan patch, else Hepburn without macrons. Owner's standing answer. |
| D3 | 2026-12-30 | Credits | stay Japanese, translate | English. Owner's standing answer. |
| D4 | 2026-12-30 | Abbreviations | engine work first (default), abbreviate | Skill default (not asked): full names and terms, engine work before shortening. |
| D5 | 2026-12-30 | Graphics text left in Japanese | none (default), list | Translate all of it (titles, menus, banners, cards); keep the original Japanese logo only if it has no official English version. Owner's standing answer. |
| D6 | 2026-12-30 | Specs and plans | need approval, pre-approved | Pre-approved: go through every checkpoint without asking. |
| D7 | 2026-12-30 | Existing saves or savestates | - | None provided; build the debug tool as usual. |
| D8 | 2026-12-30 | Review agent | claude, codex, opencode, antigravity | `codex`, through the skill's `review_agent.py` (harness setting; it wins over this file). Since 2027-01-01 the harness's setting is `claude:claude-sonnet-5-6`. |
| D9 | 2026-12-30 | Publishing | - | Push commits to `main`; never create a GitHub release or change the repo's visibility. The run ends at a built, verified release zip. |
| D10 | 2026-12-30 | Slow commands | - | Run every check as often as before, but split independent slow work and run it in parallel; measuring scripts should take about a minute unless a reliable answer needs longer. Never overload the machine or weaken a result for speed. |
| D11 | 2026-12-30 | Names and terms shared with the owner's DS patches (not asked) | translate anew, follow them | Follow them: `../hayarigami-ds-toshi-densetsu-kaii-jiken-en` (same first game, v1.1) and `../hayarigami-2-ds-toshidensetsu-kaii-jiken-en` (v1.0) are the earlier patches D2 points to. |
| D12 | 2026-12-30 | How much of the DS patch's text to reuse (not asked) | translate all of it anew, import and review | Import the English of every line the two games share (`tools/from_ds.py`), translate the rest, and review everything again (batches and two story readings by codex). Shortenings the DS screen forced are undone where the PSP has room. |
| D13 | 2026-12-30 | Characters that are the picture's subject (not asked) | redraw, keep | Kept Japanese, as in the DS patch: the kuji-in signs, the paper charms (their characters are the spell) and the character for oni drawn without its horn (a clue the script explains). Everything else is English, the Kokkuri-san board too (A to Z, 0 to 9, Yes, No). Listed as "kept:" in `gfx/texts.tsv`. |
| D14 | 2026-12-30 | Staff roll (D3) | - | Both rolls are redrawn in the movies (`tools/movie_credits.py`). Names the DS patch has are spelled as there; the other readings are best guesses from the characters, which a player may correct. Company logos stay. |
| D15 | 2026-12-30 | Titles and ranks (not asked) | - | The last chapter is "Finale"; the credits' 第三話 is "Episode 3", as the original says. Ratings are "Class S" and so on. The game's logo stays Japanese under D5: no official English one exists. |
| D16 | 2026-12-30 | English wider than its box (D4) | abbreviate, enlarge the box | Enlarge the box: phase 7 moved labels or drew them a size smaller (`tools/bootpatch.py`); `docs/boxes.tsv` has the widths. The name entry takes eight letters instead of five. |
| D21 | 2026-12-30 | Save and load notices, drawn one string a row (not asked) | patch a line splitter, reword | Reworded to one line each, the longest ones only ("Loading once before saving."). The name entry's third tab reads "ABC", not "ABC/123". |
| D17 | 2026-12-30 | 忌み名 | true name, imina | "imina" in the text, the keyword and the deductions: the story explains the word and plays it against "real name". The database entry is "True Names". |
| D18 | 2026-12-30 | Movie captions (not asked) | redraw, subtitle, leave | Captions laid over `op01` and `tokuhou` are redrawn in English. Writing on filmed objects (a sign, a phone screen, a scroll) stays and gets a subtitle where it can be read and matters; the rest of it, the kana sheet and shop signs among it, stays as scenery. Three readings are guesses from cut-off letters (op01 frames 1746, 2348, and the sign at 2841). |
| D19 | 2026-12-30 | Titles the DS patch renders loosely (not asked) | change, keep | "The Nine Cuts", "Five-Inch Nails" and "Unnatural Deaths" stay (D11): they are fair, the story uses them, and the articles explain the exact term. 検挙率 was wrong, not loose (cases solved, not arrests): "Japan's Crime Clearance Rate" in the title, its banner and the story. |
| D20 | 2026-12-30 | Newspaper headline tex3511 (not asked) | Inuyama High, the full school name | "Girl Spirited Away at Inuyama Girls' School", in the picture and in the line that reads it aloud. The Japanese picture says 高校, but the script calls the school 女学校 everywhere. |
