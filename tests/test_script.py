"""The translation as it stands in git: every line has English that passes the text checks and fits its box, every picture
of the survey is redrawn or marked as kept, and the movie texts are plain ASCII."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

from paths import ROM  # noqa: E402


def run(*args):
    p = subprocess.run([sys.executable, "-X", "utf8", *args], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8")
    assert p.returncode == 0, (p.stdout + p.stderr)[-3000:]


def test_lint():
    run("tools/batches.py", "lint")


def test_every_line_is_reviewed_somewhere(tmp_path):
    """Exit 1 when a line with Japanese stands in none of the files the story pass has a verdict for."""
    run("tools/batches.py", "chapters", "--out", str(tmp_path))
    shown = "".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("*.txt"))
    for bank in ("story", "boot", "keyword", "logic", "occult", "selecter", "sfo"):
        assert f">> {bank}:" in shown, bank


@pytest.mark.skipif(not ROM.is_file(), reason="needs the dump in rom/")
def test_every_picture_is_drawn():
    run("tools/gfx.py", "todo")


@pytest.mark.parametrize("name, english", [("credits.tsv", 1), ("captions.tsv", 4)])
def test_movie_texts(name, english):
    rows = [line.split("\t") for line in (ROOT / "gfx" / name).read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")]
    assert rows and len({len(r) for r in rows}) == 1
    for r in rows:
        assert r[english].strip() and r[english].isascii(), r
