"""The repo's wiring: the pinned dump, and what must never be committed."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

import check_rom  # noqa: E402
from paths import ROM  # noqa: E402


def test_rom_sha1_names_the_dump():
    rows = [x.split(None, 1) for x in (ROOT / "rom.sha1").read_text(encoding="utf-8").splitlines()
            if x.strip() and not x.startswith("#")]
    assert [name for _, name in rows] == [ROM.relative_to(ROOT).as_posix()]
    assert all(len(sha) == 40 and set(sha) <= set("0123456789abcdef") for sha, _ in rows)


@pytest.mark.skipif(not ROM.is_file(), reason="needs the dump in rom/")
def test_dump_matches():
    check_rom.check()


def test_no_game_files_tracked():
    files = subprocess.run(["git", "ls-files", "rom", "build", "work", "release"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout
    assert files == ""
