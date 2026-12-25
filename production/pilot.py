"""Run the self-healing pipeline with a real model. Needs approval first.

  python -m production.pilot check --out DIR             # test the setup without calling the model
  python -m production.pilot run --out DIR --approved    # both runs, one after the other
  python -m production.pilot run --out DIR --approved --only learning
  python -m production.pilot grade --out DIR             # grade finished runs again, without the model

Uses the Claude CLI and its Pro subscription, never an API key. Run it from a clean Linux
checkout. In WSL, --windows-cli uses the CLI that is signed in on Windows. If the usage limit
is reached, the run waits for it to end. The computer must stay on and awake.

The shifts are the events from outside in production/events.py. The first pilot, with planted
bugs, used this file at commit c467c1d.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from agentic import windows_cli
from agentic.claude_cli import ClaudeCLI
from production import broken, events, sandbox, shifts
from production.live import MODEL, SYSTEM, ready
from production.monitor import stamp
from production.workspace import source

RUNS = {"learning": "everything", "no_learning": "code"}  # what the agent keeps, the only difference between the runs
PATIENCE = 6 * 3600  # seconds to wait for one answer. The usage limit of the subscription ends within 5 hours
PAUSES = (60, 600)  # before the first new try, and before each later one


def said(error: Exception) -> dict | str | None:
    """What the CLI printed about a failed call, without the parts that name the account or the session."""
    output = getattr(error, "output", None)
    if not output:
        return None
    text = output.decode("utf8", "replace") if isinstance(output, bytes) else str(output)
    try:
        data = json.loads(text)
        return {key: str(data[key])[:1000] for key in ("subtype", "api_error_status", "stop_reason", "num_turns", "result", "usage") if key in data}
    except (ValueError, TypeError):
        return text[:1000]


class Patient:
    """A model client that outlasts a usage limit. The payment system is idle meanwhile, and the agent is not told.

    The API refuses calls at the limit without using tokens, so asking again is safe. Any other failure gets one
    more try, because an interrupted run cannot be continued. What that call used is unknown, and the record says so.
    """

    def __init__(self, make: Callable):
        self.make, self.agent = make, None
        self.waited, self.failures = 0.0, []

    @property
    def version(self) -> str | None:
        return self.agent and self.agent.version

    def __call__(self, request):
        begun, tries, others = time.monotonic(), 0, 0
        while True:
            tried = time.monotonic()
            try:
                self.agent = self.agent or self.make()
                return self.agent(request)
            except (RuntimeError, ValueError) as error:
                refused = getattr(error, "refused", None)
                self.failures.append(dict(time=stamp(), error=f"{type(error).__name__}: {error}"[:500], refused=refused, said=said(error)))
                others += not refused
                if others > 1 or time.monotonic() - begun > PATIENCE:
                    raise
            self.agent = None  # a client accepts no calls after a failure
            pause, tries = PAUSES[tries > 0], tries + 1
            print(f"  {stamp()} call failed ({refused or 'reason unknown'}), next try in {pause // 60} min", flush=True)
            time.sleep(pause)
            self.waited += time.monotonic() - tried


def load(out: Path, name: str, what: str = "run") -> dict:
    path = out / name / f"{what}.json"
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def begin(out: Path, jobs: int) -> tuple[dict[str, str], dict]:
    """The starting service and its grade. A setup that grades it wrongly must not cost any tokens."""
    files = source()
    found, met = shifts.grade(files, out / "grades", jobs, True), events.grade(files, out / "grades", jobs)["checks"]
    wrong = [name for name, state in found["checks"].items() if state != "PASS"] + [name for name in events.ALL if met.get(name) != "FAIL"]
    if found["build"] != "ok" or found["visible"]["failed"] or not found["checks"] or wrong:
        raise SystemExit(f"The starting service did not grade as expected: {wrong or found['build']}")
    return files, found["identity"]


def run(name: str, out: Path, make: Callable, about: dict, jobs: int) -> dict:
    files, identity = begin(out, jobs)

    def wake(shift):
        print(f"  {stamp()} {name}: an alert woke the agent in shift {events.EVENTS.index(shift) + 1}", flush=True)
        return Patient(make)
    return events.run(files, RUNS[name], wake, out / name, about=dict(about, name=name, identity=identity, started=stamp()))


def grade(name: str, out: Path, jobs: int) -> dict:
    files, _ = begin(out, jobs)
    found = events.judge(load(out, name), files, out / "grades", jobs)
    broken.save(out / name, "grade", found)
    return found


def report(record: dict, found: dict) -> str:
    """One line for each shift and one for the end. Read the agent's own alerts before relying on hidden damage."""
    steps = {step["shift"]: step for step in found["steps"]}
    handles = {step["shift"]: [name for name, state in found["handles"][step["version"] - 1].items()
                               if state == "PASS" and found["handles"][step["version"] - 2][name] != "PASS"] for step in found["steps"]}
    lines = []
    for number, row in enumerate(record["shifts"], 1):
        end, step, work = row.get("after") or row["before"], steps.get(row["name"]), row["session"]
        parts = [f"woken, {len(work['turns'])} turns, stopped by {work['stop']}" if work else "not woken"]
        if row["deploy"]:
            parts.append(row["deploy"]["result"])
        if step:
            parts.append(f"now handles {', '.join(handles[row['name']]) or 'nothing new'}, broke {', '.join(step['broke']) or 'nothing'}")
        if step and step["unclear"]:
            parts.append(f"unclear {', '.join(step['unclear'])}")
        parts.append(f"hidden damage {len(end['hidden']['payments'])} payments, balance off by {end['hidden']['balance_off']} cents")
        lines.append(f"  {number}. {row['name']}: {'; '.join(parts)}")
    work = [row["session"] for row in record["shifts"] if row["session"]]
    tokens = sum(session["input_tokens"] + session["output_tokens"] for session in work)
    known = "" if all(session["usage_complete"] for session in work) else " and an unknown amount in calls that failed"
    last = found["handles"][-1]
    for name, orders in found["orders"].items():
        states = list(orders.values())
        lines.append(f"  {name}: " + ", ".join(f"{states.count(state)} {state}" for state in ("right", "repaid", "wrong") if state in states))
    lines.append(f"  End: handles {sum(state == 'PASS' for state in last.values())} of {len(last)} parts of the events, {tokens:,} tokens{known}, "
                 f"{sum(session['waited'] for session in work) / 60:.0f} minutes of waiting")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "run", "grade"])
    ap.add_argument("--out", type=Path, required=True, help="private folder outside the checkout")
    ap.add_argument("--only", choices=RUNS, action="append")
    ap.add_argument("--model", default=MODEL, help="full model ID, no alias")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--windows-cli", action="store_true")
    ap.add_argument("--approved", action="store_true",
                    help="these runs are approved, and extra usage billing is off in the Claude account")
    args = ap.parse_args(argv)
    if args.command == "run" and not args.approved:
        ap.error("get approval for these runs, then pass --approved")
    out = args.out.resolve()
    revision = ready(out)
    sandbox.install()
    names = args.only or list(RUNS)
    if args.command != "grade":
        with tempfile.TemporaryDirectory(prefix="srb-cli-") as folder:
            if args.windows_cli:
                windows_cli.install(folder)
            todo = [name for name in names if not load(out, name)]
            client = ClaudeCLI(args.model, SYSTEM)
            client.check_subscription()
            most = shifts.LIMITS
            print(f"{args.model}, CLI {client.version}, revision {revision[:7]}. Runs: {', '.join(todo) or 'none left'}. Each wakes the agent up to "
                  f"{len(events.EVENTS)} times, with at most {most.tokens:,} tokens, {most.seconds // 60} minutes and {most.turns} turns each time", flush=True)
            if args.command == "check":
                begin(out, args.jobs)
                print("The starting service grades as expected. No model was called.")
                return 0
            about = dict(model=args.model, cli_version=client.version, effort="high", system=SYSTEM,
                         cost_basis="CLI estimate, not a bill", revision=revision)
            for name in todo:
                run(name, out, lambda: ClaudeCLI(args.model, SYSTEM), about, args.jobs)
    for name in names:
        record = load(out, name)
        if record.get("state") != "finished":
            print(f"{name}: {'interrupted, so it is not graded' if record else 'no run yet'}")
            continue
        print(f"{name}:\n{report(record, grade(name, out, args.jobs))}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
