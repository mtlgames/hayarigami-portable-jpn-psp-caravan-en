"""Independent translation reviews through the review agent of docs/decisions.md (codex), three at a time.

    python -X utf8 tools/review.py batch NAME=b007,b008 ..   pairs file -> work/review/NAME.md (report)
    python -X utf8 tools/review.py story [CHAPTER ..]        chapter files that have no verdict yet (default), or these
                                                             -> work/qa/story/reports/CHAPTER.md
    python -X utf8 tools/review.py fixes REPORT ..           each report's corrections -> work/tl/fix_NAME.tsv, for
                                                             `batches.py fix`; its Minors are listed, not applied
A report that exists is kept: delete it to review again. The agent is read-only and gets everything in its prompt."""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from paths import ROOT
from skill import SKILL

AGENT = "codex"
STORY = ROOT / "work/qa/story"
SECTION = {"opening": "Prologue", "ep0": "Episode 0", "ep1": "Episode 1", "ep2": "Episode 2", "finale": "Final Episode",
           "kirisaki": "Kirisaki", "hitomi": "Hitomi", "yuuka": "Yuuka", "ranko": "Ranko"}
ID = re.compile(r"^`?((?:story|boot|keyword|logic|occult|selecter|sfo):[0-9a-f]{6})")
NOTE = ("The files the brief names are all in this message, after it. You have no need of tools or other files: read "
        "everything below to its end, then answer with the report only. Issue lines need real TAB characters.\n\n")


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def ask(prompt, out):
    if out.exists():
        return f"{out.name}: kept"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", str(Path(SKILL) / "scripts/review_agent.py"), AGENT, "--out", str(out)],
                           input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, timeout=2400)
    except subprocess.TimeoutExpired:
        out.unlink(missing_ok=True)
        return f"{out.name}: timed out"
    return f"{out.name}: " + ("written" if p.returncode == 0 else f"FAILED {p.stderr[-300:]}")


def background():
    glossary = read("glossary.md")
    return (f"===== docs/style-reference.md =====\n{read('docs/style-reference.md')}\n"
            f"===== docs/synopsis.md =====\n{read('docs/synopsis.md')}\n"
            f"===== glossary.md =====\n{glossary}\n")


def batch(args):
    jobs = []
    for arg in args:
        name, batches = arg.split("=")
        pairs = ROOT / f"work/review/{name}.txt"
        subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools/batches.py"), "pairs", *batches.split(","),
                        "--out", str(pairs.relative_to(ROOT))], check=True, cwd=ROOT)
        prompt = (f"{read('docs/reviewer-brief.md')}\n{NOTE}{background()}===== the pairs file =====\n"
                  f"{pairs.read_text(encoding='utf-8')}")
        jobs.append((prompt, pairs.with_suffix(".md")))
    return jobs


def story(args):
    names = args
    if not names:
        verdicts = STORY / "verdicts"
        names = [p.stem for p in sorted((STORY / "chapters").glob("*.txt")) if not (verdicts / f"{p.stem}.tsv").exists()]
    return [(f"{read('docs/story-reviewer-brief.md')}\n{NOTE}{background()}===== the chapter file: {n} =====\n"
             f"{(STORY / 'chapters' / f'{n}.txt').read_text(encoding='utf-8')}", STORY / "reports" / f"{n}.md") for n in names]


def fixes(paths):
    for path in map(Path, paths):
        rows, odd, minor, level = {}, [], [], ""
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := re.match(r"\W*(Critical|Important|Minor)\b", line, re.I):
                level = m[1].lower()
            if not (m := ID.match(line.lstrip("- "))):
                continue
            cells = line.lstrip("- ").strip("`").split("\t")
            if len(cells) != 3 or not cells[2].strip():
                odd.append(line)
            elif level == "minor":
                minor.append(cells)
            else:
                rows[m[1]] = cells
        out = ROOT / f"work/tl/fix_{path.stem}.tsv"
        out.write_text("".join(f"{k}\t{c[2].rstrip()}\n" for k, c in rows.items()), encoding="utf-8", newline="\n")
        small = ROOT / f"work/tl/minor_{path.stem}.tsv"
        small.write_text("".join(f"{c[0].strip('`')}\t{c[2].rstrip()}\n" for c in minor), encoding="utf-8", newline="\n")
        said = re.search(r"Assessment\W*\n+(.*)", path.read_text(encoding="utf-8"))
        print(f"{path.stem}: {len(rows)} to fix, {len(minor)} minor; {said[1][:200] if said else 'NO ASSESSMENT'}")
        for line in odd:
            print(f"  by hand: {line[:240]}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2 or sys.argv[1] not in ("batch", "story", "fixes"):
        sys.exit(__doc__)
    if sys.argv[1] == "fixes":
        return fixes(sys.argv[2:])
    jobs = {"batch": batch, "story": story}[sys.argv[1]](sys.argv[2:])
    failed = 0
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(lambda j: ask(*j), jobs):
            print(line, flush=True)
            failed += "FAILED" in line or "timed out" in line
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
