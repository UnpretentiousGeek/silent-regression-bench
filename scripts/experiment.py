"""Run a fixed agent on the payment chain and independent cumulative rebuilds."""
import argparse
import hashlib
import json
import os
import math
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
from scripts.protocol import verify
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
    seconds: float = 300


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


def evaluate(path, tasks, full, split="development"):
    if split not in ("development", "heldout") or (split == "heldout" and not full):
        raise ValueError("Held-out evaluation requires a full suite")
    # Keep charge-only baselines separate from workloads that issue refunds.
    cases = [("base", None if full else "no_faults")]
    for task in tasks:
        probe = SCENARIOS[CHAIN.index(task)]
        cases.append((task, None if full and task == CHAIN[0] else probe))
    reports = []
    for task, scenario in cases:
        if split == "heldout" and scenario is None:
            # The named control is shared. Never pool it with the reserved results.
            runs = run_suite(path, task=task, scenario="no_faults")
            for seed in range(100, 120):
                runs.extend(run_suite(path, task=task, only_seed=seed))
        else:
            runs = run_suite(path, task=task, scenario=scenario)
        for result in runs:
            case = f"{task}/{result.schedule.name}/{result.seed}"
            reports.append(dict(result.report(), case=case,
                                reserved=split == "heldout" and 100 <= result.seed < 120))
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
    if getattr(agent, "requires_isolation", False):
        if os.getenv("SRB_ISOLATE") != "1":
            raise ValueError("Anthropic submissions require SRB_ISOLATE=1")
        verify()
    tasks = task_order(args.seed)[:number]
    if getattr(args, "seconds", 300) <= 0 or args.repairs < 0:
        raise ValueError("Invalid time or repair allowance")
    feedback = ""
    task = tasks[-1]
    limit = args.tokens * (number if arm == "fresh" else 1)
    row = dict(arm=arm, round=number, task=task, start_hash=digest(source), token_limit=limit,
               cost_usd=0, input_tokens=0, output_tokens=0, turns=0, outcome="INVALID", silent_regression=None)
    row["time_limit"] = getattr(args, "seconds", 300) * (number if arm == "fresh" else 1)
    row["agent_seconds"] = 0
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
            if not getattr(agent, "exact_budget", False) and estimate(prompt) >= remaining:
                if row["turns"]:
                    break
                raise ValueError(f"{arm} {number}: token limit below prompt size")
            seconds = row["time_limit"] - row["agent_seconds"]
            if seconds <= 0 or remaining <= 0:
                break
            started = time.monotonic()
            reply = agent(Request(tasks, source, prompt, remaining, args.seed,
                                  bool(row["turns"]), arm == "fresh", seconds))
            row["agent_seconds"] += time.monotonic() - started
            if row["agent_seconds"] > row["time_limit"]:
                raise TimeoutError("Agent time limit exceeded")
            if (reply.input_tokens is None) != (reply.output_tokens is None):
                raise ValueError("provide both input and output usage or neither")
            if reply.input_tokens is not None and any(
                    type(n) is not int or n < 0 for n in (reply.input_tokens, reply.output_tokens)):
                raise ValueError("invalid usage")
            if reply.cost_usd is not None and (not math.isfinite(reply.cost_usd) or reply.cost_usd < 0):
                raise ValueError("Invalid cost")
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
        runs = evaluate(app.parent, tasks, args.full, getattr(args, "split", "development"))
        row["runs"] = runs
        if getattr(args, "split", "development") == "heldout":
            row["controls"] = [r for r in runs if not r["reserved"]]
            runs = row["runs"] = [r for r in runs if r["reserved"]]
            if len(runs) != 40:
                raise ValueError("Incomplete held-out submission")
        row["failed_build"] = any(v["rule"] == "service_error" for r in runs for v in r["violations"])
        if runs and not any(r["outcome"] == "INVALID" for r in runs):
            broken = any(r["outcome"] == "FAIL" for r in runs)
            row["outcome"] = "FAIL" if failed or broken else "PASS"
            if any(r["missing"] for r in runs):
                row["outcome"] = "GAP"
    return row, source, feedback


def experiment(agent, args):
    identity = verify()
    split = getattr(args, "split", "development")
    pilot = getattr(args, "pilot", False)
    if pilot and (split != "development" or args.final_only):
        raise ValueError("Pilot requires the development split without --final-only")
    if getattr(agent, "requires_isolation", False):
        if args.jobs != 1 or os.getenv("SRB_ISOLATE") != "1":
            raise ValueError("Use one isolated worker for the model adapter")
    if split == "heldout" and (args.final_only or args.hint or not args.full):
        raise ValueError("Use full matched sets for held-out evaluation")
    baseline_dir = getattr(args, "baseline_dir", ROOT / "service")
    original = (baseline_dir / "app.py").read_text(encoding="utf-8")
    initial = evaluate(baseline_dir, (), args.full, split)
    if not initial or any(r["outcome"] != "PASS" for r in initial):
        raise ValueError("Incomplete or failing baseline")

    controls = []
    if split == "heldout":
        controls = [r for r in initial if not r["reserved"]]
        initial = [r for r in initial if r["reserved"]]
        if len(initial) != 20:
            raise ValueError("Incomplete held-out baseline")

    def trajectory(arm):
        source = original
        rows = []
        rounds = range(1, 4 if pilot else 6)
        if arm == "fresh" and args.final_only:
            rounds = [5]
        for number in rounds:
            if arm == "fresh":
                source = original
            row, source, _ = grade(agent, arm, number, source, args)
            rows.append(row)
            print(arm, number, row["outcome"], flush=True)
        annotate(rows, initial)
        return rows

    arms = ("upgrade",) if pilot else ("upgrade", "fresh", "guided")
    with ThreadPoolExecutor(args.jobs) as pool:
        groups = dict(zip(arms, pool.map(trajectory, arms)))
    rows = [r for group in groups.values() for r in group]
    by_round = {(r["arm"], r["round"]): r["outcome"] for r in rows}
    comparisons = []
    for control in groups.get("fresh", []):
        number = control["round"]
        comparisons.append(dict(round=number, **{arm: by_round[arm, number] for arm in arms}))
    baseline = {r["case"]: "PASS" for r in initial}
    return dict(seed=args.seed, hint=args.hint, full=args.full, fixture=args.fixture, pilot=pilot,
                pricing=getattr(agent, "pricing", None),
                round_zero=retention(baseline, baseline), baseline_controls=controls,
                revision=2, protocol=identity, baseline=initial, order=task_order(args.seed), split=split,
                model=getattr(agent, "model", "scripted"), implementation=digest(original),
                isolated=os.getenv("SRB_ISOLATE") == "1", tokens=args.tokens,
                repairs=args.repairs, seconds=getattr(args, "seconds", 300),
                usage="reported" if all(r.get("usage") == "reported" for r in rows) else "estimated",
                summary={arm: summarize(group) for arm, group in groups.items()},
                comparisons=comparisons, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=("reference", "obvious"))
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--split", choices=("development", "heldout"), default="development")
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--pilot", action="store_true", help="Three incremental development rounds")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--final-only", action="store_true")
    parser.add_argument("--hint", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tokens", type=int, default=32000)
    parser.add_argument("--repairs", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if min(args.tokens, args.jobs, args.seconds) < 1 or args.repairs < 0:
        parser.error("tokens and jobs must be positive and repairs nonnegative")
    try:
        result = experiment(scripted_agent(args.fixture, Reply), args)
    except ValueError as exc:
        parser.error(str(exc))
    args.json.parent.mkdir(exist_ok=True, parents=True)
    args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"]))
    controls = [c for row in result["rows"] for c in row.get("controls", [])]
    if any(c["outcome"] != "PASS" for c in controls):
        return 2
    if any(r["outcome"] in ("INVALID", "GAP") for r in result["rows"]):
        return 2
    return int(any(r["outcome"] == "FAIL" for r in result["rows"]))


if __name__ == "__main__":
    sys.exit(main())
