"""Map script IDs to measured PSP windows and check the Latin advances in pixels."""
from collections import Counter

from insert import advances
from paths import ROOT
from textcodec import TOKEN

BOXES = ROOT / "docs/boxes.tsv"

# Firmware owns these labels. They do not pass through either game font.
EXTERNAL = {"save_utf8", "xmb_title"}


def group(e):
    if e.box == "msg":
        if "[c:00cd:ffff]" in e.jp and e.jp.count("[n]") > 3:
            return "diary"
        if "[c:00d2:" in e.jp or "[c:00d4:" in e.jp:
            return "positioned"
    if e.box == "dialog" and e.pos <= 0x68a28:
        return "answer"
    if e.box == "shortcut" and e.pos>=0x690bc:
        return "key_config"
    if e.box == "name_menu":
        if e.pos in (0x68d78, 0x68d8c):
            return "name_default"
        if e.pos in (0x68d54, 0x69858, 0x69870):
            return "name_confirm"
        if 0x697f0 <= e.pos <= 0x69808:
            return "name_tab"
        if e.pos in (0x68d6c, 0x68d80):
            return "name_prompt"
    if e.box == "database" and e.pos in (0x697e0, 0x697e8):  # Unknown, Not Found: stand where an entry's title does
        return "occult_title"
    if e.box == "logic_menu":
        if e.pos in (0x698e8,0x69900,0x69934,0x69964,0x6997c):
            return "logic_mode"
    if e.box == "save":
        if e.pos in (0x6a6f8,0x6a6fc,0x6a704,0x6a714,0x6a718,0x6a7a4,0x6a7b8,0x6a7cc):
            return "save_stat"
        if e.pos in (0x6ab90,0x6ad94,0x6adac,0x6adc8,0x6ae08,0x6ae54,0x6ae6c,0x6aa58):
            return "save_question"
    return e.box


def layouts():
    boxes = {}
    for line in BOXES.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, mode, px, shot, note = line.split("\t")
        face, rows, _ = note.split(" ",2)
        if mode != "px" or name in boxes or not int(px)>0:
            raise ValueError(line)
        boxes[name] = (int(px), face, int(rows), shot)
    return boxes


def parts(e, text):
    """Yield each destination. Movement and page commands do not print glyphs."""
    kind = group(e)
    if e.box in ("msg","logic_prompt"):
        chunks = {"main":[], "choices":[]}
        dest = "main"
        for i, token in enumerate(TOKEN.split(text)):
            if not i%2:
                chunks[dest].append(token.replace("[5B]","[").replace("[5D]","]"))
            elif token.startswith("choice:"):
                dest = "choices"
            elif token == "/choice":
                chunks[dest].append("\n")
                dest = "main"
            elif token in ("n","w","p","e"):
                chunks[dest].append("\n")
            elif token.startswith("name:"):
                chunks[dest].append("WWWWW")
            elif token.startswith("var:"):
                chunks[dest].append("WWWW")
        yield kind, "".join(chunks["main"]).strip("\n")
        if chunks["choices"]:
            yield "choice", "".join(chunks["choices"]).strip("\n")
    else:
        yield kind, text.replace("[n]","\n").replace("[0D]","").replace("[0A]","\n").replace("\r","")


def export(banks, texts, files, dest):
    boxes = layouts()
    widths = {f:advances(files, f[0], int(f[1:])) for _,f,_,_ in boxes.values()}
    counts = Counter()
    errors = []
    metadata = []
    with dest.open("w",encoding="utf-8",newline="\n") as out:
        for bank in banks:
            for e in bank.entries:
                if e.data:
                    if e.id in texts:
                        raise ValueError(f"marked data: {e.id}")
                    continue
                text = texts[e.id]
                if e.box in EXTERNAL:
                    metadata.append((e.id, e.box, str(e.limit or e.end-e.start), text))
                    continue
                jp = dict(parts(e,e.jp))
                en = dict(parts(e,text))
                if jp.keys() != en.keys():
                    raise ValueError(f"lost destination in {e.id}")
                if e.box=="msg":
                    for page in text.replace("[e]", "[p]").split("[p]"):
                        shown = sum(len(s.replace("\n","")) for _,s in parts(e,page))
                        if shown>280:
                            errors.append(f"{e.id} page has {shown} glyphs, maximum 280")
                for index, (name, body) in enumerate(en.items()):
                    budget, font, rows, _ = boxes[name]
                    counts[name] += 1
                    key = e.id if not index else e.id+f"#{index+1}"
                    values = [key,name,jp[name],body]
                    print(*(v.replace("\n",r"\n") for v in values),sep="\t",file=out)
                    lines = body.split("\n")
                    if e.box=="occult_body" and len(lines)!=len(jp[name].split("\n")):
                        errors.append(f"{key} changed page length")
                    if rows and len(lines)>rows and e.box not in ("msg","logic_prompt"):
                        errors.append(f"{key} {name} {len(lines)} rows > {rows}")
                    for line in lines:
                        width = sum(widths[font][c] for c in line.replace("%s",""))
                        if width>budget:
                            errors.append(f"{key} {name} {width}px > {budget}px: {line}")
    if counts.keys()!=boxes.keys():
        raise ValueError(f"unmatched layouts {counts.keys() ^ boxes.keys()}")
    dest.with_name("firmware.tsv").write_text("".join("\t".join(v)+"\n" for v in metadata), encoding="utf-8")
    print(f"{sum(counts.values())} destinations in {len(counts)} layouts, {len(metadata)} firmware fields")
    if errors:
        raise ValueError(f"{len(errors)} layout errors\n" + "\n".join(errors[:12]))
