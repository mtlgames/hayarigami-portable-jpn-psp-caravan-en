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
| D8 | 2026-12-30 | Review agent | claude, codex, opencode, antigravity | `codex`, through the skill's `review_agent.py` (harness setting; it wins over this file). |
| D9 | 2026-12-30 | Publishing | - | Push commits to `main`; never create a GitHub release or change the repo's visibility. The run ends at a built, verified release zip. |
| D10 | 2026-12-30 | Slow commands | - | Run every check as often as before, but split independent slow work and run it in parallel; measuring scripts should take about a minute unless a reliable answer needs longer. Never overload the machine or weaken a result for speed. |
| D11 | 2026-12-30 | Names and terms shared with the owner's DS patches (not asked) | translate anew, follow them | Follow them: `../hayarigami-ds-toshi-densetsu-kaii-jiken-en` (same first game, v1.1) and `../hayarigami-2-ds-toshidensetsu-kaii-jiken-en` (v1.0) are the earlier patches D2 points to. |
