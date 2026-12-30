"""Translation batches (docs/translator-brief.md): split untranslated text, check translator output, merge it back.

    python -X utf8 tools/batches.py split [--size 6000] [--files a,b]   work/tl/bNNN.tsv and build/terms_bNNN.txt for
                                                          untranslated JP (--files: only these script/ files)
    python -X utf8 tools/batches.py check [bNNN ...] [--overflow-out FILE]   a batch's output; with no batch, all
                                                          shipped English; FILE: only the lines over their box, for
                                                          a fit agent to shorten and `fix` to apply
    python -X utf8 tools/batches.py merge bNNN ... [--overwrite]   check, then write the English into script/
    python -X utf8 tools/batches.py fix FILE [--dry] [--since PAIRS]   review fixes, id<TAB>English rows from any
                                                          batches: check, then overwrite (--dry: check only); --since:
                                                          skip and list rows whose English changed after that pairs file
                                                          (default: the work/review/ one FILE is named after, as
                                                          fix_b012.tsv for b012.txt; `--since none` turns it off)
    python -X utf8 tools/batches.py lint                  whole script: check, and every JP line has English or a
                                                          script/keep_jp.txt line "id reason" (the one-command check)
    python -X utf8 tools/batches.py pairs bNNN ... --out FILE [--lang2 FIELD]   reviewer pairs file, +-2 context lines;
                                                          --lang2 also lists each entry's FIELD (the existing translation)
    python -X utf8 tools/batches.py chapters [--synopsis docs/synopsis.md] [--out work/qa/story/chapters]
                                                          one story-pass file per chapter, in story order
    python -X utf8 tools/batches.py fit "text" [--box GROUP | --id ID]   width per line against that box's limit;
                                                          --id: that entry's limit and every check, as check runs them
    python -X utf8 tools/batches.py terms                 names and term families in 2+ batches missing from glossary.md

Copied from the skill's assets/batches.py through the DS patch; the ADAPTER section is this game's. Everything here works on the translator's
form of a string (tools/tlform.py); script/*.json holds the build's codes. Identical Japanese in the same kind of box is
translated once: merge and fix copy the English to its twins.
Batch TSV: id, who is on screen (tools/stage.py), script label or box, limit, JP. Output: work/tl/bNNN.out.tsv,
id<TAB>English, every id once, same order (or bNNN.out.json, one {"id": "English"} object in the same order).
"""
import functools
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import fit as fitter
import stage
import tlform

ROOT = Path(__file__).resolve().parents[1]
TL = ROOT / "work/tl"
SCRIPT = ROOT / "script"
GLOSSARY = ROOT / "glossary.md"
MAX_ENTRIES = 170
STUB = 6  # a multi-line entry's last line shorter than this is an orphaned word
JAPANESE = re.compile(r"[぀-ヿ一-鿿]")
BLANK = " 　"

# ---- ADAPTER: this game's text format ----
TOKEN = re.compile(r"\[[^\]\n]*\]")  # control codes and placeholders; must survive translation
FREE = {"[n]"}  # layout codes the English may place freely; one ending in ":" frees every argument ("{pause:")
VARIABLE = r"\[(?:v\d|name)[^\]]*\]"  # a word the game draws
CHOICE = re.compile(r"\[choice\d+\](.*?)\[/choice\]")
PRINTF = re.compile(r"%[-+ 0#]*\d*(?:\.\d+)?[cdiouxXeEfgGs]")  # sprintf'd text: EN keeps JP's conversions in order
HONORIFICS = {"さん": "-san", "くん": "-kun", "君": "-kun", "ちゃん": "-chan", "様": "-sama"}
NEWLINE = "[n]"  # how the script writes a line break inside en
SYMBOLS = set("○×■♪㊨™")  # beside ASCII, the Japanese font's own glyphs (㊨ is drawn as a hornless 鬼)
UTF8 = {"save_utf8", "xmb_title"}  # fields the firmware draws
PADS = set()  # codes that draw a blank cell: placed freely, and count as blanks in the leading-blank check
LISTS = set()  # box groups whose line breaks separate records: EN keeps JP's line count
ONE_LINE = {"logic_topic", "logic_slot", "keyword", "occult_title", "chapter_title", "chapter_short"}

_KEY = {}  # id(entry) -> (entry, its key); ids never repeat across files in this game


@functools.cache
def keyword_words():
    """({number: Japanese}, {number: English}) of the words a [var:XXXX] draws."""
    rows = {e["id"]: e for e in json.loads((SCRIPT / "keyword.json").read_text(encoding="utf-8"))}
    ids = stage.keywords()
    return {n: rows[i]["jp"] for n, i in ids.items()}, {n: rows[i]["en"] for n, i in ids.items() if rows[i]["en"]}


def word(arg):
    """The Japanese keyword a [var:XXXX] draws. The original has empty ones: "nothing"."""
    return keyword_words()[0].get(int.from_bytes(bytes.fromhex(arg), "little"), "nothing")


def keyword_english():
    """{keyword number: English} for the width of a [var:XXXX]."""
    return keyword_words()[1]


def docs():
    """(path, doc, entries) per script/*.json. An entry shows the translator's form (tools/tlform.py); `stored` is the
    Japanese with the build's codes, `_row` the file's own row, where merge writes."""
    loaded = []
    for path in sorted(SCRIPT.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        entries = []
        for row in doc:
            if row["status"] == "data":  # not text (docs/re/script.md)
                continue
            e = {"id": row["id"], "box": row["box"], "max": row["max"] or 0, "stored": row["jp"], "_row": row}
            e["jp"] = re.sub(r"(?:\[0D\])?\[0A\]", "[n]", tlform.short(e["stored"], e["box"], word))
            e["en"] = tlform.short_en(row["en"], e["stored"])
            entries.append(e)
        loaded.append((path, doc, entries))
        for e in entries:
            _KEY[id(e)] = (e, e["id"])
    yield from loaded


def write_doc(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def needs_english(entry):
    """Only JP holding Japanese or full-width letters is untranslated: codes and blanks alone are not."""
    text = TOKEN.sub("", entry.get("jp") or "")
    return bool(JAPANESE.search(text) or re.search("[０-９Ａ-Ｚａ-ｚ]", text)) and not entry.get("en")


def group_of(entry):
    """Entries with the same value stay in one batch."""
    return entry["id"]


def entry_key(entry):
    return entry["id"]


def limit_label(entry):
    return f"{entry['max']}" if entry.get("max") else ""


def lines(en):
    """The English as the box shows it, one string per line."""
    return TOKEN.sub("", en.replace(NEWLINE, "\n")).split("\n")


def group(entry):
    """The entry's row of docs/boxes.tsv."""
    return stage.table()[entry["id"]][1]


def fitted(entry, en):
    """The stored form the build writes. Raises fitter.Fit."""
    return fitter.fit(entry["box"], group(entry), tlform.expand(en, entry["stored"]), entry["stored"],
                      keyword_english(), stage.table()[entry["id"]][0])


def width(line, entry):
    """One line's width in pixels."""
    return fitter.text_width(line, fitter.boxes().get(group(entry), (0, "A80"))[1])


def width_problems(entry, en):
    """The build's own fitter (tools/fit.py): pixels, lines, choices, letters on a page, bytes of a fixed field."""
    try:
        stored = fitted(entry, en)
    except fitter.Fit as error:
        return [str(error)]
    size = len(stored.encode("utf-8"))
    return [f"{size} bytes, the field holds {entry['max']}"] if size > (entry["max"] or 10**6) else []


CHAPTER = 26000  # Japanese characters of a story-pass file: with its English, one reviewer's reading


def story(synopsis):
    """[(chapter, [entries in story order])]: the scenario files in play order, cut where the script's label thousand
    changes (one act of the story) once a part is long enough."""
    out, files = [], {path.stem: entries for path, _, entries in docs()}
    for name, key in CHAPTERS.items():
        parts, count, act = [[]], 0, None
        for e in files[name]:
            now = e["_row"]["label"] // 1000
            if now != act and count > CHAPTER * 0.6 or count > CHAPTER * 1.6:
                parts.append([])
                count = 0
            act = now
            parts[-1].append(e)
            count += len(TOKEN.sub("", e["jp"]))
        out += [(f"{key} part {n}", part) for n, part in enumerate(parts, 1)]
    return out


def lists():
    """[(part, [entries])]: the text outside the story (menus, keywords, deductions, database), in file order. Each part
    gets a file and a verdict beside the chapters, so that every line of script/ is under the gate."""
    files = {path.stem: entries for path, _, entries in docs()}
    out = []
    for name, stems in LISTS.items():
        parts = [[]]
        for e in [e for stem in stems for e in files[stem] if e["jp"]]:
            if e["id"] in LIST_CUTS:
                parts.append([])
            parts[-1].append(e)
        out += [(f"list {name} part {n}", part) for n, part in enumerate(parts, 1)]
    return out


LISTS = {"menus": ("boot", "selecter", "sfo", "keyword"), "logic": ("logic",), "occult": ("occult",)}
# where a new part starts, a title each: fixed, so that an edit in one part leaves the verdicts of the others alone
LIST_CUTS = {"occult:00db9c", "occult:01a884", "occult:027d4c", "occult:034f84"}
CHAPTERS = {"story_00": "opening", "story_01": "ep0", "story_02": "ep1", "story_03": "ep2", "story_04": "finale",
            "story_05": "kirisaki", "story_06": "hitomi", "story_07": "yuuka", "story_08": "ranko"}


def encodable(char):
    return " " <= char <= "~" or char in SYMBOLS


def where(entry):
    """(who is on screen, script label or box): the two context columns of a batch row."""
    shown = stage.table()[entry["id"]][3]
    return "" if shown == "-" else shown, str(entry["_row"]["label"]) if entry["box"] == "msg" else group(entry)


def structure(text):
    """Codes whose order the English must keep: page and pause codes, effects, choices."""
    return [t for t in TOKEN.findall(text) if not free(t) and not re.match(r"\[(v\d|name:|/?kw)", t)]


def twin_key(e):
    """Entries with one key share a translation. Not menus: two buttons may read alike in Japanese."""
    return e["box"] if e["box"] in ONE_LINE | {"msg"} else e["id"], e["jp"]


def twins():
    out = {}
    for _, _, entries in docs():
        for e in entries:
            out.setdefault(twin_key(e), []).append(e)
    return out
# ---- end of ADAPTER ----


def kind(char):
    if "぀" <= char <= "ゟ":
        return "hiragana"
    if "゠" <= char <= "ヿ":
        return "katakana"
    if "一" <= char <= "鿿" or char == "々":
        return "kanji"
    return "other"


def has_term(jp, term):
    """term occurs as a whole kana or kanji run: ミン isn't in タイミング, くも isn't in ぼくも."""
    jp = jp.replace(" / ", "")
    for m in re.finditer(re.escape(term), jp):
        a, b = m.start(), m.end()
        if (a == 0 or kind(jp[a - 1]) != kind(term[0])) and (b == len(jp) or kind(jp[b]) != kind(term[-1])):
            return True
    return False


def glossary():
    """[(JP forms, EN forms, avoid forms)] from glossary.md's | JP | EN | max | notes | Avoid | tables. The
    "## Phrasing (from play)" table (| Avoid | Prefer | why | from |, humanqa.py rule) gives ([], [prefer], avoid):
    no JP form, so its Avoid applies to every line."""
    rows = []
    if not GLOSSARY.exists():
        return rows
    phrasing = False
    for line in GLOSSARY.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            phrasing = line.strip() == "## Phrasing (from play)"
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if phrasing:
            if line.startswith("|") and cells[0] not in ("Avoid", "") and not set(cells[0]) <= set("-: "):
                rows.append(([], [cells[1]] if len(cells) > 1 and cells[1] else [],
                             [x.strip() for x in cells[0].split("/") if x.strip()]))
            continue
        if line.startswith("|") and len(cells) >= 2 and cells[0] not in ("JP", "") and not set(cells[0]) <= set("-: "):
            # commas too: "Bran, Plann" read as one form never matched, so the Avoid check passed silently
            avoid = [x.strip() for x in re.split(r"[/,]", cells[4]) if x.strip()] if len(cells) > 4 else []
            rows.append(([x.strip() for x in cells[0].split("/")], [x.strip() for x in cells[1].split("/")], avoid))
    return rows


def style(jp, en, plain):
    """House style a pattern can see (docs/translator-brief.md)."""
    out = []
    if re.search(r"\[[wp]\](?:\[c\d+\])* (?=\S)", en) and not re.search(rf"\[[wp]\](?:\[[^\]]*\])*[{BLANK}]", jp):
        out.append("a space after [w] or [p] indents the new line")
    if "?!" in plain:
        out.append("write !?, not ?!")
    if re.search(r"(?<!-)---(?!--)", en):
        out.append("a dash is --")
    if re.search(r"[a-z][.!?]+['\"]?(?:\[c\d+\])+['\"]?[A-Z]", en):
        out.append("two sentences touch across an effect code: a space or [n] is missing")
    codes = r"(?:\[(?![nwp]\])[^\]]*\])*"
    if (re.search(f"[」』》]{codes}\\[n\\]{codes}[「『《]", jp) and
            re.search(f"(?:\"|>>){codes} {codes}(?:\"|<<)(?=[A-Z.<])", en)):
        out.append("two speakers share a line: [n] between them, like the Japanese")
    return out


def problems(entry, en, terms):
    """Every rule, on one line of English."""
    jp = entry["jp"]
    if not en.strip():
        return ["empty English"] if TOKEN.sub("", jp).strip(BLANK) else []  # blank padding stays blank
    out = []
    plain = TOKEN.sub("", en)
    if JAPANESE.search(plain):
        out.append("Japanese left in the English")
    if bad := sorted({c for c in plain if not encodable(c) and c != "\n" and not JAPANESE.match(c)}):
        out.append(f"unencodable characters {bad}")
    padded = [TOKEN.sub(lambda m: " " if m[0] in PADS else m[0], t) for t in (jp, en)]
    # PADS count only as leading: a centring pad code; trailing pads of a fixed-width field are the build's job
    for side, cut, (j, e) in (("leading", str.lstrip, padded), ("trailing", str.rstrip, (jp, en))):
        if cut(j, BLANK) != j and cut(e, BLANK) == e:  # a pad the layout needs was lost; an added one centres
            out.append(f"{side} blank differs from the JP")
    if re.search(r"\\u[0-9a-fA-F]{4}", en) or "\t" in en:
        out.append("escape sequence or tab in the English")
    # beet: descs padded with spaces to a measured wrap of 36 split words in a box that wraps at 38
    if re.search(r" {3,}", plain.strip(BLANK)) and not re.search(f"[{BLANK}]{{2,}}", jp):
        out.append("run of spaces inside the English (padding to force a wrap? use the line-break code)")
    want = Counter(t.lower() for t in TOKEN.findall(jp) if not free(t))  # [color 0f] == [color 0F]
    have = Counter(t.lower() for t in TOKEN.findall(en) if not free(t))
    want, have = (Counter({re.sub(r"(\[v\d+)=.*", r"\1]", k): n for k, n in c.items()}) for c in (want, have))
    if want != have:
        out.append(f"control codes differ: JP {dict(want - have)} missing, EN {dict(have - want)} extra")
    elif structure(jp) != structure(en):
        out.append(f"codes out of order: JP {structure(jp)} EN {structure(en)}")
    if re.search(r"\[kw:\d+\][^\[]*\[(?!/kw\])", en):
        out.append("a code inside [kw:N]...[/kw]")
    if re.search(r"\[name:8\]\s*\[name:9\]", en):
        out.append("name order: write [name:9] [name:8]")
    out += style(jp, en, plain)
    copies = {}  # the game shows one of two copies of a conditional choice: same Japanese, same English
    for a, b in zip(CHOICE.findall(jp), CHOICE.findall(en)):
        first = copies.setdefault(TOKEN.sub("", a), TOKEN.sub("", b))
        if first != TOKEN.sub("", b):
            out.append(f"two copies of one choice differ: {first!r}")
    # only where the JP has conversions: elsewhere an English "100%" is plain text (guardian, printed by shot)
    if (fmt := [c[-1] for c in PRINTF.findall(jp)]) and fmt != [c[-1] for c in PRINTF.findall(en)]:
        out.append(f"printf conversions differ: JP {fmt} EN {[c[-1] for c in PRINTF.findall(en)]}")
    if re.search(VARIABLE + r"(st|nd|rd|th)\b", en):
        out.append('ordinal suffix after a variable (write "No. [var]")')
    jp_plain = TOKEN.sub("", jp)
    en_terms = re.sub(r"\[[cx]\d+\]", "", en)  # effects may stand inside a word: title cards type themselves out
    en_terms = TOKEN.sub(lambda m: " " if free(m[0]) else m[0], en_terms).replace(NEWLINE, " ")
    en_terms = " ".join(en_terms.split()).lower()
    for jps, ens, avoid in terms:
        hit = any(has_term(jp_plain, j) for j in jps)
        if hit and not any(" ".join(e.split()).lower() in en_terms for e in ens):
            out.append(f"glossary: {jps[0]} -> {ens[0]}")
        # only where the JP names the term: "Gang" the English word is no misspelt Gangr (gloria-union-en)
        if not jps:  # a Phrasing rule from play: any case, phrases that start or end in punctuation too
            out += [f"phrasing Avoid: {a}" + (f" (prefer {ens[0]})" if ens else "") for a in avoid
                    if re.search(rf"(?<!\w){re.escape(a)}(?!\w)", en, re.I)]
            continue
        out += [f"glossary Avoid: {a}" for a in avoid if (hit or not any(jps)) and re.search(rf"\b{re.escape(a)}\b", en)]
    # only right after a glossary name: お疲れさん, みなさん, 許さん are no honorifics (52 false hits on guardian);
    # a glossary row for name + honorific (a title: 海賊王様 | Pirate King) rules that pair itself
    names = [j for jps, _, _ in terms for j in jps]
    for jp_form, en_form in HONORIFICS.items():
        if any(n + jp_form in jp_plain and n + jp_form not in names for n in names) and en_form.lower() not in en.lower():
            out.append(f"honorific {jp_form} needs {en_form}")
    if entry.get("box") in LISTS and len(lines(en)) != len(lines(jp)):  # a reflow joined records: blank rows in game
        out.append(f"list has {len(lines(en))} lines, JP {len(lines(jp))}")
        return out + width_problems(entry, en)
    return out + width_problems(entry, en) + stub(en, jp)


def free(token):
    return token == NEWLINE or token in FREE or token in PADS or any(f.endswith(":") and token.startswith(f) for f in FREE)


def stub(en, jp=""):
    """An orphaned last word of a wrapped paragraph ("vũ / trụ."). Not one: a line holding a variable (it draws a
    name or number), punctuation only ("...."), a line after a finished sentence, one not starting lowercase (a cry
    "Huh?", a name, a line under a speaker label), or a fixed layout whose JP last line is as short ("Attack / up")."""
    shown = [line.strip() for line in lines(re.sub(VARIABLE, "\0", en)) if line.strip()]
    if len(shown) < 2 or len(shown[-1]) >= STUB:
        return []
    jp_shown = [line.strip(BLANK) for line in lines(jp) if line.strip(BLANK)]
    if len(jp_shown) > 1 and len(jp_shown[-1]) <= STUB:
        return []
    last, prev = shown[-1], shown[-2]
    if "\0" in last or not re.search(r"\w", last) or prev[-1] in ".!?…‼:" or not last[0].islower():
        return []
    return [f"stub last line {last!r}"]


def index():
    result = {}
    for _, _, entries in docs():
        for e in entries:
            key = entry_key(e)
            if key in result:
                raise ValueError(f"duplicate batch key {key!r}: repeated within one file: supply a unique addr or adapt entry_key")
            result[key] = e
    return result


def read_tsv(path):
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def existing():
    return sorted(TL.glob("b[0-9][0-9][0-9].tsv"))


def split(size, files=None):
    """Numbers on from the last batch and leaves out ids already batched, so a repeat run can't duplicate work.
    files: only these script/ stems. A string whose twin is batched or translated is left to merge."""
    index()  # reject ambiguous ids before writing any batches
    TL.mkdir(parents=True, exist_ok=True)
    (ROOT / "build").mkdir(exist_ok=True)
    taken = {r[0] for p in existing() for r in read_tsv(p)}
    n = max((int(p.stem[1:]) for p in existing()), default=0)
    groups, stems = {}, {}
    have = {pair for pair, es in twins().items() if any(e["en"] or entry_key(e) in taken for e in es)}
    for path, _, entries in docs():
        if files and path.stem not in files:
            continue
        for e in entries:
            if needs_english(e) and entry_key(e) not in taken and twin_key(e) not in have:
                have.add(twin_key(e))
                groups.setdefault(group_of(e), []).append(e)
                stems[group_of(e)] = path.stem
    batches, cur, chars, before = [], [], 0, None
    for key, group in groups.items():
        c = sum(len(TOKEN.sub("", e["jp"])) for e in group)
        stem, before = before, stems[key]
        if cur and (chars + c > size or len(cur) + len(group) > MAX_ENTRIES or stem != before):
            batches.append(cur)
            cur, chars = [], 0
        cur += group
        chars += c
    if cur:
        batches.append(cur)
    terms = glossary()
    words = {e["jp"]: e["en"] for _, _, entries in docs() for e in entries if e["box"] == "keyword"}
    for batch in batches:
        n += 1
        name = f"b{n:03d}"
        path = TL / f"{name}.tsv"
        if path.exists():
            sys.exit(f"{path} already exists")
        rows = [f"{entry_key(e)}\t{'\t'.join(where(e))}\t{limit_label(e)}\t{e['jp']}" for e in batch]
        path.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
        jps = " ".join(TOKEN.sub("", e["jp"]) for e in batch)
        used = [(j, ens[0]) for jpl, ens, _ in terms for j in jpl if has_term(jps, j)]
        # the user's phrasing rulings (glossary Phrasing table): every batch, checked by check
        never = [f"never write\t{a}" + (f"  (write: {ens[0]})" if ens else "") for jpl, ens, av in terms if not jpl
                 for a in av]
        drawn = sorted({w for e in batch for w in re.findall(r"\[v\d+=([^\]]*)\]", e["jp"])})
        used += [(f"[v:{w}]", words.get(w) or "(not translated yet)") for w in drawn]
        near = {r[0]: r[1:] for r in read_tsv(TL / "ds_near.tsv")} if (TL / "ds_near.tsv").exists() else {}
        (TL / f"{name}.ds.txt").write_text(  # the DS patch's wording of nearly the same line (tools/from_ds.py)
            "".join(f"{entry_key(e)}\n  here: {e['jp']}\n  DS:   {near[e['id']][0]}\n  EN:   {near[e['id']][1]}\n"
                    for e in batch if e["id"] in near) + "## END\n", encoding="utf-8", newline="\n")
        (ROOT / f"build/terms_{name}.txt").write_text("".join(f"{j}\t{e}\n" for j, e in used)
                                                      + "".join(f"{x}\n" for x in never)
                                                      or "(no glossary terms in this batch)\n", encoding="utf-8", newline="\n")
    print(f"{len(batches)} new batches in {TL}, {len(taken)} ids already batched")


def read_out(batch):
    """[(id, English)] from bNNN.out.tsv, else bNNN.out.json ({"id": "English"}); [] when neither exists."""
    tsv, js = TL / f"{batch}.out.tsv", TL / f"{batch}.out.json"
    if tsv.exists():
        return [(r[0], "\t".join(r[1:])) for r in read_tsv(tsv)]
    if not js.exists():
        return []
    rows = list(json.loads(js.read_text(encoding="utf-8")).items())
    if bad := [k for k, v in rows if not isinstance(v, str)]:
        sys.exit(f"{js}: values must be strings: {bad[:8]}")
    return rows


def check_batch(batch, entries, terms):
    want = [r[0] for r in read_tsv(TL / f"{batch}.tsv")]
    rows = read_out(batch)
    bad = []
    if [r[0] for r in rows] != want:
        got = [r[0] for r in rows]
        dup = sorted(i for i, c in Counter(got).items() if c > 1)
        bad.append(f"ids differ: missing {sorted(set(want) - set(got))[:8]} extra {sorted(set(got) - set(want))[:8]} "
                   f"duplicate {dup[:8]} (order must match too)")
    for eid, en in rows:
        if eid in entries:
            bad += [f"{eid}: {p}: {en!r}" for p in problems(entries[eid], en, terms)]
    return bad, dict(rows)


def merge(new, overwrite):
    """Refuses to replace different English unless told to, before anything is written."""
    if not overwrite:
        for _, _, entries in docs():
            for e in entries:
                if entry_key(e) in new and e.get("en") and e["en"] != new[entry_key(e)]:
                    sys.exit(f"{e['id']} would lose {e['en']!r}: pass --overwrite if that is meant")
    new = dict(new)
    for group in twins().values():  # a twin with no English, or the English being replaced, follows
        for e in [e for e in group if entry_key(e) in new]:
            for t in group:
                if t["en"] in ("", e["en"]):
                    new.setdefault(entry_key(t), new[entry_key(e)])
    changed = 0
    for path, doc, entries in docs():
        touched = False
        for e in entries:
            if entry_key(e) in new and e.get("en") != new[entry_key(e)]:
                e["_row"]["en"] = tlform.expand(new[entry_key(e)], e["stored"])
                e["_row"]["status"] = "translated"
                touched = True
                changed += 1
        if touched:
            write_doc(path, doc)
    print(f"merged: {changed} entries changed")


def check_all(entries, terms, strict):
    """All shipped English; strict (lint) also fails JP with no English unless script/keep_jp.txt lists it."""
    bad = [f"{i}: {p}: {e['en']!r}" for i, e in entries.items() if e.get("en") for p in problems(e, e["en"], terms)]
    if strict:
        path = SCRIPT / "keep_jp.txt"
        rows = [line.split(None, 1) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
        keep = {r[0] for r in rows if r and not r[0].startswith("#")}
        bad += [f"keep_jp.txt: {r[0]}: no reason" for r in rows if len(r) == 1 and not r[0].startswith("#")]
        bad += [f"{i}: no English (if meant, add `{i} <reason>` to script/keep_jp.txt)" for i, e in entries.items()
                if needs_english(e) and i not in keep and e["id"] not in keep]
    print(f"{len(entries)} entries, {len(bad)} problems")
    print("\n".join(bad[:200]))
    return 1 if bad else 0


def overflow(path, rows, entries):
    """id, limit, problem, JP, English for each line over its box: the fit agent's whole input, nothing that fits."""
    out = [f"{i}\t{limit_label(entries[i])}\t{'; '.join(w)}\t{entries[i]['jp']}\t{en}" for i, en in rows
           if i in entries and en and (w := width_problems(entries[i], en))]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(r + "\n" for r in out), encoding="utf-8", newline="\n")
    print(f"{len(out)} lines over their box to {path}")


def digest(en):
    return hashlib.sha1(en.encode("utf-8")).hexdigest()[:10]


def stale(rows, since):
    """Rows whose English changed after the pairs file `since` was written (script first, else the batch output it
    showed), and the fresh rest; a row the pairs file didn't cover counts as fresh."""
    seen = dict(r[:2] for r in read_tsv(ROOT / f"{since}.hashes"))
    now = {k: v for p in existing() for k, v in read_out(p.stem)}
    now.update((k, e["en"]) for k, e in index().items() if e.get("en"))
    old = [r for r in rows if r[0] in seen and now.get(r[0], "") != r[1] and digest(now.get(r[0], "")) != seen[r[0]]]
    return old, [r for r in rows if r not in old]


def reviewed(name):
    """The pairs file a fix file's name points to (fix_b012.tsv -> work/review/b012.txt), or None: story, polish and
    term fixes come from no pairs file and are never held back."""
    stems = [p.name[:-len(".txt.hashes")] for p in (ROOT / "work/review").glob("*.txt.hashes")]
    hits = [s for s in stems if re.search(rf"(?<![A-Za-z0-9]){re.escape(s)}(?![A-Za-z0-9-])", Path(name).stem)]
    return f"work/review/{max(hits, key=len)}.txt" if hits else None


def pairs(names, out, lang2=None):
    """Reviewer pairs file: `>> id | JP` / EN for each batch entry, neighbours within 2 lines as context."""
    want, new = set(), {}
    for b in names:
        want |= {r[0] for r in read_tsv(TL / f"{b}.tsv")}
        new.update(read_out(b))
    text, entries_by_key = [], {}
    for path, _, entries in docs():
        keys = [entry_key(e) for e in entries]
        entries_by_key.update((k, e.get("en", "")) for k, e in zip(keys, entries))
        show = sorted({j for n, k in enumerate(keys) if k in want for j in range(max(0, n - 2), min(len(keys), n + 3))})
        if show:
            text.append(f"## {path.relative_to(SCRIPT).as_posix()}")
        for j, n in enumerate(show):
            if j and n != show[j - 1] + 1:
                text.append("   ...")
            e, k = entries[n], keys[n]
            text.append(f"{'>>' if k in want else '  '} {k} | {where(e)[0]} | {e['jp']}")
            text.append(f"   {new.get(k, e.get('en', ''))}")
            if lang2:
                text.append(f"   [{lang2}] {e.get(lang2, '')}")
    text.append(f"## END - {len(want)} entries")  # reviewers stop after one Read pass; this tells them they did
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    # the English each reviewed line had, so `fix --since` won't put a fix over a line edited after the review
    shown = {k: new.get(k, entries_by_key.get(k, "")) for k in want}
    (out.parent / f"{out.name}.hashes").write_text("".join(f"{k}\t{digest(v)}\n" for k, v in sorted(shown.items())),
                                                   encoding="utf-8", newline="\n")
    print(f"{len(want)} entries to {out}")
    return 0


def chapters(synopsis, out):
    """One file per chapter for the story pass, `>> id | speaker | JP` / EN in story order (story() maps them)."""
    out.mkdir(parents=True, exist_ok=True)
    placed, written = set(), set()
    for n, (name, entries) in enumerate(story(synopsis) + lists(), 1):
        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "chapter"
        path = out / f"{n:02d}_{slug}.txt"
        rows, before = [], None
        for e in entries:
            shown, label = where(e)
            shown = shown if e["box"] == "msg" else label
            head = f"## label {label}\n" if e["box"] == "msg" and label != before else ""
            before = label if e["box"] == "msg" else before
            rows.append(f"{head}>> {entry_key(e)} | {shown} | {e['jp']}\n   {e['en']}\n")
        path.write_text("".join(rows) + f"## END - {len(rows)} entries\n", encoding="utf-8", newline="\n")
        placed |= {entry_key(e) for e in entries}
        written.add(path.name)
    lost = [k for k, e in index().items() if e.get("jp") and k not in placed]
    stray = sorted(p.name for p in out.glob("*.txt") if p.name not in written)
    print(f"{len(written)} chapters in {out}")
    if stray:
        print(f"warning: old chapter files not written this run: {stray[:8]}")
    if lost:
        print(f"{len(lost)} entries in no chapter (add `scripts:` globs to {synopsis}): {lost[:8]}")
    return 1 if lost or not written else 0


def fit(text, box=None, key=None):
    """Dry run for translators: width per line against the limit of an entry in that box; with key, that entry's
    own limit and every check problems() runs (codes, glossary, stub against its JP), as check would see it."""
    entry = index().get(key) if key else next((e for e in index().values() if e.get("box") == box), None) if box else {}
    if entry is None:
        sys.exit(f"no entry {key!r}" if key else f"no entry has box {box!r}")
    try:
        shown = fitted(entry, text)
    except fitter.Fit:
        shown = text
    for line in re.split(r"\[(?:n|np|w|p|e)\]", shown):
        line = TOKEN.sub("", line)
        print(f"{width(line, entry):5}  {line}")
    bad = problems(entry, text, glossary()) if key else width_problems(entry, text) + stub(text)
    print(f"limit {entry.get('max') or 'none'}: " + ("; ".join(bad) or "OK"))
    return 1 if bad else 0


def terms():
    """Katakana runs, 『』/「」 names and 弱/中/強, 小/中/大 families in 2+ batches that glossary.md lacks."""
    known = {j for jps, _, _ in glossary() for j in jps}
    seen, tiers = {}, {}
    for p in existing():
        jp = "\n".join(r[-1] for r in read_tsv(p))
        found = {t.strip("・") for t in re.findall(r"[ァ-ヺ][ァ-ヺー・]{2,}", jp)}
        found |= {a or b for a, b in re.findall(r"『([^』\n]{1,12})』|「([^」。、！？…\n]{1,12})」", jp)}
        for t in found - known:
            seen.setdefault(t, set()).add(p.stem)
        for stem, tier in re.findall(r"([ァ-ヺー]{2,}|[一-鿿]{2,})([弱中強小大])", jp):
            tiers.setdefault(stem, {}).setdefault(tier, set()).add(p.stem)
    for stem, by in tiers.items():
        for family in ("弱中強", "小中大"):
            got = [t for t in family if t in by]
            if len(got) > 1 and not any(stem in j for j in known):
                seen[f"{stem}{'/'.join(got)}"] = set().union(*(by[t] for t in got))
    rows = sorted(((len(b), t, sorted(b)) for t, b in seen.items() if len(b) > 1), key=lambda r: (-r[0], r[1]))
    for n, t, b in rows:
        print(f"{t}\t{n} batches\t{' '.join(b[:6])}")
    print(f"{len(rows)} terms in 2+ batches missing from {GLOSSARY.name}")
    return 0


def opt(args, flag, default=None):
    """The value after flag; both leave args."""
    if flag not in args:
        return default
    i = args.index(flag)
    value = args[i + 1]
    del args[i:i + 2]
    return value


def main(argv):
    if "-h" in argv or "--help" in argv:  # also `batches.py split --help`: never run a subcommand by accident
        print(__doc__)
        return 0
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], list(argv[1:])
    if cmd == "split":
        only = opt(args, "--files")
        return split(int(opt(args, "--size", "6000")), only.split(",") if only else None)
    if cmd == "terms":
        return terms()
    if cmd == "fit":
        box, key = opt(args, "--box"), opt(args, "--id")
        return fit(" ".join(args), box, key)
    if cmd == "chapters":
        return chapters(ROOT / opt(args, "--synopsis", "docs/synopsis.md"), ROOT / opt(args, "--out", "work/qa/story/chapters"))
    if cmd == "pairs":
        out, lang2 = opt(args, "--out"), opt(args, "--lang2")
        if not out or not args:
            sys.exit(__doc__)
        return pairs(args, ROOT / out, lang2)
    if cmd == "fix":  # a reviewer's corrections across batches: merge takes only whole batches
        dry, since = "--dry" in args, opt(args, "--since")
        names = [a for a in args if a != "--dry"]
        if len(names) != 1:
            sys.exit(__doc__)
        rows = [(r[0], "\t".join(r[1:])) for r in read_tsv(ROOT / names[0])]
        since = since or reviewed(names[0])
        if since and since != "none":
            old, rows = stale(rows, since)
            if old:
                print(f"{len(old)} rows skipped, English changed since {since} was reviewed (review them again; "
                      "--since none writes them anyway):")
                print("\n".join(f"  {i}" for i, _ in old))
        entries, terms_ = index(), glossary()
        bad = [f"{i}: {p}: {en!r}" for i, en in rows
               for p in (problems(entries[i], en, terms_) if i in entries else ["unknown id"])]
        print(f"{names[0]}: " + ("OK" if not bad else f"{len(bad)} problems"))
        for line in bad:
            print("  " + line)
        if not bad and not dry:
            merge(dict(rows), True)
        return 1 if bad else 0
    overwrite = "--overwrite" in args
    over = opt(args, "--overflow-out")
    names = [a for a in args if a != "--overwrite"]
    entries, terms_ = index(), glossary()
    if over:
        overflow(ROOT / over, [r for b in names for r in read_out(b)] if names else
                 [(i, e.get("en", "")) for i, e in entries.items()], entries)
    if cmd == "lint" or cmd == "check" and not names:
        return check_all(entries, terms_, cmd == "lint")
    if cmd not in ("check", "merge") or not names:
        sys.exit(__doc__)
    failed, passed = 0, {}
    for batch in names:
        bad, rows = check_batch(batch, entries, terms_)
        failed += bool(bad)
        print(f"{batch}: " + ("OK" if not bad else f"{len(bad)} problems"))
        for line in bad:
            print("  " + line)
        if not bad:
            passed.update(rows)
    if cmd == "merge" and passed:  # one write for all of them: each write rereads the whole script
        merge(passed, overwrite)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
