"""Insertion invariants independent of the emulator and the external skill."""
from pathlib import Path
import sys
from struct import pack

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1]/"tools"))
import insert
import markers
from textbanks import Story, Entry, sections, logic
from textcodec import INVERT, command, encode, pad, u32


def test_alias_alphabet():
    alphabet = "".join(map(chr,range(32,127)))
    pairs = [insert.alias(c) for c in alphabet]
    assert len(set(pairs))==95
    assert all(lead==0x86 and trail not in (0,127,255) for lead,trail in pairs)
    assert insert.latin("A  B>",wide=False)==b"A  B"+insert.alias(">")
    assert insert.message("[5B]OK[5D]",{}).translate(INVERT)==b"[OK]"
    assert insert.system_text(Entry("boot","save",0,0,1,""), "A%s\n") == insert.alias("A")+b"%s\n"
    with pytest.raises(ValueError):
        insert.fixed(bytearray(4),0,4,b"oops")


def test_label_and_nested_slot_move_once():
    intro = command(1,pack("<II",1,0)) + command(3,bytes(6))
    slot = command(0x579,bytes(4)+encode("字")+bytes(2))
    first = intro + slot + pad(encode("字")) + command(4) + command(2)
    last = command(1,pack("<II",2,0)) + command(2)
    story = Story(pack("<6I",24,2,1,24,2,24+len(first))+first+last+bytes(12))
    msg,banner = story.entries
    text = {msg.id:f"[slot:{banner.pos:x}]A much longer sentence",banner.id:"Banner"}
    result = insert.story(story,text)
    moved = u32(result,20)
    assert moved>24+len(first) and result[moved:moved+len(last)]==last
    assert result.count(insert.latin("Banner",invert=True))==1
    assert result.count(b"\xff\x16\x79\x05")==1


def test_relocate_logic_shared_pointers():
    # One section, two pointers sharing the same profile, then one binary record.
    body = pack("<HH",0,2)+(encode("人物のデータです。")+b"\0")*2
    body = pad(body)
    start = 12+16+12
    binary = b"\0"*4
    bank = logic(pack("<III",1,7,12)+bytes(16)+pack("<III",start,start,start+len(body))+body+binary)
    result = insert.profiles(bank,{bank.entries[0].id:"A character profile[n]A longer second line"})
    assert list(sections(result))[0][1]==12
    assert u32(result,28)==u32(result,32)==start
    assert u32(result,36)==start+4+len(pad(insert.latin("A character profile")+b"\0"+
                                          insert.latin("A longer second line")+b"\0"))
    assert not any(result[u32(result,36):])


def test_marker_keeps_flow_controls():
    e = Entry("story","msg",123,123,180,"名前[name:9][w][choice:0000]はい[/choice][p]")
    s = markers.story_marker(e,"00007B",{c:10 for c in map(chr,range(32,127))})
    assert s.count("[5B]00007B[5D]")==2
    assert "[w][choice:0000]" in s and s.endswith("[/choice][p]")
