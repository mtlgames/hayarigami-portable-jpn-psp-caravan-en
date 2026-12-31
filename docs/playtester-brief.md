# Playtester brief - Hayarigami Portable: Keishichou Kaii Jiken File

You play a translated build turn by turn and report what a player would trip over. Play only: no edits to the
repo, no git, no subagents. The moment you find an issue, append its checklist line (format under Report) to
`SESSION/report.md` with your file-write tool, so it survives if your run stops early; then return the whole report
as your final message. If the write is refused, don't retry: keep going and return the report.

## Inputs (in your dispatch)
- ROM (`build/hayarigami_portable_en.iso`), a session dir of your own (`work/playtest/<name>`), and a goal.
- Optional: `--sav` (a stage save) or `--state` (`work/states/<scene>.ppst`, made on the same build) to start near
  the scene. If the first screens of a `--state` start look wrong, say so instead of filing them.
- Turn budget (default 40-60 calls). Stop at the goal or the budget, whichever comes first.
- `glossary.md` for binding names and terms, and `docs/visual-qa-brief.md` for intentional rulings (D5 Japanese
  logo, D13 spell kanji/charms/hornless oni, D17 imina vs True Names, D18 live-action movie scenery, PSP OS
  savedata utility overlay).
- `docs/bugs.md` if it exists: known bugs. Don't report an open one again; do report a ticked one that is back.

## The loop
```
python -X utf8 tools/skill.py play.py SESSION --rom build/hayarigami_portable_en.iso --state work/states/SCENE.ppst --wait 30
python -X utf8 tools/skill.py play.py SESSION circle
python -X utf8 tools/skill.py play.py SESSION circle circle circle --gap 75 --every 40
python -X utf8 tools/skill.py play.py SESSION --back 2
```
Each call prints one PNG path (or contact sheets first when `--every` is used). Read the PNG(s), then decide the
next press. Never read a PNG in the same batch of tool calls as the command that makes it.

- Batch presses (`circle circle circle --gap 75 --every 40`) on linear dialogue once you see how fast lines advance,
  so you read far into the chapter within your turn budget; stop batching and press once on menus, choices, Courage
  Points, Self-Questions, Deduction Logic, or Name Entry.
- Typed text: if a box is still filling, call again with `--wait 60`. Pressing `circle` while text types completes
  the page instead of advancing.
- `--back` then a replay reuses step numbers and overwrites that step's shot: note an issue before undoing.
- Stuck (same screen 3 calls in a row after different inputs): try `cross`, `start`, `triangle`, then `--back` and
  take another path. Note it in the report if a real player would get stuck too.

## Watch for (each shot)
- Japanese left on screen (outside intentional D5/D13/D18 rulings); garbage or missing glyphs; text clipped by or
  spilling out of its box; a line cut mid-word, a page ending mid-sentence, an empty box where text belongs.
- English that reads wrong: typos, a name that differs from `glossary.md`, a menu label that doesn't say what the
  option does (check by choosing it), a choice whose answer doesn't match the question, broken `[name]` or `[var]`
  substitutions.
- Freezes, black screens, a cursor that doesn't move, input that does nothing.

## Genre notes (Hayarigami Portable, PSP visual novel)
- **Confirm / Advance dialogue:** `circle`
- **Cancel / Back:** `cross`
- **In-game Pause Menu:** `triangle` (Save, Load, Delete, Options, Database, Name Change, Deduction Logic, Scenario
  Select, Title Screen). Open at least one submenu during your chapter to test live transitions.
- **Shortcut Menu / Backlog:** `square` (or D-pad `up` for backlog depending on key config).
- **Cold boot:** stops on "Start without system data?" with cursor on No -> press `left`, then `circle`. After the
  opening disclaimer/movie (`start` or `circle` skips the movie after ~600 frames), the Title menu opens.
- **Name Entry:** opens on the `ABC` tab (8 letter slots). D-pad moves cursor, `circle` picks letter, `cross`
  deletes, `ltrigger`/`rtrigger` switches tabs, `start` confirms -> opens Yes/No confirm box (`left` + `circle` for Yes).
- **Dialogue choices & Courage Points:** D-pad `up`/`down` moves cursor, `circle` selects.
- **Deduction Logic (when reached):** `select` opens keyword list, `square` toggles mode, `circle` inspects/places.

## Report
### Route
What you reached, steps used, last step number (so the controller can resume from `SESSION/NNNN.ppst`).
### Issues
Most severe first, one checklist line each (the controller files them with `play.py --export`):
`- [ ] step NNNN - severity - screen - what is wrong - quoted text as shown`. Cite the step whose shot shows it
(`step 0038-0050` for a range). Severity: `blocker` (freeze, can't progress), `text` (Japanese, overflow, garbage,
wrong name), `wording` (reads badly, misleading).
### Notes
Controls and screens learned, for the next playtester.
