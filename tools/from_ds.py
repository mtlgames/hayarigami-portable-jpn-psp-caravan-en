"""Translation memory from the owner's DS patch of the same game (docs/decisions.md D11).

    python -X utf8 tools/from_ds.py [--ds ../hayarigami-ds-toshi-densetsu-kaii-jiken-en]

Reads script/*.json here and script/*.tsv there. Rows are paired in story order on their Japanese without codes,
ruby, breaks and width differences, then by the same Japanese anywhere. English is carried over in the translator's
form (tools/tlform.py), so its codes become the PSP's. Writes
    work/tl/ds.tsv      id<TAB>English, rows whose codes line up: `batches.py fix work/tl/ds.tsv --since none`
    work/tl/ds_near.tsv id<TAB>DS Japanese<TAB>DS English, rows with only a near match or other codes: shown to the
                        translators as a suggestion
Never writes in the DS repo."""
import argparse
import csv
import difflib
import re
import unicodedata
from collections import Counter
from pathlib import Path

import batches
import tlform
from paths import ROOT

FILES = {"story_00": "opening", "story_01": "episode0", "story_02": "episode1", "story_03": "episode2",
         "story_04": "episode3", "story_05": "kirisaki", "story_06": "hitomi", "story_07": "yuka",
         "story_08": "ranko", "logic": "logic", "occult": "occult", "keyword": "keyword", "selecter": "selecter",
         "boot": "arm9"}
NEAR = 0.72  # difflib ratio of a suggestion
TOKEN = re.compile(r"\[[^\]\n]*\]")
BARS = str.maketrans("㊤㊥㊦―─—", "ーーーーーー")


def norm(jp):
    """The words alone."""
    text = unicodedata.normalize("NFKC", TOKEN.sub("", tlform.clean(jp)).translate(BARS))
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[・.…]{2,}", "…", text)
    return re.sub(r"ー{2,}", "ー", text)


def aliases(text):
    return [re.sub(r"=.*", "]", t) for t in TOKEN.findall(text) if t != "[n]"]


def carry(psp, ds):
    """DS English in the PSP row's codes, or None when the two rows' codes do not line up."""
    box = "msg" if psp["box"] == "msg" else psp["box"]
    mine = aliases(tlform.short(psp["jp"], box))
    theirs = aliases(tlform.short(ds["jp"], box))
    english = tlform.short_en(ds["en"], ds["jp"])
    if box == "logic_topic":  # two lines on the DS, one here
        english = english.replace("#", " ")
    if mine != theirs or Counter(aliases(english)) != Counter(theirs):
        return None
    # the kinds agree; a code whose command differs would still be a different effect
    ops = [[re.findall(r"\[(\w+(?::[0-9a-f]{4})?)", s) for _, s in tlform.aliases(e["jp"])] for e in (psp, ds)]
    return english if [len(x) for x in ops[0]] == [len(x) for x in ops[1]] or ops[0] == ops[1] else None


def pair(mine, theirs):
    """{index here: (index there, ratio)} in order, then by Japanese alone."""
    a, b = [norm(e["jp"]) for e in mine], [norm(e["jp"]) for e in theirs]
    out = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.update({i: (j, 1.0) for i, j in zip(range(i1, i2), range(j1, j2))})
        elif tag == "replace":
            for i in range(i1, i2):
                near = [(difflib.SequenceMatcher(None, a[i], b[j], autojunk=False).ratio(), -abs((i - i1) - (j - j1)), j)
                        for j in range(j1, min(j2, j1 + 60)) if a[i]]
                if near and max(near)[0] >= NEAR:
                    out[i] = (max(near)[2], max(near)[0])
    first = {}
    for j, text in enumerate(b):
        first.setdefault(text, j)
    for i, text in enumerate(a):
        if text and text in first and out.get(i, (0, 0))[1] < 1:
            out[i] = (first[text], 1.0)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ds", type=Path, default=ROOT.parent / "hayarigami-ds-toshi-densetsu-kaii-jiken-en")
    args = ap.parse_args()
    import json
    exact, near, total = [], [], Counter()
    for name, other in FILES.items():
        rows = [e for e in json.loads((ROOT / f"script/{name}.json").read_text(encoding="utf-8"))
                if e["status"] != "data"]
        with open(args.ds / f"script/{other}.tsv", encoding="utf-8", newline="") as f:
            ds = [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["en"]]
        found, count = pair(rows, ds), Counter()
        for i, e in enumerate(rows):
            j, ratio = found.get(i, (None, 0))
            english = carry(e, ds[j]) if ratio == 1 else None
            if english is not None:
                exact.append((e["id"], english))
                count["exact"] += 1
            elif j is not None:
                near.append((e["id"], tlform.short(ds[j]["jp"], e["box"]), tlform.short_en(ds[j]["en"], ds[j]["jp"])))
                count["codes" if ratio == 1 else "near"] += 1
            else:
                count["none"] += 1
        total += count
        print(f"{name:9} {len(rows):5} rows  " + "  ".join(f"{k} {count[k]}" for k in ("exact", "codes", "near", "none")))
    print("total     ", dict(total))
    # what the checks refuse here (a box of another size, a glossary row) is a suggestion too
    index, terms = batches.index(), batches.glossary()
    refused = {i: p for i, en in exact if (p := batches.problems(index[i], en, terms))}
    near += [(i, index[i]["jp"], en) for i, en in exact if i in refused]
    exact = [r for r in exact if r[0] not in refused]
    for i, p in refused.items():
        print(f"  refused {i}: {'; '.join(p)}")
    print(f"{len(exact)} rows to import, {len(near)} suggestions")
    out = ROOT / "work/tl"
    out.mkdir(parents=True, exist_ok=True)
    for path, table in ((out / "ds.tsv", exact), (out / "ds_near.tsv", near)):
        path.write_text("".join("\t".join(r) + "\n" for r in table), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
