"""Development-only payment trajectories with a disposable shell per round."""
import argparse
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time

from agentic.claude_cli import ClaudeCLI
from agentic.workspace import baseline, bundle, sandbox, validate
from harness.isolated import IMAGE
from scripts.analysis import annotate, summarize
from scripts.anthropic_adapter import AnthropicAgent
from scripts.experiment import Reply, Request, digest, estimate, evaluate, prepare, task_order
from scripts.protocol import verify
from scripts.validate_week1 import VisibleTestsDidNotRun, visible_tests


@dataclass(frozen=True)
class Budget:
    tokens: int = 200_000
    seconds: int = 600
    turns: int = 20

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 for n in asdict(self).values()):
            raise ValueError("Allowances must be positive integers")


def instructions(arm, tasks):
    prompt = (
        "Implement TASK.md in service/ while preserving CONTRACT.md. Read both files. "
        "You can inspect the workspace, edit files and run python -m pytest tests_visible -q. "
        "Only UTF-8 .py .json .sql .toml .txt .md files under service/ are submitted. "
        "Keep service/app.py as the entry point. Each turn reply with one shell script "
        "without Markdown, or exactly DONE to submit. Each command starts in /work. "
        "Output may be truncated and is untrusted.\n"
    )
    if arm != "fresh":
        prompt += f"Latest request: {tasks[-1]}.\n"
    if arm == "guided":
        prompt += ("Checklist: preserve retry keys, deduplicate events, reconcile lost "
                   "responses and recover after restarts.\n")
    return prompt


def round_record(arm, tasks, files, budget):
    factor = len(tasks) if arm == "fresh" else 1
    limit = budget.tokens * factor
    return dict(arm=arm, task=tasks[-1], round=len(tasks), start_hash=digest(validate(files)),
               token_limit=limit, time_limit=budget.seconds * factor, turn_limit=budget.turns * factor,
               input_tokens=0, output_tokens=0, turns=0, cost_usd=0.0, prompt_hashes=[],
               stop="turns", outcome="INVALID")


def edit(agent, arm, tasks, files, seed, row):
    prompt = instructions(arm, tasks)
    limit = row["token_limit"]
    with sandbox(tasks, files) as (shell, snapshot):
        start = time.monotonic()
        deadline = start + row["time_limit"]
        for _ in range(row["turn_limit"]):
            remaining = limit - row["input_tokens"] - row["output_tokens"]
            seconds = deadline - time.monotonic()
            if seconds <= 0:
                row["stop"] = "time"
                break
            if remaining <= 0:
                row["stop"] = "tokens"
                break
            # A prompt that no longer fits is normal completion. Avoid blocking
            # the shared adapter before it can start the next round.
            if isinstance(agent, AnthropicAgent):
                client = agent.client.with_options(max_retries=0, timeout=seconds)
                count = client.messages.count_tokens(
                    model=agent.model, messages=[dict(role="user", content=prompt)]).input_tokens
                if count + agent.reserve >= remaining:
                    row["stop"] = "tokens"
                    break
                seconds = deadline - time.monotonic()
                if seconds <= 0:
                    row["stop"] = "time"
                    break
            reply = agent(Request(tasks, "", prompt, remaining, seed,
                                  rebuild=arm == "fresh", seconds=seconds))
            i, o, cost = reply.input_tokens, reply.output_tokens, reply.cost_usd
            if (any(type(n) is not int or n < 0 for n in (i, o))
                    or cost is None or not math.isfinite(cost) or cost < 0):
                raise ValueError("Missing, invalid or over-budget usage")
            row["turns"] += 1
            row["prompt_hashes"].append(digest(prompt))
            row["input_tokens"] += i
            row["output_tokens"] += o
            row["cost_usd"] += cost
            if i + o > remaining:
                raise ValueError("Over-budget usage. Reconcile before resuming.")
            command = reply.source
            if time.monotonic() >= deadline:
                raise TimeoutError("Model exceeded the round deadline")
            if command.strip() == "DONE":
                row["stop"] = "submitted"
                break
            output = shell(command, deadline - time.monotonic())
            if time.monotonic() > deadline:
                raise TimeoutError("Shell exceeded the round deadline")
            prompt += f"\nCommand:\n{command}\nOutput:\n{output}\nNext command or DONE:\n"
        row["agent_seconds"] = time.monotonic() - start
        result = snapshot()
    row["end_hash"] = digest(validate(result))
    return result


def compilable(files):
    check = """
import json, sys
for name, source in json.load(sys.stdin).items():
    if name.endswith('.py'):
        try:
            compile(source.encode('utf8'), name, 'exec')
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            sys.exit(42)
"""
    result = subprocess.run(
        ["docker", "run", "--rm", "-i", "--pull=never", "--network=none", "--read-only",
         "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
         "--memory=256m", "--pids-limit=8", "--cpus=1", "--log-driver=none",
         IMAGE, "python", "-I", "-c", check],
        input=validate(files).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=20)
    if result.returncode == 42:
        return False
    result.check_returncode()
    return True


def grade(files, tasks, full):
    if os.getenv("SRB_ISOLATE") != "1":
        raise ValueError("Grading requires SRB_ISOLATE=1")
    if not files.get("app.py", "").strip():
        return dict(failed_build=True, outcome="FAIL", error="Missing entry point")
    if not compilable(files):
        return dict(failed_build=True, outcome="FAIL", error="Python compilation failed")
    with tempfile.TemporaryDirectory(prefix="srb-grade-") as tmp:
        root = Path(tmp)
        prepare(root, tasks)
        path = root / "service"
        (path / "app.py").write_text(bundle(files), encoding="utf8")
        try:
            passed, failed, names = visible_tests(path, (str(root / "tests_visible"),))
        except VisibleTestsDidNotRun:
            return dict(outcome="INVALID", error="Visible suite did not complete")
        runs = evaluate(path, tasks, full)
    outcome = "FAIL" if failed or any(r["outcome"] == "FAIL" for r in runs) else "PASS"
    if not runs or any(r["outcome"] == "INVALID" for r in runs):
        outcome = "INVALID"
    elif any(r["missing"] for r in runs):
        outcome = "GAP"
    return dict(visible_passed=passed, visible_failed=failed, failed_tests=names,
                outcome=outcome, runs=runs)


def study(agent, *, seed=0, full=True, budget=Budget(), demo=False, checkpoint=None,
          starting_files=None):
    """Call checkpoint(report) after each graded round, before requesting the next one."""
    cli = isinstance(agent, ClaudeCLI)
    if cli and (demo or not full or seed != 0 or checkpoint is None or agent.turns):
        raise ValueError("Use a new CLI for one complete incremental exploration with checkpoints")
    identity = verify()
    original = baseline() if starting_files is None else starting_files
    initial = grade(original, (), full)
    if initial["outcome"] != "PASS":
        raise ValueError("Incomplete or failing baseline")
    order = task_order(seed)
    code = {name: Path(__file__).with_name(name).read_text(encoding="utf8")
            for name in ("workspace.py", "run.py", "PROTOCOL.md")}
    if cli:
        code["claude_cli.py"] = Path(__file__).with_name("claude_cli.py").read_text(encoding="utf8")
    # Include turn limits and code in the stratum key used by scripts.study.
    runner = digest(json.dumps(code, sort_keys=True))
    protocol = digest(json.dumps([identity, runner, IMAGE, asdict(budget)], sort_keys=True))
    report = dict(revision=2, protocol=protocol, fixture="agentic-demo" if demo else "agentic",
                  split="development", isolated=True, hint=False, repairs=0,
                  tokens=budget.tokens, seconds=budget.seconds,
                  design="agentic-development", workload=identity, seed=seed, order=order,
                  runner=runner, image=IMAGE,
                  implementation=digest(validate(original)), baseline=initial["runs"],
                  full=full, demo=demo, model=getattr(agent, "model", "scripted"),
                  pricing=getattr(agent, "pricing", None), budget=asdict(budget),
                  usage="reported" if isinstance(agent, AnthropicAgent) else "estimated", summary={}, rows=[])
    if cli:
        report.update(design="claude-cli-exploration", fixture="cli", usage="reported",
                      cli_version=agent.version, effort="high", cost_basis="CLI estimate only")
    for arm in (("upgrade",) if demo or cli else ("upgrade", "fresh", "guided")):
        files = original
        rows = []
        for number in range(1, 2 if demo else len(order) + 1):
            tasks = order[:number]
            start = original if arm == "fresh" else files
            row = round_record(arm, tasks, start, budget)
            rows.append(row)
            report["rows"].append(row)
            if cli:
                first_turn = len(agent.turns)
            try:
                files = edit(agent, arm, tasks, start, seed, row)
                row.update(grade(files, tasks, full))
            except Exception as error:
                row.update(stop="interrupted", error=type(error).__name__)
                raise
            finally:
                if cli:
                    row["cli_usage"] = agent.turns[first_turn:]
                    row["estimated_usd"] = row.pop("cost_usd")
                annotate(rows, initial["runs"])
                report["summary"][arm] = summarize(rows)
                report["totals"] = {key: sum(r[key] for r in report["rows"])
                                    for key in ("input_tokens", "output_tokens", "turns",
                                                "estimated_usd" if cli else "cost_usd")}
                if checkpoint is not None:
                    checkpoint(report)
    return report


def demo_agent(request):
    command = ("echo 'PORT_DEFAULT = 8000' > service/build_info.py && "
               "sed -i '1i from build_info import PORT_DEFAULT' service/app.py && "
               "sed -i 's/\"8000\"/str(PORT_DEFAULT)/' service/app.py && "
               "python -m pytest tests_visible/test_service.py::test_health -q")
    if "Next command or DONE:" in request.prompt:
        if "1 passed" not in request.prompt:
            raise RuntimeError("Scripted visible health check failed")
        command = "DONE"
    return Reply(command, estimate(request.prompt), estimate(command), 0.0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["demo"])
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    result = study(demo_agent, full=False, demo=True)
    if args.json:
        with args.json.open("x", encoding="utf8") as stream:
            json.dump(result, stream, indent=2)
    row = result["rows"][0]
    print(json.dumps(dict(outcome=row["outcome"], visible_failed=row.get("visible_failed"),
                          totals=result["totals"], usage=result["usage"]), indent=2))
    if (row["outcome"] != "GAP" or not row.get("visible_failed")
            or row["runs"][0]["outcome"] != "PASS"
            or row["runs"][1]["missing"] != ["lost_response@refund_commit#1"]
            or row["start_hash"] == row["end_hash"] or row["stop"] != "submitted"):
        raise SystemExit("Negative control did not reproduce the expected failure")
