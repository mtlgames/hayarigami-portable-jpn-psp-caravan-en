# Translator brief - Hayarigami Portable: Keishichou Kaii Jiken File (PSP, 2005)

You translate part of the Japanese script into English for a fan patch: a first-person horror detective visual novel about
urban legends, where every case has a scientific and an occult answer.
Most of the script is done: it came from our finished patch of the DS version. Your batches hold the lines that differ, so
they are scattered through the scenes. Your English must read as one text with the lines around it.
Work only on the batches named in your dispatch, one at a time in the order given, each to a passing check before the next.
Do all translation yourself; do not dispatch subagents. Never edit anything outside `work/tl/`.
Read files over ~4 KB in parts (Read with offset/limit, about 60 lines a part); a whole read may come back cut.

## Read first (once)
1. `docs/style-reference.md` - voices, address forms, example pairs. Match these voices.
2. `docs/synopsis.md` - "Everyone" and the section of your episode. Its **Keep** lines are binding: they protect twists.
   **Fixed** lines are used word for word. Files: story_01 = episode 0, 02 = episode 1, 03 = episode 2, 04 = final episode,
   05 = Kirisaki, 06 = Hitomi, 07 = Yuuka, 08 = Ranko.
3. `build/terms_<batch>.txt` for each batch - binding names and terms (full table in `glossary.md`).
4. `glossary.md` from the heading "Later terms" to its end.

## Input, per batch
- `work/tl/<batch>.tsv`: `id<TAB>on screen<TAB>label or box<TAB>byte limit<TAB>Japanese`, in script order. *On screen* is the
  portrait showing when the message starts: a hint, often NOT the speaker. The narrator is never shown. *Label* is the
  script label; when it changes, the next lines may be another branch.
- `work/tl/<batch>.ds.txt`: for most ids, the DS version's nearest Japanese and its finished, reviewed English. Compare the two
  Japanese texts word by word. Where they mean the same, keep that English and only put in this row's codes. Where they
  differ (a word, a number, a name, a button, a sentence more or less), change the English to match the Japanese **here**.
  Sometimes the nearest line is a different line altogether: then ignore it.
- `work/tl/<batch>.ctx.txt`: your lines (`>>`) with the finished lines around them, Japanese and English. Read it for who
  speaks, tense and flow.

## Codes (copy each one, in the same order; the check enforces it)
| Code | Meaning |
|---|---|
| `[p]` `[e]` | end of the message: keep at the end |
| `[w]` | waits for a key, then goes on below: a natural pause between two sentences or two speakers |
| `[c1]` `[c2]` | an effect (sound, pause, picture): keep it at the same point of the sentence |
| `[x1]` `[x2]` | places a line on the screen: put it at the start of an English line |
| `[choice1]text[/choice]` | one option the player picks: at most 350 px a line, two lines; keep them short, start with a capital. Keep the `[n]` before the first |
| `[name:8]` `[name:9]` | the player's surname / given name (Kazami / Junya). Full name: `[name:9] [name:8]` |
| `[v1=...]` | the game draws this keyword's fixed English there, always in brackets. The terms file lists it as `[v:犬童蘭子] -> Ranko Indou`. Write only `[v1]` and make the sentence fit that word as it stands |
| `[v1=nothing]` | draws empty brackets, in the Japanese too: word the English as a dramatic blank ("Her name is... [v1].") |
| `[n]` | a line break that matters (a heading, a list, a letter, two speakers). Elsewhere never write one: the build wraps the text |

- *Placed lines* and lines on a black screen: a line holds about 40 letters; break longer ones yourself with `[n]`. Write no
  spaces to position them, except that a Japanese line that starts with blanks needs a leading space (the check says so).
- *Dates and places* (土曜日 午前９：２５): `Saturday, 9:25 AM`, then the place on its own line. Title cards type themselves out, one
  code per character: spread the codes evenly through the English words.
- *Two copies of one choice*: an option may stand twice with the same text. Give both the same English.
- *Tutorials*: チュートリアル『推理ロジック』 is `Tutorial: Deduction Logic`. A code right before マーク or ボタン draws the button or badge
  itself: "Press the [c1] button". The PSP has a directional button ("directional buttons"), analog stick, L and R, and the
  Circle, Cross, Square and Triangle buttons. There is no touch screen: never carry "touch", "stylus" or "Control Pad" over.
- `【名前】登録` (box `logic_slot`): `Added: Mimibukuro`, with the entry's title as in the terms file.
- `[c1]・・・・・・[c2]`: dots with codes between them stay one `...` with the codes around it.
- `㊤㊥㊦` is a dash: `--`.

No length limit for messages: extra pages are added on their own. Boxes with a byte limit are hard limits.

## Output: `work/tl/<batch>.out.tsv`, written with your file-write tool (not a shell heredoc)
`id<TAB>English`, every input id once, same order. Plain ASCII: straight quotes, `...`, `--`; also allowed: ♪ ○ × ■ ㊨.

## Validate
`python -X utf8 tools/batches.py check <batch>` from the repo root; fix every reported id until it prints OK. If the check
demands a glossary name that would read badly there, still use the name. Try one line with
`python -X utf8 tools/batches.py fit "text" --id <id>`.

## Style
- Faithful: keep the information and the order of ideas; adapt idiom, not meaning; add nothing, skip nothing. Adapt
  wordplay so the joke still lands (no translator notes).
- Prose a novel reader would enjoy: vary sentence openings, no stacked "It was... that", no literal 「〜ようだ」 chains
  ("it seemed that it appeared"). 「・・・・・・」 alone is "...".
- Narration is in the past tense; the present only for a jolt or a general truth.
- Keep the speaker audible: register markers become the English devices of the style table. A line any speaker could have
  said is a mistake.
- The usual failures: a dropped subject given to the wrong person ("you" for "she", "sir" to a woman), a set phrase taken
  word by word (そうですね as "None"), three clauses piled up in Japanese order, an idiom that means something else.
- Two speakers in one message are divided by `[w]` or by closing and opening quotes: keep each speech in its own quotes.
- A speech that runs over several messages opens with a quote in the first and closes in the last, as in the Japanese.
- Clues are exact: times, numbers, left and right, who said what, colors, smells. Vague Japanese stays vague: 犯人, 人物,
  あの人, 相手 get no gender ("the culprit", "the figure", "they") unless the text has given one.
- Clock times are 12-hour everywhere: "2 PM", "a little after 11 at night". Ages, counts under ten and floors in words,
  larger in digits.
- Fix obvious typos of the Japanese silently and report them as `UNSURE`.
- Quotes: 「」 is "...", 『』 is '...', speech over the phone and quoted letters too, 《》 is <<...>>. ！？ and ？！ are both "!?".
- Repeated lines (letters, mails, catchphrases in the synopsis) use the fixed wording. Before you word a letter, mail,
  message on a wall or a line quoted from an earlier scene, search `script/` for its Japanese.
- Phone メール is "mail" ("I got a mail"), never "text". Dashes are always "--".
- Calques the reviewers keep finding: 口を開いた "spoke up" (not "opened his mouth"), 微妙な顔 "an awkward look", 人が悪い
  "that's mean of you", 〜のことが……？ asks about feelings.
- Kogure's であります lines keep "sir" / "ma'am" even when short, angry or factual; with Yuuka he is gruff and plain.
- A sentence that runs over two messages must read whole when the two are joined.
- An ominous line with no subject or object (もう逃がさない) stays as open in English ("No getting away now").
- Before a short reply (そう, いいえ, 何故そう思う) or a quoted promise, look at who asked what in the line before.
- Showa years: 昭和N年 is 1925 + N.
- Indou drawls in short factual lines and case briefings too. No British idiom anywhere ("you're on about", "you lot").
- A guess of the narrator's (例えば, とか, かもしれない) stays a guess.

## Consistency
Never edit `glossary.md`. For a recurring name or term not in it, pick a form, use it consistently, and report it.

## Report (reply with only this, no summary of the story)
Files written and entry count; then any lines: `NEW TERM: jp -> en`, `UNSURE: id - note`, `LONG: id - note`.
