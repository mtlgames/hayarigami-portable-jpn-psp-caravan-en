"""The PSP fitter (tools/fit.py): its letter widths against the disc, and how it breaks lines and pages."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

import archives  # noqa: E402
import fit  # noqa: E402
import insert  # noqa: E402
import iso9660  # noqa: E402
from paths import ROM  # noqa: E402


@pytest.mark.skipif(not ROM.is_file(), reason="needs the dump in rom/")
def test_widths_are_the_fonts_own():
    with ROM.open("rb") as f:
        lba, size = next((lba, size) for path, lba, size, *_ in iso9660.listing(f) if path.lower().endswith("/start.dat"))
        f.seek(lba * 2048)
        files = {n.upper(): b for n, b in archives.unpack_start(f.read(size)).items()}
    files = {n[:-4] + n[-4:]: bytes(b) for n, b in files.items()}
    insert.fonts(files)
    for face, widths in fit.advances().items():
        real = insert.advances(files, face[0], int(face[1:]))
        assert {c: (w, real[c]) for c, w in widths.items() if real[c] != w} == {}, face


def test_a_page_holds_what_the_window_shows():
    text = " ".join(["Kogure-san"] * 60) + "[p]"
    line = fit.boxes()["msg"][0]
    stored = fit.wrap_message(text)
    assert "[np]" in stored
    for page in fit.pages(stored):
        assert len(page.split("\n")) <= fit.page_lines(230)
        assert all(fit.text_width(row.strip()) <= line for row in page.split("\n"))
        assert len(page) <= fit.GLYPHS
    assert re.sub(r"\[n\]|\[np\]|\s+", " ", stored).split() == text.split()


def test_too_much_is_an_error():
    with pytest.raises(fit.Fit):
        fit.fit("keyword", "keyword", "W" * 60, "鬼")
    with pytest.raises(fit.Fit):
        fit.fit("name_default", "name_default", "Junichiro", "純也")
