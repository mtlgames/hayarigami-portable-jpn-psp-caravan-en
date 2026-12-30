"""Context of every string that script/*.json does not hold: who is on screen, the message's y, its width-gate box.

    python -X utf8 tools/stage.py      rewrite script/context.tsv from the original disc

script/context.tsv is committed, so batches.py checks in a clone without the disc. Columns: id, y (of the 0003 command),
box (row of docs/boxes.tsv), keyword number (hex, keyword rows only), portraits.
The game draws no speaker names. Command 01F5 N S loads picture texN into slot S, 01F7 fades a slot in or out (its
fourth byte is the alpha), so the portraits showing are a hint: usually the speaker or the person spoken to."""
import functools
import struct

from paths import ROOT

FILE = ROOT / "script/context.tsv"
# picture number -> who it shows; the DS patch's table (same pictures), matched there against the name cards
PORTRAITS = {
    20: "Kogure", 2415: "Kogure", 21: "Indou", 22: "Hitomi", 2307: "Hitomi", 2414: "Hitomi", 23: "Suimei",
    2502: "Suimei (shadow)", 2100: "Miyuki Kawahara", 2101: "Nao Hayashi", 2300: "Mari Horikawa",
    2306: "Mari Horikawa", 2900: "Mari Horikawa", 2301: "Yuka Kamiyama", 2901: "Yuka Kamiyama", 2302: "Keiko Yamano",
    2303: "Sasaki", 2902: "Sasaki", 2304: "Principal Nagamine", 2903: "Principal Nagamine", 2305: "Shota Nozawa",
    2400: "Domyoji", 2401: "Kyoko Yukimura", 2410: "Kyoko Yukimura", 2402: "Satoko Anzai", 2417: "Satoko Anzai",
    2403: "priest", 2904: "priest", 2404: "Superintendent Innami", 2405: "Ryo Kobayashi", 2406: "Yukari Saito",
    2407: "Sachiko Sagami", 2408: "Professor Matsuura", 2409: "Yuuka", 2411: "Yuuka", 2412: "Yuuka", 2413: "Yuuka",
    2416: "Yuuka", 2500: "Yuuka", 2501: "Yuuka", 2508: "Yuuka (schoolgirl)", 2503: "Miki Shimohashi",
    2507: "Miki Shimohashi", 2504: "Kosugi", 2512: "Kosugi (shadow)", 2506: "old woman", 2509: "Kaoru Haguro",
    2510: "Tomoko Sakura", 2511: "Tomoko Sakura (shadow)", 3003: "Tomoko Sakura", 2700: "Taino", 2708: "Taino (shadow)",
    2701: "Atsuko Shiina", 2707: "Atsuko Shiina", 2709: "Atsuko Shiina (shadow)", 2702: "Miku Harada",
    2703: "Akemi Harada", 2704: "Sakurai", 2705: "Kyoko Nagasaki", 2706: "Domei Kirisaki",
    2710: "Domei Kirisaki (shadow)", 2800: "Kozo Takada", 2801: "Kohei Tsutsumi", 2802: "Hisako Mareki",
    2803: "Ochiai", 2804: "Atsufumi Fukuoka"}


@functools.cache
def table():
    """{id: (y, box, keyword number, portraits)}"""
    rows = [line.split("\t") for line in FILE.read_text(encoding="utf-8").splitlines()[1:]]
    return {r[0]: (int(r[1]), r[2], r[3], r[4]) for r in rows}


@functools.cache
def keywords():
    """{keyword number: entry id}"""
    return {int(row[2], 16): ident for ident, row in table().items() if row[2] != "-"}


def portraits(raw):
    """{offset of each 0003 command: names showing}"""
    from textbanks import walk
    out, slots, seen = {}, {}, {}  # seen: the names showing, in the order they appeared
    for pos, op, args in walk(raw, struct.unpack_from("<I", raw)[0], len(raw) - 12):
        if op == 0x01F5:
            number, slot = struct.unpack_from("<HH", args)
            seen.pop(slot, None)
            slots[slot] = PORTRAITS.get(number)
        elif op == 0x01F7:
            slot = struct.unpack_from("<H", args, 6)[0]
            seen.pop(slot, None)
            if args[3] and slots.get(slot):
                seen[slot] = slots[slot]
        elif op == 0x0003:
            out[pos] = ", ".join(dict.fromkeys(seen.values()))
    return out


def main():
    import extract
    import widths
    lines = ["id\ty\tbox\tkeyword\tportraits"]
    for bank in extract.sources():
        shown = portraits(bank.raw) if bank.name == "story" else {}
        for e in bank.entries:
            if e.data:
                continue
            y = struct.unpack_from("<H", bank.raw, e.pos + 6)[0] if e.box == "msg" else 0
            number = f"{struct.unpack_from('<H', bank.raw, e.ptr[0] - 4)[0]:x}" if e.box == "keyword" else "-"
            lines.append(f"{e.id}\t{y}\t{widths.group(e)}\t{number}\t{shown.get(e.pos) or '-'}")
    FILE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines) - 1} rows in {FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
