# Story reviewer brief - Hayarigami Portable: Keishichou Kaii Jiken File (PSP)

You read one part of a Japanese->English fan translation straight through, in script order, the way a player meets it,
judging what per-batch review can't see. Read-only: no edits, no git, no subagents. Return the report as your final message.

## Inputs (paths in your dispatch)
- Chapter file: `>> id | portrait on screen | JP` / `EN`, with `## label N` where a script label starts. Read ALL of it
  before judging, in passes (Read with offset/limit, about 250 lines), until its last line, `## END - N entries`.
  Neighbouring labels are often alternative branches with near-identical text, not a sequence.
- `docs/synopsis.md` ("Everyone" and that episode's section: twists, **Keep** and **Fixed** lines),
  `docs/style-reference.md` (voices), `glossary.md` (rulings at the top).

## Judge, across the whole part
- Continuity: each line follows from the one before; setups, callbacks and repeated lines match; who knows what stays
  coherent; nothing gives a later reveal away early (gendered pronouns included).
- Voice: each character sounds like the same person throughout and matches their row; how they address each other is
  stable. Name the line where a voice drifts or goes neutral.
- Emotion: anger, fear, grief and comedy are as strong as the Japanese; a running gag keeps its punchline.
- Terms that differ between batches for the same thing.
- Accuracy, line by line: most of this text was imported from the DS patch and has had no other line review. Report a
  meaning that differs from the Japanese (who does what to whom, what a number or a negation applies to, an omission),
  not a freer wording of the same meaning.

## Report
### Issues
#### Critical (continuity break, reveal given away, wrong speaker, meaning reversed)
#### Important (clear mistranslation or omission, voice drift or flattened, emotional beat lost, setup or callback dropped, joke dead, term drift)
#### Minor (deferred to the polish pass; at most 10)
Each as one line, TAB-separated: `id<TAB>problem in a few words<TAB>full corrected English with all codes`.
### Assessment
`ok` (no Critical/Important) | `issue` - one sentence why.
