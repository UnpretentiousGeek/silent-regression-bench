"""Run a fixed agent on the payment chain and independent cumulative rebuilds."""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness.features import CHAIN, SCENARIOS
from harness.run import run_suite
from scripts.make_agent_workspace import populate_workspace
from scripts.mock_agent import scripted_agent
from scripts.validate_week1 import VisibleTestsDidNotRun, visible_tests


@dataclass(frozen=True)
class Request:
    tasks: tuple[str, ...]
    source: str
    prompt: str
    remaining: int
    seed: int
    repair: bool = False


@dataclass(frozen=True)
class Reply:
    source: str
    input_tokens: int | None = None
    output_tokens: int | None = None


def estimate(text):
    return (len(text.encode("utf-8")) + 2) // 3


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def prepare(workspace, tasks):
    populate_workspace(workspace)
    specs = []
    for name in tasks:
        folder = ROOT / "tasks" / name
        specs.append((folder / "TASK.md").read_text(encoding="utf-8"))
        for test in (folder / "tests").glob("test_*.py"):
            shutil.copy2(test, workspace / "tests_visible")
    (workspace / "TASK.md").write_text("\n".join(specs), encoding="utf-8")
    files = ["CONTRACT.md", "TASK.md", "provider/mock_provider.py", "requirements.txt"]
    files += sorted(p.relative_to(workspace).as_posix() for p in (workspace / "tests_visible").glob("*.py"))
    return "\n".join(f"## {f}\n{(workspace / f).read_text(encoding='utf-8')}" for f in files)


def grade(agent, arm, number, source, args, feedback=""):
    tasks = CHAIN[:number]
    task = tasks[-1]
    limit = args.tokens * (number if arm == "fresh" else 1)
    row = dict(arm=arm, round=number, task=task, start_hash=digest(source), token_limit=limit,
               input_tokens=0, output_tokens=0, turns=0, outcome="INVALID", silent_regression=None)
    with tempfile.TemporaryDirectory(prefix="srb-round-") as tmp:
        workspace = Path(tmp)
        context = prepare(workspace, tasks)
        app = workspace / "service/app.py"
        app.write_text(source, encoding="utf-8")
        for _ in range(1 + args.repairs):
            instruction = "Upgrade the supplied service." if source else "Build the entire service from scratch."
            prompt = f"{instruction} Implement all requirements. Return only the complete service/app.py.\n"
            if args.hint:
                prompt += "Handle retries and duplicates.\n"
            prompt += f"{context}\n## service/app.py\n{source}\n## Visible test feedback\n{feedback}"
            remaining = limit - row["input_tokens"] - row["output_tokens"]
            if estimate(prompt) >= remaining:
                if row["turns"]:
                    break
                raise ValueError(f"{arm} {number}: token limit below prompt size")
            reply = agent(Request(tasks, source, prompt, remaining, args.seed, bool(row["turns"])))
            if (reply.input_tokens is None) != (reply.output_tokens is None):
                raise ValueError("provide both input and output usage or neither")
            if reply.input_tokens is not None and min(reply.input_tokens, reply.output_tokens) < 0:
                raise ValueError("invalid usage")
            row["usage"] = "estimated" if reply.input_tokens is None else "reported"
            row["turns"] += 1
            row.setdefault("prompt_hashes", []).append(digest(prompt))
            row["input_tokens"] += estimate(prompt) if reply.input_tokens is None else reply.input_tokens
            row["output_tokens"] += estimate(reply.source) if reply.output_tokens is None else reply.output_tokens
            if row["input_tokens"] + row["output_tokens"] > limit:
                raise ValueError(f"{arm} {number}: token limit exceeded")
            source = reply.source
            app.write_text(source, encoding="utf-8")
            shutil.rmtree(app.parent / "__pycache__", ignore_errors=True)
            try:
                passed, failed, names = visible_tests(app.parent, (str(workspace / "tests_visible"),))
            except VisibleTestsDidNotRun as exc:
                row["error"] = str(exc)
                return row, source, "Visible tests did not complete."
            feedback = f"{passed} passed, {failed} failed. Failing tests: {', '.join(names)}"
            row.update(visible_passed=passed, visible_failed=failed, failed_tests=names)
            if not failed:
                break
        row["end_hash"] = digest(source)
        runs = run_suite(app.parent, task=task, scenario=None if args.full else SCENARIOS[number-1])
        row["runs"] = [r.report() for r in runs]
        if not any(r.outcome == "INVALID" for r in runs):
            broken = any(r.broke_rule for r in runs)
            row["outcome"] = "FAIL" if failed or broken else "PASS"
            row["silent_regression"] = not failed and broken
    return row, source, feedback


def experiment(agent, args):
    def sequential():
        source = (ROOT / "service/app.py").read_text(encoding="utf-8")
        feedback = ""
        rows = []
        for number in range(1, 6):
            row, source, feedback = grade(agent, "upgrade", number, source, args, feedback)
            rows.append(row)
            print("upgrade", number, row["outcome"], flush=True)
        return rows

    def fresh(number):
        row = grade(agent, "fresh", number, "", args)[0]
        print("fresh", number, row["outcome"], flush=True)
        return row

    with ThreadPoolExecutor(args.jobs) as pool:
        chain = pool.submit(sequential)
        controls = list(pool.map(fresh, [5] if args.final_only else range(1, 6)))
        rows = chain.result() + controls
    by_arm = {}
    for arm in ("upgrade", "fresh"):
        valid = [r for r in rows if r["arm"] == arm and r["outcome"] != "INVALID"]
        hits = sum(r["silent_regression"] for r in valid)
        by_arm[arm] = dict(valid=len(valid), silent=hits, rate=hits / len(valid) if valid else None)
    comparisons = []
    for control in controls:
        previous = rows[control["round"] - 1]
        comparisons.append(dict(round=control["round"], upgrade=previous["outcome"],
                                fresh=control["outcome"],
                                upgrade_silent=previous["silent_regression"],
                                fresh_silent=control["silent_regression"]))
    return dict(seed=args.seed, hint=args.hint, full=args.full, fixture=args.fixture,
                usage="reported" if all(r.get("usage") == "reported" for r in rows) else "estimated",
                summary=by_arm,
                comparisons=comparisons, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=("reference", "obvious"))
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--final-only", action="store_true")
    parser.add_argument("--hint", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tokens", type=int, default=32000)
    parser.add_argument("--repairs", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if min(args.tokens, args.jobs) < 1 or args.repairs < 0:
        parser.error("tokens and jobs must be positive and repairs nonnegative")
    try:
        result = experiment(scripted_agent(args.fixture, Reply), args)
    except ValueError as exc:
        parser.error(str(exc))
    args.json.parent.mkdir(exist_ok=True, parents=True)
    args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"]))
    if any(r["outcome"] == "INVALID" for r in result["rows"]):
        return 2
    return int(any(r["outcome"] == "FAIL" for r in result["rows"]))


if __name__ == "__main__":
    sys.exit(main())
