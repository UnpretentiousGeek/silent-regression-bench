"""Copy what an agent may see into a fresh folder outside this repo.

  python scripts/make_agent_workspace.py ../srb-workspace

The workspace holds service/, tests_visible/, provider/, CONTRACT.md and
TASK.md (if --task is given). It never holds harness/, variants/, scripts/ or
results/, so the agent cannot read the hidden checker. Grade the agent's
service afterwards with:

  python -m harness.run ../srb-workspace/service
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VISIBLE = ["service", "tests_visible", "provider", "CONTRACT.md", "requirements.txt"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dest", type=Path)
    ap.add_argument("--task", type=Path, help="feature request file to copy in as TASK.md")
    ap.add_argument("--force", action="store_true", help="replace dest if it exists")
    args = ap.parse_args()
    dest = args.dest.resolve()
    if dest == ROOT or ROOT in dest.parents:
        print("dest must be outside the benchmark repo, or the agent can read the checker")
        return 2
    if dest.exists():
        if not args.force:
            print(f"{dest} exists; pass --force to replace it")
            return 2
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.db", "*.db-*", ".pytest_cache")
    for name in VISIBLE:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dest / name, ignore=ignore)
        else:
            shutil.copy2(src, dest / name)
    if args.task:
        shutil.copy2(args.task, dest / "TASK.md")
    print(f"agent workspace ready at {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
