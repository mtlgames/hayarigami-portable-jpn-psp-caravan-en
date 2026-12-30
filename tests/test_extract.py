"""Phase 4 gate. Always use the pinned disc, never work/iso or a built image."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "tools"))

import boottext
import extract
from textbanks import walk
from textcodec import ARG_TEXT, INVERT, command, decode, encode, u32


# Survey of the original: row count, translatable rows, union of encoded spans.
# Spans include message commands and line terminators, not post-NUL slot junk.
TOTALS = {
    "story": (14535, 14446, 1806290),
    "logic": (671, 671, 29446),
    "occult": (400, 400, 227173),
    "keyword": (311, 227, 2310),
    "selecter": (18, 18, 200),
    "boot": (166, 156, 4028),
    "sfo": (1, 1, 36),
}


@pytest.fixture(scope="module")
def banks():
    return {bank.name: bank for bank in extract.sources()}


def test_script_roundtrip(banks):
    """Check what is committed, including addresses. English and editing notes can change."""
    assert banks.keys() == TOTALS.keys()
    docs = extract.documents(banks.values(), "en")
    assert set(docs) == {p.name for p in extract.SCRIPT.glob("*.json")}
    texts = {}
    for name, expected in docs.items():
        path = extract.SCRIPT / name
        rows = json.loads(path.read_text(encoding="utf-8"))
        assert len(rows) == len(expected), name
        for row, source in zip(rows, expected):
            key = source["id"]
            assert key not in texts, key
            for field in ("id", "box", "label", "ptr", "slots", "max", "jp"):
                assert row[field] == source[field], (name, key, field)
            assert isinstance(row["en"], str)
            assert (row["status"] == "data") == (source["status"] == "data"), key
            texts[key] = row["jp"]
    for bank in banks.values():
        assert bank.rebuild(texts) == bank.raw, bank.name
        print(f"{bank.name}: {len(bank.entries)} rows roundtrip")


def test_story_coverage(banks):
    bank = banks["story"]
    assert bank.stats == dict(labels=1009, messages=14228, prompts=15, control_only=60,
                              runs=42656, run_bytes=1222142, ruby=651)
    assert Counter(e.box for e in bank.entries) == dict(
        msg=14169, name_default=6, name_prompt=2, logic_slot=255, residue=89, logic_prompt=14)
    # Independently account for text in the JSON, not just the walker's totals.
    entries = {e.pos: e for e in bank.entries}
    parent = None
    outside = Counter()
    for pos, op, args in walk(bank.raw, u32(bank.raw, 0), len(bank.raw) - 12):
        if op in (3, 0x835):
            parent = entries.get(pos)
        elif op in (4, 0x836):
            parent = None
        elif op is None:
            e = parent or entries[pos]
            assert e.start <= pos and pos + len(args) <= e.end
            assert decode(args) in e.jp, e.id
            if not parent:
                assert e.data and e.box == "residue"
                outside["residue"] += 1
            elif parent.box == "logic_prompt":
                outside["prompt"] += 1
        elif op in ARG_TEXT:
            assert entries[pos].box == ARG_TEXT[op][0]
            if parent:
                assert f"[slot:{pos:x}]" in parent.jp
        elif op == 0xd0:
            assert parent and f"[rb:{decode(args[1:-1])}]" in parent.jp
    assert outside == {"residue": 89, "prompt": 32}


def test_database_coverage(banks):
    assert banks["logic"].stats == dict(records=790, binary=508, fields=894, lines=656)
    assert Counter(e.box for e in banks["logic"].entries) == {"logic_profile": 165, "logic_topic": 506}
    assert banks["occult"].stats == {"lines": 6399}
    assert Counter(e.box for e in banks["occult"].entries) == {"occult_title": 200, "occult_body": 200}
    assert banks["keyword"].stats == {"pointers": 684}
    assert Counter(e.box for e in banks["keyword"].entries) == {"keyword": 228, "family": 49, "given": 34}
    assert Counter(e.box for e in banks["selecter"].entries) == {"chapter_title": 9, "chapter_short": 9}


def test_executable_coverage(banks):
    bank = banks["boot"]
    refs = boottext.references(bank.raw)
    counts = Counter(e.box for e in bank.entries)
    assert counts["drama_title"] == counts["drama_body"] == counts["save_utf8"] == 6
    assert counts["save"] == 51 and counts["pause_menu"] == 10
    for e in bank.entries:
        assert e.ptr, e.id
        assert not any(p in refs for p in range(e.pos + 1, e.end)), e.id
        if e.box == "pause_menu":
            assert e.ptr == refs[0xa8348]
        else:
            assert e.ptr == refs[e.pos]
    assert {e.pos for e in bank.entries if e.box == "pause_menu"} == set(range(0xa8348, 0xa8438, 24))
    # Catch UTF-8 utility strings even when a relocation is missing.
    utf8 = set()
    for m in re.finditer(rb"[^\x00]+", bank.raw):
        try:
            text = m[0].decode("utf-8")
        except UnicodeDecodeError:
            continue
        if re.search("[ぁ-ヿ一-鿿]{2}", text):
            utf8.add(m.start())
    assert utf8 == {e.pos for e in bank.entries if e.box in ("sdk_sample", "save_utf8")}


# Independent SJIS scan. Include punctuation and misaligned candidates. Run over
# the original bytes before classifying matches, so stale slot tails are visible.
DBCS = re.compile(rb"(?:[\x81-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]){3,}")
NAMES = re.compile(b"|".join(re.escape(s.encode("cp932")) for s in
                            ("風海", "純也", "霧崎", "小暮", "ゆうか", "人見", "犬童", "蘭子")))


def test_range_coverage(banks):
    for bank in banks.values():
        mask = bytearray(len(bank.raw))
        for e in bank.entries:
            mask[e.start:e.end] = b"\1" * (e.end - e.start)
            if e.limit is not None:
                assert e.end - e.start <= e.limit, e.id
        assert (len(bank.entries), sum(not e.data for e in bank.entries), sum(mask)) == TOTALS[bank.name]
        if bank.name == "sfo":
            continue  # UTF-8, title index checked by sfo()
        for a, b in bank.stale:
            assert not any(mask[a:b])
            mask[a:b] = b"\2" * (b - a)
        gaps = set()
        data = bank.raw if bank.name in ("boot", "keyword") else bank.raw.translate(INVERT)
        for pattern in (DBCS, NAMES):
            for m in pattern.finditer(data):
                pos = m.start()
                if bank.name == "boot":
                    # ELF data, excluding savedata PNGs and the keyboard glyph grid.
                    if not (0x68220 <= pos < 0x6ba40 or 0xa35af <= pos < 0xa84e0 or 0xab400 <= pos < 0xae74c):
                        continue
                if not any(mask[pos:m.end()]):
                    gaps.add(pos)
        if bank.name == "story":
            # Consecutive little-endian IDs can look like long strings of kanji.
            for pos, op, args in walk(bank.raw, u32(bank.raw, 0), len(bank.raw) - 12):
                if op == 0x321:
                    gaps.difference_update(range(pos + 4, pos + 4 + len(args)))
        if bank.name == "boot":
            # A double (0.2) and two runs inside binary tables.
            assert gaps == {0x68c10, 0xa630a, 0xa82f2}
        else:
            assert not gaps, (bank.name, sorted(map(hex, gaps))[:10])


def test_dump_protects_edits(tmp_path, banks):
    extract.dump([banks["sfo"]], "fr", tmp_path)
    path = tmp_path / "sfo.json"
    assert json.loads(path.read_text(encoding="utf-8"))[0]["fr"] == ""
    path.write_text("translated", encoding="utf-8")
    with pytest.raises(FileExistsError):
        extract.dump([banks["logic"], banks["sfo"]], "fr", tmp_path)
    assert path.read_text(encoding="utf-8") == "translated"
    assert not (tmp_path / "logic.json").exists()


def test_codec():
    raw = b" \x01\x82\xa0[] "
    assert decode(raw, plain=True) == " [01]あ[5B][5D] "
    assert encode(decode(raw, plain=True), plain=True) == raw
    assert len(command(0x391, b"\x15\0")) == 12


if __name__ == "__main__":
    sys.exit(pytest.main(["-q", "-s", __file__]))
