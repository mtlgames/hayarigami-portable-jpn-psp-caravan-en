"""The unedited build must continue to reproduce the Japanese disc after insertion lands."""
from pathlib import Path
import struct
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

import archives  # noqa: E402
from paths import ROM  # noqa: E402
from tools import build  # noqa: E402


@pytest.mark.skipif(not ROM.is_file(), reason="needs the dump in rom/")
def test_identity(tmp_path):
    output = tmp_path / "identity.iso"
    build.build(output, identity=True)
    assert output.stat().st_size == ROM.stat().st_size


@pytest.mark.parametrize("changed", [b"abX", b"ab", b"abcd"])
def test_compare_rejects_changes(tmp_path, changed):
    original, rebuilt = tmp_path / "source", tmp_path / "output"
    original.write_bytes(b"abc")
    rebuilt.write_bytes(changed)
    with pytest.raises(ValueError, match="identity mismatch"):
        build.verify_identity(original, rebuilt)


def test_start_growth_updates_both_directories():
    source = {"STORY.DAT": bytes(16), "SYS2.TX2": b"x" * 16}
    old = archives.pack_start(source)
    table = archives.pack_directory({"START.DAT": len(old), "SYS1.TX2": 16}, external=True)
    files = archives.unpack_start(old)
    files["STORY.DAT"] += b"!"
    new = archives.pack_start(files)
    assert archives.directory(new) == {"STORY.DAT": (64, 32), "SYS2.TX2": (96, 16)}
    assert archives.unpack_start(new)["SYS2.TX2"] == source["SYS2.TX2"]
    updated = archives.pack_data(table, {"SYSTEM/sys1.tx2": bytes(16), "start.dat": new})
    assert archives.directory(updated) == {"START.DAT": (0, 112), "SYS1.TX2": (112, 16)}


def test_texture_order_and_padding_survive_growth():
    index = struct.pack("<6I", 32, 2, 6606, 32, 6606, 48)
    original = index + b"padding!" + b"a" * 16 + b"b" * 16
    images, padding = archives.unpack_tp(original)
    assert archives.pack_tp(images, padding) == original
    images[0] = (6606, b"c" * 17)
    rebuilt = archives.pack_tp(images, padding)
    assert rebuilt[:32] == struct.pack("<6I", 32, 2, 6606, 32, 6606, 64) + b"padding!"
    assert rebuilt[64:] == b"b" * 16
