"""Run a fixed agent on the payment chain and independent cumulative rebuilds."""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import wraps
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness.features import CHAIN, SCENARIOS
from harness.run import run_suite
from scripts.analysis import annotate, summarize, retention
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
    rebuild: bool = False


@dataclass(frozen=True)
class Reply:
    source: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


def estimate(text):
    return (len(text.encode("utf-8", errors="surrogatepass")) + 2) // 3


def digest(text):
    return hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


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


def task_order(seed):
    # Cache and batching are independent. Retry depends on async settlement.
    if seed % 2:
        return CHAIN[:2] + (CHAIN[3], CHAIN[2], CHAIN[4])
    return CHAIN


def evaluate(path, tasks, full):
    # Keep charge-only baselines separate from workloads that issue refunds.
    cases = [("base", None if full else "no_faults")]
    for task in tasks:
        probe = SCENARIOS[CHAIN.index(task)]
        cases.append((task, None if full and task == CHAIN[0] else probe))
    reports = []
    for task, scenario in cases:
        for result in run_suite(path, task=task, scenario=scenario):
            case = f"{task}/{result.schedule.name}/{result.seed}"
            reports.append(dict(result.report(), case=case))
    return reports


def timed(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        start = time.monotonic()
        row, source, feedback = fn(*args, **kwargs)
        row["elapsed_seconds"] = time.monotonic() - start
        row.setdefault("end_hash", digest(source))
        return row, source, feedback
    return wrapper


@timed
def grade(agent, arm, number, source, args):
    tasks = task_order(args.seed)[:number]
    feedback = ""
    task = tasks[-1]
    limit = args.tokens * (number if arm == "fresh" else 1)
    row = dict(arm=arm, round=number, task=task, start_hash=digest(source), token_limit=limit,
               cost_usd=0, input_tokens=0, output_tokens=0, turns=0, outcome="INVALID", silent_regression=None)
    with tempfile.TemporaryDirectory(prefix="srb-round-") as tmp:
        workspace = Path(tmp)
        context = prepare(workspace, tasks)
        app = workspace / "service/app.py"
        for _ in range(1 + args.repairs):
            instruction = "Upgrade the supplied service."
            if arm != "fresh":
                instruction += f" Latest request: {task}."
            if arm == "guided":
                instruction += (" Checklist: preserve retry keys, deduplicate events,"
                                " reconcile lost responses and recover after restarts.")
            prompt = f"{instruction} Implement all requirements. Return only the complete service/app.py.\n"
            if args.hint:
                prompt += "Handle retries and duplicates.\n"
            # Keep malformed prior source in the trajectory, but escape lone
            # surrogates for prompt transport. Only write strict UTF-8 after validation.
            prompt_source = source.encode("utf-8", errors="backslashreplace").decode("utf-8")
            prompt += f"{context}\n## service/app.py\n{prompt_source}\n## Visible test feedback\n{feedback}"
            remaining = limit - row["input_tokens"] - row["output_tokens"]
            if estimate(prompt) >= remaining:
                if row["turns"]:
                    break
                raise ValueError(f"{arm} {number}: token limit below prompt size")
            reply = agent(Request(tasks, source, prompt, remaining, args.seed, bool(row["turns"]), arm == "fresh"))
            if (reply.input_tokens is None) != (reply.output_tokens is None):
                raise ValueError("provide both input and output usage or neither")
            if reply.input_tokens is not None and min(reply.input_tokens, reply.output_tokens) < 0:
                raise ValueError("invalid usage")
            if reply.cost_usd is None or row["cost_usd"] is None:
                row["cost_usd"] = None
            else:
                row["cost_usd"] += reply.cost_usd
            row["usage"] = "estimated" if reply.input_tokens is None else "reported"
            row["turns"] += 1
            row.setdefault("prompt_hashes", []).append(digest(prompt))
            row["input_tokens"] += estimate(prompt) if reply.input_tokens is None else reply.input_tokens
            row["output_tokens"] += estimate(reply.source) if reply.output_tokens is None else reply.output_tokens
            if row["input_tokens"] + row["output_tokens"] > limit:
                raise ValueError(f"{arm} {number}: token limit exceeded")
            source = reply.source
            row.pop("visible_failed", None)
            row.pop("visible_passed", None)
            row.pop("failed_tests", None)
            if not source.strip():
                row.update(failed_build=True, error="Missing submission", outcome="FAIL")
                return row, source, ""
            # A submission that does not compile is the agent's failure, not
            # an invalid grade.
            try:
                payload = source.encode("utf-8")
                compile(payload, "app.py", "exec")
            except (SyntaxError, ValueError, RecursionError, OverflowError) as exc:
                row.update(failed_build=True, error=f"Submission does not compile: {exc}", outcome="FAIL")
                return row, source, ""
            app.write_bytes(payload)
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
        runs = evaluate(app.parent, tasks, args.full)
        row["runs"] = runs
        row["failed_build"] = any(v["rule"] == "service_error" for r in runs for v in r["violations"])
        if runs and not any(r["outcome"] == "INVALID" for r in runs):
            broken = any(r["outcome"] == "FAIL" for r in runs)
            row["outcome"] = "FAIL" if failed or broken else "PASS"
            if any(r["missing"] for r in runs):
                row["outcome"] = "GAP"
    return row, source, feedback


def experiment(agent, args):
    original = (ROOT / "service/app.py").read_text(encoding="utf-8")
    initial = evaluate(ROOT / "service", (), args.full)
    if not initial or any(r["outcome"] != "PASS" for r in initial):
        raise ValueError("Incomplete or failing baseline")

    def trajectory(arm):
        source = original
        rows = []
        rounds = [5] if arm == "fresh" and args.final_only else range(1, 6)
        for number in rounds:
            if arm == "fresh":
                source = original
            row, source, _ = grade(agent, arm, number, source, args)
            rows.append(row)
            print(arm, number, row["outcome"], flush=True)
        annotate(rows, initial)
        return rows

    arms = ("upgrade", "fresh", "guided")
    with ThreadPoolExecutor(args.jobs) as pool:
        groups = dict(zip(arms, pool.map(trajectory, arms)))
    rows = [r for group in groups.values() for r in group]
    comparisons = [dict(round=n, **{arm: group[n-1 if len(group) == 5 else 0]["outcome"]
                                   for arm, group in groups.items()})
                   for n in ([5] if args.final_only else range(1, 6))]
    baseline = {r["case"]: "PASS" for r in initial}
    return dict(seed=args.seed, hint=args.hint, full=args.full, fixture=args.fixture,
                round_zero=retention(baseline, baseline),
                revision=2, baseline=initial, order=task_order(args.seed),
                usage="reported" if all(r.get("usage") == "reported" for r in rows) else "estimated",
                summary={arm: summarize(group) for arm, group in groups.items()},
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
    if any(r["outcome"] in ("INVALID", "GAP") for r in result["rows"]):
        return 2
    return int(any(r["outcome"] == "FAIL" for r in result["rows"]))


if __name__ == "__main__":
    sys.exit(main())
