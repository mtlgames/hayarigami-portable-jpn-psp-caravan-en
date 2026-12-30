#!/usr/bin/env python3
"""The translator's form of a string, and back. script/*.tsv holds the build's codes; batches, pairs and chapter files
show this shorter form (tools/batches.py converts on read and write).

    [c1] [c2] ..      a run of effect codes ([c:..], [wait:..], [pause:..], [slot:..], [|]): one alias a run
    [x1] [x2] ..      a run that also places the text after it (left margin, height, skipped pixels)
    [choice1] ..      [choice:XXXXXXXX]
    [v1=WORD]         [var:XXXX], the keyword the game draws there; the English writes [v1]
    ruby              dropped
    [n]               shown only where the Japanese breaks the line on purpose; the build wraps the rest"""
import functools
import re

ONE = r"(?:\[(?:c|wait|pause|slot):[^\]]*\]|\[\|\])"
RUN = re.compile(rf"{ONE}(?: *{ONE})*")  # the blanks between the codes around a choice are never drawn
CODE = re.compile(RUN.pattern + r"|\[choice:[^\]]*\]|\[var:[^\]]*\]")
RUBY = re.compile(r"\[/?rb[^\]]*\]")
PLACE = re.compile(r"\[c:00d[246]:")
PICK = re.compile(r"(\[choice:[^\]]*\])(.*?)(\[/choice\])", re.S)
SHORT_LINE = 14  # characters of an encyclopedia or profile line that ends early on purpose (a full one has 17-19)


def clean(jp):
    """Without ruby, and without the line breaks inside a choice: the build wraps a choice itself."""
    return PICK.sub(lambda m: m[1] + re.sub(r"\[n\](?:\[c:00d6:[0-9a-f]{4}\])?", "", m[2]) + m[3], RUBY.sub("", jp))


def reflow(text, box):
    """Drop the [n] that only wrap Japanese lines."""
    if box in ("occult_body", "logic_profile"):
        out = []
        lines = text.split("[n]")
        while lines and not lines[-1]:
            lines.pop()
        for i, line in enumerate(lines):
            out.append(line)
            following = lines[i + 1] if i + 1 < len(lines) else None
            if following is None:
                break
            ends = line == "" or following == "" or line[-1] in "。」』）！？" and len(line) <= SHORT_LINE
            if ends or box == "logic_profile" and i == 0:
                out.append("[n]")
        return "".join(out)
    if box != "msg" or "[e]" in text and "[choice" not in text:
        return text

    def turn(m):
        before, after = text[:m.start()], text[m.end():]
        if not before or before.endswith(("[n]", "】", "[w]")) or re.search(r"\[x\d+\]$", before):
            return m[0]
        if after.startswith(("[n]", "[choice", "[x", "　", " ", "【", "※")) or re.match(r"・(?!・)", after):
            return m[0]
        if re.match(r"\[c\d+\]\[choice", after):  # the list of choices starts on its own line
            return m[0]
        if after.startswith("「") or before.endswith("」"):  # a change of speaker, or from speech to narration
            return m[0]
        if after.startswith("（") and before[-1] in "。！？・─）" or before.endswith("）") and after[:1] == "（":
            return m[0]  # a thought heard, not said
        # two Latin words must not run together
        return " " if re.search(r"[ａ-ｚＡ-Ｚ]$", before) and re.match(r"[ａ-ｚＡ-Ｚ]", after) else ""
    return re.sub(r"\[n\]", turn, text)


@functools.lru_cache(None)
def aliases(jp):
    """[(alias, stored codes)] of a stored Japanese string, in order."""
    out, counts, text = [], {"c": 0, "x": 0, "choice": 0, "v": 0}, clean(jp)
    first, last = text.find("[c:0066]"), text.find("[c:0067]")
    for m in CODE.finditer(text):
        if m[0].startswith("[choice:"):
            kind = "choice"
        elif m[0].startswith("[var:"):
            kind = "v"
        else:  # inside the list of choices the build places the text
            listed = first >= 0 and m.end() > first and m.start() < last
            kind = "x" if PLACE.search(m[0]) and not listed else "c"
        counts[kind] += 1
        out.append((f"[{kind}{counts[kind]}]", m[0]))
    return out


def to_alias(text, table):
    pos = 0
    for alias, stored in table:
        keyword = alias.startswith("[v")  # the English may name keywords in another order
        at = text.find(stored, 0 if keyword else pos)
        if at >= 0:
            text = text[:at] + alias + text[at + len(stored):]
            if not keyword:
                pos = at + len(alias)
            elif at < pos:
                pos += len(alias) - len(stored)
    return text


def short(jp, box, word=lambda arg: "?"):
    """Stored Japanese -> translator's form. word: the keyword a [var:XXXX] argument draws."""
    text = to_alias(clean(jp), aliases(jp))
    for alias, stored in aliases(jp):
        if alias.startswith("[v"):
            text = text.replace(alias, f"{alias[:-1]}={word(stored[5:-1])}]", 1)
    return reflow(text, box)


def short_en(en, jp):
    """Stored English -> translator's form, with the aliases of its Japanese."""
    return to_alias(en, aliases(jp))


def expand(en, jp):
    """Translator's English -> stored form."""
    table = dict(aliases(jp))
    return re.sub(r"\[((?:c|x|choice|v)\d+)(?:=[^\]]*)?\]", lambda m: table.get(f"[{m[1]}]", m[0]), en)
