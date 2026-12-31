"""The phase 8 gate: smoke, translated/tests, visual-QA verdicts, text coverage, inkbox centring, stress saves, and phase7.md.

    python -X utf8 tools/phase8.py      exit 0 only when all of phase 8's done-when holds (~30 s)

Does not re-run the multi-minute tour (tools/qa_tour.py + tools/story_cover.py); qa_gate.py checks that every
contact sheet in work/qa/manifest.tsv is fresher than build/hayarigami_portable_en.iso and script/**."""
import subprocess
import sys
from pathlib import Path

from paths import BUILD, ROOT
from skill import SCRIPTS

SKILL_SCRIPTS = Path(SCRIPTS)


def run(*args):
    print("+", " ".join(str(a) for a in args), flush=True)
    subprocess.run([sys.executable, "-X", "utf8", *(str(a) for a in args)], cwd=ROOT, check=True)


def check_phase7_list():
    open_items = [
        line for line in (ROOT / "docs/phase7.md").read_text(encoding="utf-8").splitlines()
        if line.lstrip().startswith("- [ ]")
    ]
    if open_items:
        raise SystemExit(f"{len(open_items)} unchecked items remain in docs/phase7.md")
    print("docs/phase7.md: all items checked")


def check_stress_saves():
    required = [
        ROOT / "work/saves/stress_max",
        ROOT / "work/saves/stress_one",
        ROOT / "work/qa/tour/stress/max_names.png",
        ROOT / "work/qa/tour/stress/one_letter.png",
        ROOT / "work/qa/tour/stress/zoom_fields.png",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.exists()]
    if missing:
        raise SystemExit(f"missing stress-save artifacts: {missing}")
    print(f"stress saves: {len(required)} artifacts present")


def main():
    if not BUILD.exists():
        raise SystemExit(f"missing built ISO: {BUILD}")
    run("tools/check.py")
    run("tools/translated.py")
    run("tools/smoke.py")
    run(SKILL_SCRIPTS / "qa_gate.py", "check", "work/qa/manifest.tsv", "work/qa/verdicts", "--polish", "docs/polish.md")
    run(SKILL_SCRIPTS / "textcover.py", "work/qa/cover", "build/strings.tsv", "--waive", "docs/text_unshown.tsv")
    run(SKILL_SCRIPTS / "inkbox.py", "work/qa/frames_en/menus_pause/menu_title_ask/final.png",
        "96,115,288,26", "96,154,288,22", "--tol", "4")
    run(SKILL_SCRIPTS / "inkbox.py", "work/qa/frames_en/menus_name/name/04_confirm.png",
        "148,110,184,30", "148,144,184,24", "--tol", "4")
    check_stress_saves()
    check_phase7_list()
    print("phase 8: ok")


if __name__ == "__main__":
    main()
