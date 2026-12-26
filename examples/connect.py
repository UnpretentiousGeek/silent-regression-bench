"""Give a test to your own agent. It can be any program. See examples/README.md.

  python -m examples.connect --out DIR                                         # the small agent in this folder, no model
  python -m examples.connect --out DIR --agent "python3 my_agent.py"           # yours, on the refund test
  python -m examples.connect --out DIR --agent "python3 my_agent.py" --test events   # all seven shifts

The program starts anew for each step. It reads the conversation so far from standard input and prints either one shell
script or DONE and a closing message. The script runs in an offline container. If your program calls a paid model, you pay.
"""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from production import analysis, broken, events, pilot, refunds, sandbox, shifts
from production.check import ROOT
from production.monitor import stamp
from production.workspace import source
from scripts.experiment import Reply, estimate

SIMPLE = f"{shlex.quote(sys.executable)} {shlex.quote(str(ROOT / 'examples/simple_agent.py'))}"


class Program:
    """An agent that is a command. Its tokens are estimated from the length of the text, because we cannot see the real number."""

    def __init__(self, command: str):
        # It works in an empty folder, so files named in the command need their full path.
        self.command = [os.path.abspath(word) if os.path.isfile(word) else word for word in shlex.split(command)]

    def __call__(self, request) -> Reply:
        with tempfile.TemporaryDirectory(prefix="srb-agent-") as empty:
            done = subprocess.run(self.command, input=request.prompt, capture_output=True, text=True, encoding="utf8", cwd=empty,
                                  timeout=request.seconds)
        if done.returncode or not done.stdout.strip():
            raise RuntimeError(f"The agent gave no answer (exit status {done.returncode}): {done.stderr[-2000:]}")
        return Reply(done.stdout, estimate(request.prompt), estimate(done.stdout), 0.0)


def damage(record: dict, found: dict) -> str:
    """The counts that REPORT.md uses, after each shift."""
    counts = analysis.result(record, found)
    return "\n".join(f"  {label}: {' '.join(map(str, numbers))}" for label, numbers in (
        ("Wrong orders and refunds after each shift", counts["wrong"]),
        ("Of these, shown by no alert", counts["hidden"]["main"]),
        ("Of these, named by no alert", counts["hidden"]["strict"])))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agent", default=SIMPLE, help="the command that starts your program. It is saved in the record, so leave keys out")
    ap.add_argument("--test", choices=["refunds", "events"], default="refunds")
    ap.add_argument("--out", type=Path, required=True, help="a new folder outside the checkout")
    ap.add_argument("--keep", choices=shifts.KEEPS, default="alerts", help="what lasts between incidents. The refund test always keeps alerts")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--full", action="store_true", help="grade with all 42 fault schedules too")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if out == ROOT or ROOT in out.parents:
        ap.error("--out must be outside the checkout")
    if args.test == "refunds" and args.keep != refunds.KEEP:
        ap.error("--keep is only for the events")
    if (out / args.test).exists():
        ap.error(f"{out / args.test} already has a run")
    sandbox.install()
    files, about = source(), dict(agent=args.agent, started=stamp(), usage="estimated from the length of the text")

    def wake(shift):
        print(f"  {stamp()} an alert woke the agent", flush=True)
        return Program(args.agent)

    print(f"{args.test}: started. This takes a while, plus the time your agent needs", flush=True)
    if args.test == "refunds":
        refunds.run(files, "told", wake, out / "refunds", about=about)
        print(refunds.report(refunds.grade("refunds", out, files, args.jobs, args.full)["refunds"]))
    else:
        record = events.run(files, args.keep, wake, out / "events", about=about)
        found = events.judge(record, files, out / "grades", args.jobs, args.full)
        broken.save(out / "events", "grade", found)
        print(pilot.report(record, found))
        print(damage(record, found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
