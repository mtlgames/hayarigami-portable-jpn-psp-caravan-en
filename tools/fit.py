"""English text -> what each PSP box stores: wrapping and paging. tools/batches.py checks with it, the build uses it.

A message is written as running text. The build breaks its lines at the pixel budget of docs/boxes.tsv and starts a new
page when the window is full ([np]: a page end, then another message with the same head). Codes stay where the
translator put them; [n] forces a line break. Notes: docs/re/text-engine.md. Same method as the DS patch.

Positions in the script are in a 640x448 frame: x * 3/4 and y * 17/28 give screen pixels."""
import functools
import re
import struct

from paths import ROOT

ICON = 24  # px of a [c:00d9:...] mark (its skip is 32 script units)
GLYPHS = 280  # visible characters on a page, choices included (measured cut at about 300)
CELLS = 8  # letters of the player's names, once the entry grid is widened (docs/status.md)
WIDEST = CELLS * 19  # px the wrap reserves for a [name:N], whatever the player types
SPACE = 8
BRACKET = 19  # the game puts a keyword between two full-width brackets
CENTRE = 224  # px from the left edge of the text to the middle of the screen
CHOICE_ROWS = 5  # lines of choices; with more than 3 the build starts the message higher (y), as the original does
CODE = re.compile(r"(\[[^\]]*\])")
GAP = re.compile(r"((?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.) )")  # a line may break here, not after a title
BREAKS = ("[n]", "[w]", "[p]", "[np]", "[e]")
REGION = re.compile(r"^(.*?)((?:\[n\])?(?:\[[^\]]*\])*\[c:0066\])(.*)(\[c:0067\].*)$", re.S)
PICK = re.compile(r"(\[choice:[^\]]*\])(.*?)(\[/choice\])", re.S)
PLACE = re.compile(r"\[c:(00d2|00d6):([0-9a-f]{4})\]")  # start the text at this pixel
LINES = re.compile(r"(\[(?:n|w|p|np|e)\])")
RUBY = re.compile(r"\[/?rb[^\]]*\]")
SHOWN = re.compile(r"\[(?:name|var):|\[c:00d9:|(?:^|\])[^\[\]]*[^\s\[\]]")  # what a piece draws: a name, an icon, letters
SENTENCE = re.compile(r"(?:[.!?]|--(?=[\"'>]))[\"'>)]*$")  # letters that end one, quotes included
ABBREVIATION = re.compile(r"(?:^|[^A-Za-z])(?:Mr|Mrs|Ms|Dr|St|No|vs|[A-Z])\.$")
CLAUSE = re.compile(r"(?:[,;:]|--|\.\.\.)[\"'>)]*$")
# a wait for a button in front of a page's first letters: after a page turn, which waits too, it shows an empty box
PAUSE = re.compile(r"^((?:\[(?!pause:)[^\]]*\])*)\[pause:[^\]]*\]")
# one word alone on the last line (after the wrap's own break): the word before it goes down with it
ALONE = re.compile(r"(?<=[^ \]\n]) ((?:(?!\[(?:n|w|p|np|e)\])[^ \n])+)\n((?:(?!\[(?:n|w|p|np|e)\])[^ \n])+)"
                   r"(?=\[(?:n|w|p|np|e)\]|$)")


class Fit(ValueError):
    """The English does not fit its box."""


@functools.cache
def advances():
    """{font scale: {character: px}}"""
    rows = [line.split("\t") for line in (ROOT / "tools/latin_widths.tsv").read_text(encoding="utf-8").splitlines()
            if not line.startswith("#")]
    return {face: {chr(int(r[0], 16)): int(r[i]) for r in rows[1:]} for i, face in enumerate(rows[0]) if i}


@functools.cache
def boxes():
    """{box: (px, font scale, rows)} from docs/boxes.tsv; 0 rows: no limit."""
    out = {}
    for line in (ROOT / "docs/boxes.tsv").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, _, px, _, note = line.split("\t")
            face, rows, _ = note.split(" ", 2)
            out[name] = (int(px), face, int(rows))
    return out


def text_width(text, face="A80"):
    """Characters outside ASCII are the Japanese font's own full-width symbols."""
    cell = int({"A": 24, "B": 16}[face[0]] * int(face[1:]) / 100)
    return sum(advances()[face].get(c, cell) for c in text)


def number(code):
    """The s16 argument of a [c:op:hhhh] code."""
    return struct.unpack("<h", bytes.fromhex(code[8:12]))[0]


def px(code):
    """A placing code's x on the screen."""
    return round(number(code) * 3 / 4)


def unit(pixels):
    """Screen px -> the hex argument of a placing code."""
    return struct.pack("<h", round(pixels * 4 / 3)).hex()


def code_width(code, words):
    if code.startswith("[name:"):
        return WIDEST
    if code.startswith("[var:"):  # draws keyword XXXX (little-endian id) between two brackets
        return 2 * BRACKET + text_width(words.get(int.from_bytes(bytes.fromhex(code[5:-1]), "little"), "        "))
    if code.startswith("[c:00d9:"):
        return ICON
    if code.startswith("[c:00d6:"):  # pixels to skip
        return px(code)
    return 0


def scale_mult(level):
    """Dialogue font scale multiplier for a [c:00cd:XXYY] level (only enlarge >0; diary -1 uses its own budget)."""
    return (100 + 20 * level) / 100 if level > 0 else 1.0


def atoms(text, words):
    """Split at spaces: (pixels, text) of each unbreakable piece, (space_px, " ") for a space, or (None, code) for a
    break or a code that places the text. Tracks the [c:00cd]/[c:00ce] font-scale stack for enlarged shouts/emphasis."""
    out, piece, size, stack = [], "", 0, [0]
    for part in CODE.split(text):
        if part in BREAKS or part.startswith(("[c:00d2:", "[c:00d4:")):
            if piece:
                out.append((size, piece))
            out.append((None, part))
            piece, size = "", 0
        elif part.startswith("[") and part.endswith("]"):
            if part.startswith("[c:00cd:") and len(part) >= 10:
                n = struct.unpack("<b", bytes.fromhex(part[8:10]))[0]
                stack.append(n if -10 <= n <= 10 else stack[-1])
            elif part == "[c:00ce]" and len(stack) > 1:
                stack.pop()
            piece += part
            size += round(code_width(part, words) * scale_mult(stack[-1]))
        else:
            mult = scale_mult(stack[-1])
            for word in GAP.split(part):
                if word == " ":
                    if piece:
                        out.append((size, piece))
                    out.append((round(SPACE * mult), " "))
                    piece, size = "", 0
                else:
                    piece += word
                    size += round(text_width(word) * mult)
    if piece:
        out.append((size, piece))
    return out


def page_lines(y):
    """Lines between a message's y and the bottom of the window: 230 (the usual one) holds 4, 0 holds 9."""
    return max(1, min(9, int((412 - y) / 44.5)))


def flow(text, words, line, lines):
    """Break running text into lines and pages. A page that fills up ends after its last whole sentence, or else after
    a comma or dash, so that no sentence is cut where the box happens to be full."""
    pieces, early = atoms(text, words), set()
    while True:
        out, cut = lay(pieces, line, lines, early)
        if cut is None:
            return ALONE.sub("[n]\\1 \\2", out).replace("\n", "[n]")
        early.add(cut)


def shown(piece):
    return CODE.sub("", piece)


def lay(pieces, line, lines, early):
    """(text, None), or (None, index of the gap where the page that overflowed should end). early: such gaps so far.
    Spaces that open a line the translator broke stay (they centre it)."""
    out, left, x, row, gap, gap_n = [], 0, 0, 1, 0, 0
    fresh = False  # nothing drawn yet on a page the build added
    placed = {}  # the last margin and height codes: a page the build adds starts with them again
    said, sentence, clause = "", None, None  # last letters on this page; its last gaps after a sentence, a clause

    def rest(at):
        """Pixels from this gap to the end of its sentence."""
        total = 0
        for i in range(at + 1, len(pieces)):
            size, piece = pieces[i]
            if size is None and piece in ("[p]", "[np]", "[e]"):
                break
            total += size or 0
            if SENTENCE.search(shown(piece)) and not ABBREVIATION.search(shown(piece)):
                break
        return total

    def newline(code):
        nonlocal x, row, gap, gap_n, fresh
        x, gap, gap_n = left, 0, 0
        if code in ("[n]", "[w]") and row >= lines:
            code = "[np]"
        out.append(code)
        fresh = code == "[np]"
        if fresh:
            out.extend(placed.values())
        row = 1 if code in ("[np]", "[p]", "[e]") else row + 1

    last = max((i for i, (size, piece) in enumerate(pieces) if size is not None and SHOWN.search(piece)), default=-1)
    for i, (size, piece) in enumerate(pieces):
        if i in early:
            newline("[np]")
            said, sentence, clause = "", None, None
            continue
        if piece in (" ", "[n]", "[w]") and i < last:
            after = next((shown(p) for size_, p in pieces[i + 1:] if size_ is not None and shown(p).strip()), "")
            if SENTENCE.search(said) and not ABBREVIATION.search(said) and not after[:1].islower():
                sentence, clause = i, None
            elif CLAUSE.search(said) and row > 1:
                clause = i
        elif piece in ("[p]", "[np]", "[e]") or piece.startswith("[c:00d4:"):
            said, sentence, clause = "", None, None
        if size is None:
            if i > last and row >= lines and piece in ("[n]", "[w]"):  # a new page would be an empty box
                if piece == "[w]":
                    out.append(piece)
            elif piece.startswith("[c:00d2:"):
                out.append(piece)
                left = x = px(piece)
                placed["margin"] = piece
            elif piece.startswith("[c:00d4:"):
                out.append(piece)
                lines, row, x = page_lines(number(piece)), 1, left
                placed["height"] = piece
            else:
                newline(piece)
        elif piece == " ":
            gap += size
            gap_n += 1
        else:
            if left + size > line:
                raise Fit(f"{size} px word in a {line - left} px line: {piece}")
            if x > left and x + gap + size > line:
                if row >= lines:
                    full = 0.9 * lines * (line - left)  # what a page holds, less the ragged line ends
                    for cut in (sentence, clause):
                        if cut is not None and rest(cut) <= full:
                            return None, cut
                    said, sentence, clause = "", None, None
                newline("[n]")
                if out[-1] == "[n]":
                    out[-1] = "\n"  # the wrap's own line break, for ALONE
            out.append(" " * gap_n)
            x, gap, gap_n = x + gap + size, 0, 0
            if fresh:
                piece = PAUSE.sub("\\1", piece)
                fresh = not SHOWN.search(piece)
            out.append(piece)
            said = shown(piece).strip() or said
    return "".join(out), None


def wrap_choices(region, words):
    """Every [choice] of a region (0066 to 0067) on lines of its own under the message. What stands between the
    choices only places them: a choice starts where the last 00D6 and 00D9 codes before it left off, and a line the
    build adds must be moved there again. Returns the region and the lines it takes."""
    out, pos, seen, used = [], 0, set(), 0
    budget = boxes()["choice"][0]
    msg_line = boxes()["msg"][0]
    for m in PICK.finditer(region):
        between = region[pos:m.start()]
        out.append(between)
        pos = m.end()
        # 0x00d6 inside a choice region subtracts 32 from its byte arg (0x00d184); [n] already indents to choice x
        x = sum((max(0, number(code) - 32) if code.startswith("[c:00d6:") else code_width(code, words))
                for code in re.findall(r"\[c:00d[69]:[0-9a-f]*\]", between))
        room = min(budget, msg_line - x)
        rows = [[]]
        size, gap = 0, 0
        for width, piece in atoms(m[2], words):
            if width is None:
                raise Fit(f"{piece} inside a choice")
            if piece == " ":
                gap += width
            elif width > room:
                raise Fit(f"{width} px word in a {room} px choice: {piece}")
            else:
                if size and size + gap + width > room:
                    rows.append([])
                    size, gap = 0, 0
                rows[-1].append((width, " " * (1 if gap else 0) + piece, piece))
                size, gap = size + gap + width, 0
        # Avoid a single orphan word alone on line 2 when pulling the previous word fits
        if len(rows) == 2 and len(rows[1]) == 1 and len(rows[0]) > 2:
            moved_w, _, moved_p = rows[0][-1]
            tail_w = sum(w for w, _, _ in rows[1]) + SPACE * len(rows[1])
            if moved_w + tail_w <= room:
                rows[0].pop()
                rows[1][0] = (rows[1][0][0], " " + rows[1][0][2], rows[1][0][2])
                rows[1].insert(0, (moved_w, moved_p, moved_p))
        lines = ["".join(tok for _, tok, _ in row).lstrip(" ") for row in rows]
        if len(lines) > 2:
            raise Fit(f"a choice of {len(lines)} lines, 2 at most: {CODE.sub('', m[2])}")
        out += [m[1], (f"[n][c:00d6:{arg_for('00d6', x)}]" if x else "[n]").join(lines), m[3]]
        plain = CODE.sub("", m[2])
        if plain not in seen:  # a condition shows one of two copies of the same choice
            seen.add(plain)
            used += len(lines)
    out.append(region[pos:])
    return "".join(out), used


def drawn(text, words):
    """(px before the first letter, px of the letters) of one line."""
    start = size = 0
    seen = False
    for part in CODE.split(text):
        code = part.startswith("[") and part.endswith("]")
        width = (px(part) if part.startswith("[c:00d2:") else code_width(part, words)) if code else text_width(part)
        letters = part.startswith(("[name:", "[var:")) if code else bool(part)
        seen = seen or letters and width > 0
        if seen:
            size += width
        else:
            start += width
    return start, size


def arg_for(op, pixels):
    """Both 00D2 and 00D6 place text in 1:1 screen pixels relative to x16 (verified in PPSSPP shots)."""
    return struct.pack("<h", pixels).hex()


def centred_codes(jp, words):
    """{code: every Japanese line that uses it stands near the middle of the screen}."""
    centred = {}
    if "[c:0066]" in jp or not PLACE.search(jp):
        return centred
    for part in LINES.split(jp)[::2]:
        _, size = drawn(PLACE.sub("", part), words)
        # Japanese middle dot '・' is half-width in FONTA, not full 19px
        size -= 10 * part.count("・")
        for code in PLACE.findall(part)[:1]:
            start = number(f"[c:{code[0]}:{code[1]}]")
            is_mid = size > 0 and (abs(start + size / 2 - CENTRE) <= 45 or (start <= 30 and start + size >= 380))
            centred[code] = centred.get(code, True) and is_mid
    return centred


def place(text, jp, words, line):
    """Lines the Japanese puts at a fixed x ([c:00d2:x], [c:00d6:x]): one it centred is centred again on the English
    width, one that would run out of the window starts further left, and lines of one column move together."""
    centred = centred_codes(jp, words)
    if not centred:
        return text
    parts = LINES.split(text)
    left = {}
    for part in parts[::2]:
        _, size = drawn(PLACE.sub("", part), words)
        for code in PLACE.findall(part)[:1]:
            at = number(f"[c:{code[0]}:{code[1]}]")
            if centred.get(code):  # a column of centred lines stands on its widest one
                middle = max(0, round(CENTRE - size / 2))
                left[code] = min(left.get(code, middle), middle)
            else:
                left[code] = min(left.get(code, at), max(0, line - size))
    out = []
    carry_centred = None
    for part, stop in zip(parts[::2], parts[1::2] + [""]):
        found = PLACE.findall(part)
        if len(found) == 1 and "[c:00d9:" not in part:
            code = PLACE.search(part)
            grp = code.groups()
            cur_at = number(code[0])
            if left[grp] != cur_at:
                part = part[:code.start()] + f"[c:{code[1]}:{arg_for(code[1], left[grp])}]" + part[code.end():]
            carry_centred = grp[0] if centred.get(grp) else None
        elif not found and carry_centred and SHOWN.search(part):
            # Continuation line after a centred [c:00d2/00d6:...] line: centre it individually instead of left-aligning
            _, size = drawn(part, words)
            mid = max(0, round(CENTRE - size / 2))
            if mid > 0:
                part = f"[c:{carry_centred}:{arg_for(carry_centred, mid)}]" + part
        else:
            carry_centred = None
        if stop in ("[p]", "[np]", "[e]"):
            carry_centred = None
        out += [part, stop]
    return "".join(out)


def recenter_wrapped(wrapped, jp, words):
    """After flow() wraps a centred placed message, centre every resulting line individually on its wrapped width."""
    centred = centred_codes(jp, words)
    if not any(centred.values()):
        return wrapped
    parts = LINES.split(wrapped)
    out = []
    active = None
    for part, stop in zip(parts[::2], parts[1::2] + [""]):
        found = PLACE.findall(part)
        if len(found) == 1 and "[c:00d9:" not in part:
            code = PLACE.search(part)
            active = code[1]
            _, size = drawn(PLACE.sub("", part), words)
            mid = max(0, round(CENTRE - size / 2))
            part = part[:code.start()] + f"[c:{active}:{arg_for(active, mid)}]" + part[code.end():]
        elif not found and active and SHOWN.search(part):
            _, size = drawn(part, words)
            mid = max(0, round(CENTRE - size / 2))
            part = f"[c:{active}:{arg_for(active, mid)}]" + part
        if stop in ("[p]", "[np]", "[e]"):
            active = None
        out += [part, stop]
    return "".join(out)


def wrap_message(text, words=None, y=230, line=None):
    """Break a message's lines and pages. Its choices stand under its last page, in the same window."""
    words = words or {}
    line = line or boxes()["msg"][0]
    lines, tail = page_lines(y), ""
    if region := REGION.match(text):
        choices, used = wrap_choices(region[3], words)
        text, tail = region[1], region[2] + choices + region[4]
        if used > CHOICE_ROWS:
            raise Fit(f"{used} lines of choices, {CHOICE_ROWS} at most")
        lines = max(1, lines - used)
    wrapped = flow(text, words, line, lines) + tail
    if any(glyphs(page) > GLYPHS for page in re.split(r"\[np\]|\[p\]", wrapped)):
        raise Fit(f"more than {GLYPHS} characters on one page")
    return wrapped


def glyphs(page):
    """What a page puts in the engine's character array. A name or keyword counts as 12 letters."""
    seen = {CODE.sub("", m[2]) for m in PICK.finditer(page)}
    text = CODE.sub("", PICK.sub("", page)) + "".join(seen)
    return len(text) + 12 * len(re.findall(r"\[(?:name|var):", page))


def wrap_lines(text, line, face):
    """[n]-separated lines of a box that draws stored lines. No word stands alone on a paragraph's last line."""
    def fits(words):
        return text_width(" ".join(words), face) <= line

    out = []
    for paragraph in text.split("[n]"):
        rows = [[]]
        for word in paragraph.split(" "):
            if not fits([word]):
                raise Fit(f"{text_width(word, face)} px word in a {line} px line: {word}")
            if rows[-1] and not fits(rows[-1] + [word]):
                rows.append([])
            rows[-1].append(word)
        if len(rows) > 1 and len(rows[-1]) == 1 and len(rows[-2]) > 2 and fits(rows[-2][-1:] + rows[-1]):
            rows[-1].insert(0, rows[-2].pop())
        out += [" ".join(row) for row in rows]
    return out


def fit(box, group, text, jp, words=None, y=230):
    """The stored form of one English string. group: its row of docs/boxes.tsv. y: of a message's 0003 command."""
    if box == "msg":
        line = boxes()["diary" if group == "diary" else "msg"][0]
        w = words or {}
        return recenter_wrapped(wrap_message(place(text, jp, w, line), w, y, line), jp, w)
    if group not in boxes():  # the firmware draws it (docs/re/text-engine.md)
        return text
    room, face, rows = boxes()[group]
    if box in ("occult_body", "logic_profile"):
        lines = wrap_lines(text, room, face)
        if rows and len(lines) > rows:
            raise Fit(f"{len(lines)} lines, the box holds {rows}")
        return "[n]".join(lines)
    if box in ("drama_body", "sharing", "save") and group != "save_stat":  # a stat is one line round its number
        lines = wrap_lines(re.sub(r"\[0D\]|\r", "", text).replace("[0A]", "[n]").replace("\n", "[n]"), room, face)
        if box == "save":  # each string is drawn on its own row: a break the Japanese lacks prints as a glyph
            rows = jp.count("[0A]") + 1
        if len(lines) > rows:
            raise Fit(f"{len(lines)} lines, the box holds {rows}")
        return ("[0D][0A]" if "[0D]" in jp else "[0A]").join(lines)
    if box == "name_default" and len(text) > CELLS:
        raise Fit(f"{len(text)} letters, a name holds {CELLS}: {text}")
    lines = re.split(r"\[n\]|\n", CODE.sub(lambda m: m[0] if m[0] == "[n]" else "", text).replace("%s", ""))
    if rows and len(lines) > rows:
        raise Fit(f"{len(lines)} lines, the {group} box holds {rows}")
    for part in lines:
        if text_width(part, face) > room:
            raise Fit(f"{text_width(part, face)} px in the {room} px {group} box: {part}")
    return text


def pages(stored):
    """What each page of a fitted message shows, for tests and the text QA."""
    return [CODE.sub("", re.sub(r"\[[nw]\]", "\n", page)) for page in re.split(r"\[(?:np|p|e)\]", stored)]
