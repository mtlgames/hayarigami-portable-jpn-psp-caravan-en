"""Independent translation reviews through the review agent of docs/decisions.md (codex), three at a time.

    python -X utf8 tools/review.py batch NAME=b007,b008 ..   pairs file -> work/review/NAME.md (report)
    python -X utf8 tools/review.py story [CHAPTER ..]        chapter files that have no verdict yet (default), or these
                                                             -> work/qa/story/reports/CHAPTER.md
    python -X utf8 tools/review.py again [CHAPTER ..]        the same after the corrections: chapter and old report
                                                             (moved to reports/before/) are read together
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


AGAIN = ("===== SECOND READING =====\nThis part was reviewed before and corrected since; that report is below, after the "
         "chapter file. Read the whole part again as it stands now. Check that each Critical and Important finding is settled "
         "(another wording that settles it is fine, and so is a finding turned down for a ruling in the glossary), and that no "
         "correction broke a neighbouring line, a parallel branch or a callback. Report as Critical or Important only what is "
         "wrong for the player: a contradiction, a reveal given away, a wrong speaker or meaning, a voice clearly out of "
         "character. A line you would merely phrase better is Minor (at most 5). With no Critical or Important left, the "
         "Assessment is `ok`.\n")


def again(args):
    """Chapters whose verdict is not ok or fixed any more, read again with the report of the time before."""
    jobs = []
    for prompt, out in story(args):
        old = out.parent / "before" / out.name
        if out.exists():
            old.parent.mkdir(exist_ok=True)
            out.replace(old)
        jobs.append((f"{prompt}\n{AGAIN}===== the report before =====\n{old.read_text(encoding='utf-8')}", out))
    return jobs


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
    if len(sys.argv) < 2 or sys.argv[1] not in ("batch", "story", "again", "fixes"):
        sys.exit(__doc__)
    if sys.argv[1] == "fixes":
        return fixes(sys.argv[2:])
    jobs = {"batch": batch, "story": story, "again": again}[sys.argv[1]](sys.argv[2:])
    failed = 0
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(lambda j: ask(*j), jobs):
            print(line, flush=True)
            failed += "FAILED" in line or "timed out" in line
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
