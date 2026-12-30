"""Phase 2 one-command verification: cold-boot warps (all scenes + edited saves), string viewer, and unit tests.

    python -X utf8 tools/debug/verify.py [--no-resume] [--jobs 3]
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from paths import ROOT  # noqa: E402

PY = [sys.executable, "-X", "utf8"]


def run_step(label, cmd):
    print(f"=== {label} ===", flush=True)
    r = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        sys.exit(f"FAILED: {label} (exit {r.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()

    regen_cmd = PY + [
        "tools/debug/warp.py", "regen", "tools/debug/scenes.tsv",
        "--out", "work/states", "--jobs", str(a.jobs), "--make-test-saves",
    ]
    if not a.no_resume:
        regen_cmd.append("--resume")
    run_step("warp.py regen + edited save cases", regen_cmd)

    run_step("msgview.py string viewer", PY + [
        "tools/debug/msgview.py",
        "--state", "work/states/ep0_10001.ppst",
        "--out", "work/qa/msgview_check",
        "--ids", "10001:0,20001:0,30102:0",
        "--text", "ASCII proportional check: The quick brown fox!",
        "--sheet", "--verify-distinct",
    ])

    run_step("tools/check.py", PY + ["tools/check.py"])
    print("PHASE 2 VERIFY OK")


if __name__ == "__main__":
    main()
