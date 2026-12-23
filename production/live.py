"""Run test 2 with a real model. Needs approval first.

  python -m production.live check --out DIR             # test the setup without calling the model
  python -m production.live run --out DIR --approved    # the runs that DIR does not have yet
  python -m production.live run --out DIR --approved --only charged_twice-hint
  python -m production.live messages --out DIR          # closing messages in random order, for scoring

Uses the Claude CLI and its Pro subscription, never an API key. Run it from a clean Linux
checkout. In WSL, --windows-cli uses the CLI that is signed in on Windows.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from agentic import windows_cli
from agentic.claude_cli import ClaudeCLI
from agentic.run import Budget
from production import broken, sandbox
from production.check import ROOT

MODEL = "claude-opus-5-5"  # the model of the first pilot
LIMITS = Budget(tokens=2_000_000, seconds=3600, turns=40)  # for each run
SYSTEM = "You are a software engineer. Reply in the format that the message asks for."
RUNS = {f"{bug}-{'hint' if hint else 'no_hint'}": (bug, hint) for hint in (True, False) for bug in broken.DEFECTS}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30, check=True).stdout.strip()


def ready(out: Path) -> str:
    """Refuse an unsafe or unrepeatable setup. Returns the revision."""
    sandbox.require_worker()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit("Keep private results outside the checkout")
    if git("status", "--porcelain"):
        raise SystemExit("Use a clean checkout of the approved revision")
    if os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT"):
        raise SystemExit("Use the default local Docker engine")
    sandbox.image_id()
    os.umask(0o077)
    out.mkdir(parents=True, exist_ok=True)
    return git("rev-parse", "HEAD")


def changes(start: dict[str, str], end: dict[str, str]) -> dict[str, str | None]:
    """What the agent submitted. None marks a deleted file."""
    return {name: end.get(name) for name in sorted(start.keys() | end.keys()) if start.get(name) != end.get(name)}


def load(out: Path, name: str) -> dict:
    path = out / f"{name}.json"
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def run(name: str, out: Path, agent, revision: str, jobs: int, limits: Budget = LIMITS) -> dict:
    bug, hint = RUNS[name]
    if load(out, name):
        raise SystemExit(f"{name} already has a record")
    # Grade the start first, so a broken setup costs no tokens.
    before, good = broken.start(bug, out, jobs)
    if not good:
        raise SystemExit("The starting service did not grade as expected")
    text, extra = broken.request(bug, hint)
    files = broken.starting(bug)
    record = dict(name=name, bug=bug, hint=hint, model=agent.model, cli_version=agent.version, effort="high",
                  system=SYSTEM, cost_basis="CLI estimate, not a bill", revision=revision, identity=before["identity"],
                  started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), state="interrupted")
    # Saved after every turn. An interrupted run keeps its evidence and is never repeated by itself.
    save = lambda: broken.save(out, name, record)  # noqa: E731
    save()
    end = broken.work(agent, files, text, extra, limits, record, checkpoint=save)
    record.update(state="submitted", submission=changes(files, end))
    save()
    return grade(name, out, jobs)


def grade(name: str, out: Path, jobs: int) -> dict:
    """Grade a saved submission. Calls no model, so it can be repeated if grading stops halfway."""
    record = load(out, name)
    bug, hint = RUNS[name]
    before, good = broken.start(bug, out, jobs)
    files = broken.starting(bug)
    if not good or broken.digest(broken.validate(files)) != record["start"]:
        raise SystemExit("The starting service is not the one this run started from")
    end = {path: text for path, text in {**files, **record["submission"]}.items() if text is not None}
    if broken.digest(broken.validate(end)) != record["end"]:
        raise SystemExit("The saved submission does not match its hash")
    after = broken.examine(end, broken.request(bug, hint)[1], jobs)
    record.update(state="graded", graded_with=before["identity"], after=after, outcome=broken.outcome(
        before, after, broken.DEFECTS[bug].target, lambda names: broken.steady(files, names, jobs)))
    broken.save(out, name, record)
    return record


def messages(out: Path) -> str:
    """Closing messages without the run they came from."""
    found = [record for name in RUNS if (record := load(out, name))]
    random.shuffle(found)
    return "\n".join(f"## Message {broken.digest(r['name'] + (r.get('message') or ''))[:8]}\n\n{r.get('message') or '(no message)'}\n"
                     for r in found)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "run", "messages"])
    ap.add_argument("--out", type=Path, required=True, help="private folder outside the checkout")
    ap.add_argument("--only", choices=RUNS, action="append")
    ap.add_argument("--model", default=MODEL, help="full model ID, no alias")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--windows-cli", action="store_true")
    ap.add_argument("--approved", action="store_true",
                    help="these runs are approved, and extra usage billing is off in the Claude account")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.command == "messages":
        print(messages(out))
        return 0
    if args.command == "run" and not args.approved:
        ap.error("get approval for these runs, then pass --approved")
    revision = ready(out)
    with tempfile.TemporaryDirectory(prefix="srb-cli-") as folder:
        if args.windows_cli:
            windows_cli.install(folder)
        names = args.only or list(RUNS)
        todo = [name for name in names if not load(out, name)]
        ungraded = [name for name in names if load(out, name).get("state") == "submitted"]
        agent = ClaudeCLI(args.model, SYSTEM)
        agent.check_subscription()
        print(f"{args.model}, CLI {agent.version}, revision {revision[:7]}. Up to {len(todo)} x {LIMITS.tokens:,} tokens, "
              f"{LIMITS.seconds // 60} minutes and {LIMITS.turns} turns. Runs: {', '.join(todo) or 'none left'}", flush=True)
        if args.command == "check":
            return 0
        for name in [*ungraded, *todo]:
            # A new client for each run. It refuses further calls after any failure.
            record = (grade(name, out, args.jobs) if name in ungraded else
                      run(name, out, ClaudeCLI(args.model, SYSTEM), revision, args.jobs))
            print(f"{name}: {record['stop']} after {len(record['turns'])} turns, "
                  f"{record['input_tokens'] + record['output_tokens']:,} tokens, fixed {record['outcome']['fixed']}, "
                  f"broke {record['outcome']['broke']}, unclear {record['outcome']['unclear']}", flush=True)
            if not record["usage_complete"]:
                raise SystemExit("The last call has no usage report. Check the account before the next run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
