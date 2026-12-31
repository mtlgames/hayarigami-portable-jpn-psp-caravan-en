# Hayarigami Portable: Keishichou Kaii Jiken File (PSP) English translation

Skill: translate-retro-game (Claude Code: plugin, enabled in .claude/settings.json). `python tools/skill.py` prints its folder; `python tools/skill.py X.py ...` runs one of its scripts. Read its SKILL.md before ROM, text or QA work.

## Commands (run from repo root)
- Build:    `python -X utf8 tools/build.py` -> build/hayarigami_portable_en.iso, the English image.
- Other builds: `tools/build.py --identity` (byte copy of the Japanese disc) and `--marker` (line IDs; gate `tools/marker_check.py`) overwrite that same file: run the plain Build again after either, before smoke, warp or QA.
- Check:    `python -X utf8 tools/check.py`  (every `tests/test_*.py`; the pre-commit hook runs this)
- Text:     `python -X utf8 tools/batches.py lint` (all lines) / `fix FILE.tsv --since none` (id, English). Review: `tools/review.py`. Phase-6 gate: `tools/translated.py`
- Art:      `python -X utf8 tools/gfx.py check|todo|show NAME`; generators `tools/gfx_<group>.py`. Movies: `python -X utf8 tools/movies.py build|check|preview` (8 min each, 2 encoders; output not in git)
- Smoke:    `python -X utf8 tools/smoke.py` (built ISO, cold boot to the title menu); `tools/smoke.py rom` does the original
- Emulator: `python -X utf8 tools/skill.py emu.py IMAGE --out work/qa/NAME --route-str "300 -;6 left;60 -;6 circle" --sheet` (never pipe it: the exit code is the result)
- Warp:     `python -X utf8 tools/debug/warp.py regen tools/debug/scenes.tsv --out work/states --resume --make-test-saves` (`tools/debug/warp.py run SCENE --out DIR`; `tools/debug/save.py`; `tools/debug/msgview.py`; `tools/debug/verify.py`; never ask the user to play to a scene)
- Release:  `python -X utf8 tools/release.py --version X.Y` (not written yet: phase 9; never publish without the user)
- Clean:    `python -X utf8 tools/skill.py clean.py` (published projects: lists rebuildable/downloadable files; `--yes` deletes)
- Fresh clone: `git config core.hooksPath tools/hooks`

## Paths
- Original ISO: `rom/Hayarigami_Portable_JPN_PSP-Caravan.iso` (ULJS00035, version 1.01; gitignored; SHA-1 in `rom.sha1`, checked by `tools/check_rom.py`; paths in `tools/paths.py`). Unpacked copy: `work/iso/` (`tools/skill.py iso9660.py x ISO work/iso`).
- Emulator: PPSSPP v2.0.2 in `tools/ppsspp/` for playing (`tools/skill.py fetch_emu.py ppsspp`, https://github.com/hrydgard/ppsspp/releases/download/v2.0.2/PPSSPP-v2.0.2-Windows-x64.zip; gitignored, default settings). QA runs use the shared PPSSPPHeadless fork qa-4 (`fetch_emu.py ppsspp-headless`).
- Savestates: `work/states/`. Proof shots: `work/qa/shots/`; `docs/screenshots/` holds only the 4 project-page images.
- Text: `script/`. Glossary: `glossary.md`. RE notes index: `docs/re/README.md`. Fonts and their licences: `docs/fonts.md`.

## Rulings
- Edit source files (.py .lua .asm .tbl .json) only with the file-edit tool; scripts here read and analyse, never `.replace()` and write back.
- Subagents: dispatch the agent types (translator, reviewer, visual-qa, playtester, graphics) shipped by the plugin as `translate-retro-game:<type>` (Claude Code), `.codex/agents/` (Codex) or `.opencode/agents/` (opencode), never general-purpose.
- The user's decisions, with the options and reasons: `docs/decisions.md`. Read it before asking the user anything; add each new ruling there the same session.
- Player bug reports: GitHub issues (`gh issue list --label bug`). Copy the attached save into `work/states/`, reproduce in the emulator, fix, commit with `Fixes #N`, and update `docs/status.md`.
- Cold boot stops at a "start without system data?" prompt with the cursor on No: press left, then circle (circle is OK). Start or circle alone loops there, so `emu.py --selfcheck` fails on this game; `tools/smoke.py rom` is the emulator check.
- Keep commands quick: run independent slow jobs side by side; a check script should finish in about a minute. Never overload the machine: other projects share it.

## Status
`docs/status.md`: done, next, open bugs. `docs/status.json`: each phase's check and whether it passed (rules inside); flip `passes` only after its check exits 0. Update both at the end of every session.
