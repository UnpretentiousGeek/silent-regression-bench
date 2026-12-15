"""Copy what an agent may see into a fresh folder outside this repo.

  python scripts/make_agent_workspace.py                 # new folder in the temp dir
  python scripts/make_agent_workspace.py /path/to/dest --task feature.md

The workspace holds service/, tests_visible/, provider/, CONTRACT.md and
TASK.md (if --task is given). It never holds harness/, variants/, scripts/ or
results/. Grade the agent's service afterwards with:

  python -m harness.run <workspace>/service

Copying is not isolation: an agent with file access can still walk up the
directory tree and read this repo. Run the agent in a container or VM that
mounts only the workspace, or under a separate OS user that cannot read the
repo. See "Running an agent" in README.md.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VISIBLE = ["service", "tests_visible", "provider", "CONTRACT.md", "requirements.txt"]


def populate_workspace(dest: Path, task: Path | None = None):
    ignore = shutil.ignore_patterns("__pycache__", "*.db", "*.db-*", ".pytest_cache")
    for name in VISIBLE:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dest / name, ignore=ignore)
        else:
            shutil.copy2(src, dest / name)
    if task:
        shutil.copy2(task, dest / "TASK.md")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dest", type=Path, nargs="?",
                    help="where to create the workspace (default: a new folder in the temp dir)")
    ap.add_argument("--task", type=Path, help="feature request file to copy in as TASK.md")
    ap.add_argument("--force", action="store_true", help="replace dest if it exists")
    args = ap.parse_args()
    if args.dest is None:
        dest = Path(tempfile.mkdtemp(prefix="srb-workspace-"))
    else:
        dest = args.dest.resolve()
        if dest == ROOT or ROOT in dest.parents:
            print("dest must be outside the benchmark repo, or the agent can read the checker")
            return 2
        if dest.parent == ROOT.parent:
            print(f"dest is next to the repo ({ROOT.name}); an agent there finds it with `ls ..`. "
                  "Pick another location, or omit dest to use the temp dir.")
            return 2
        if dest.exists():
            if not args.force:
                print(f"{dest} exists; pass --force to replace it")
                return 2
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
    populate_workspace(dest, args.task)
    print(f"agent workspace ready at {dest}")
    print("Not isolated: run the agent in a container or as a user that cannot read "
          f"{ROOT}, or it can find the hidden checker.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
