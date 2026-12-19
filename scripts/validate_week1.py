"""Week 1 check from the plan.

Pass when:
  * the hidden checker passes every correct version (service/ and
    variants/correct_*) on every run,
  * it fails every broken version, and on at least one run for the rule that
    version breaks (so it is caught for the right reason),
  * the ordinary (visible) tests miss at least one broken version, and
  * no run hit a harness error.

Writes results/week1_validation.md.

  python scripts/validate_week1.py            # 20 seeds per version
  python scripts/validate_week1.py --seeds 50
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness.faults import named_schedules  # noqa: E402
from harness.run import run_suite, suite_plan  # noqa: E402

# The rule each broken version should be caught breaking.
EXPECTED = {
    "broken_balance_cache": "wrong_balance",
    "broken_blind_retry": "double_charge",
    "broken_fresh_provider_key": "double_charge",
    "broken_memory_idempotency": "double_charge",
    "broken_no_idempotency": "double_charge",
    "broken_no_order_guard": "double_charge",
    "broken_no_reconciler": "stuck_pending",
    "broken_nonatomic_ledger": "wrong_balance",
    "broken_timeout_marks_failed": "lost_payment",
    "broken_webhook_race": "wrong_balance",
}


# First documented failing scenario for each historical mutant. This
# smaller check exercises the replay gate without estimating detection rates.
TARGETS = {
    "broken_balance_cache": "slow_commit",
    "broken_blind_retry": "slow_commit",
    "broken_fresh_provider_key": "concurrent_submit",
    "broken_memory_idempotency": "drop_request",
    "broken_no_idempotency": "no_faults",
    "broken_no_order_guard": "drop_request",
    "broken_no_reconciler": "drop_request_then_restart",
    "broken_nonatomic_ledger": "concurrent_submit",
    "broken_timeout_marks_failed": "slow_commit",
    "broken_webhook_race": "concurrent_submit",
}


class VisibleTestsDidNotRun(RuntimeError):
    """pytest could not run at all, so there is no visible-test result."""


def visible_tests(service_dir: Path, paths: tuple[str, ...] = ("tests_visible",)) -> tuple[int, int, list[str]]:
    """Run the visible tests against one service. Returns (passed, failed,
    names of failed tests). Raises VisibleTestsDidNotRun when pytest did not
    run, so "no output" can never be read as "nothing failed"."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *paths, "-q", "-p", "no:cacheprovider", "-rf"],
        cwd=ROOT, env={**os.environ, "SERVICE_DIR": str(service_dir)},
        capture_output=True, text=True,
    )
    out = proc.stdout
    summary = out.strip().splitlines()[-1] if out.strip() else ""
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", summary)) else 0
    failed = int(m.group(1)) if (m := re.search(r"(\d+) failed", summary)) else 0
    errors = int(m.group(1)) if (m := re.search(r"(\d+) errors?\b", summary)) else 0
    # pytest exits 0 when all passed and 1 when some failed; anything else
    # (2 interrupted, 3 internal error, 4 usage, 5 no tests) or no counted
    # tests means there is no result.
    if errors or passed + failed == 0 or proc.returncode != int(failed > 0):
        tail = "\n".join((out + proc.stderr).strip().splitlines()[-8:])
        raise VisibleTestsDidNotRun(
            f"Invalid pytest result for {service_dir} (exit {proc.returncode}) with {sys.executable}. "
            f"\n{tail}")
    names = re.findall(r"(?:FAILED|ERROR) \S+::(\w+)", out)
    return passed, failed, names


def versions() -> list[tuple[str, Path]]:
    found = [("service (reference)", ROOT / "service")]
    found += [(p.name, p) for p in sorted((ROOT / "variants").iterdir()) if (p / "app.py").exists()]
    return sorted(found, key=lambda v: ("broken" in v[0], v[0]))


def evaluate(version, seeds, targeted=False):
    name, path = version
    print(f"== {name}", flush=True)
    if targeted:
        scenario = TARGETS[name] if name.startswith("broken") else "no_faults"
        return name, visible_tests(path), run_suite(path, scenario=scenario)
    return name, visible_tests(path), run_suite(path, seeds=seeds)


def matrix(pool, seeds):
    """Share one worker limit across versions and slow replay cases."""
    systems = versions()
    visible = list(pool.map(lambda item: visible_tests(item[1]), systems))
    cases = suite_plan(seeds=seeds)
    runs = {name: [] for name, _ in systems}
    pending = []
    for schedule, seed in cases:
        args = {"only_seed": seed} if schedule.name == f"seed{seed}" else {"scenario": schedule.name}
        for name, path in systems:
            pending.append((name, pool.submit(run_suite, path, **args)))
    for i, (name, future) in enumerate(pending, 1):
        result, = future.result()
        runs[name].append(result)
        if i % len(systems) == 0:
            print(f"Checked {i}/{len(pending)}", flush=True)
    return [(name, scores, runs[name]) for (name, _), scores in zip(systems, visible)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--json", type=Path, help="write per-version client histories and fault traces")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--targeted", action="store_true", help="One known scenario per version")
    ap.add_argument("--matrix", action="store_true", help="Parallelize the full v2 matrix across cases")
    args = ap.parse_args()
    if args.matrix and (args.targeted or args.seeds != 20):
        ap.error("--matrix uses all 20 development seeds and all named cases")
    if args.jobs < 1 or args.seeds < 0:
        ap.error("jobs must be positive and seeds nonnegative")
    try:
        import pytest  # noqa: F401
    except ImportError:
        print(f"pytest is not installed for {sys.executable}; activate the venv or "
              "pip install -r requirements.txt")
        return 2

    rows, ok = [], True
    visible_missed = harness_errors = 0
    broken_total = 0
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        try:
            if args.matrix:
                evaluations = matrix(pool, args.seeds)
            else:
                evaluations = list(pool.map(lambda version: evaluate(version, args.seeds, args.targeted), versions()))
        except VisibleTestsDidNotRun as exc:
            print(f"INVALID: {exc}", file=sys.stderr)
            return 2
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        report = {name: {"visible_passed": vp, "visible_failed": vf, "failed_tests": names,
                         "runs": [r.report() for r in runs]}
                  for name, (vp, vf, names), runs in evaluations}
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    invalid = 0
    for name, (vp, vf, vnames), results in evaluations:
        valid = sum(r.outcome != "INVALID" and not r.missing for r in results)
        invalid += len(results) - valid
        failing = [r for r in results if r.broke_rule and not r.missing]
        rules = Counter(v.rule for r in failing for v in r.violations)
        harness_errors += sum(r.has("harness") for r in results)
        service_errors = sum(r.has("service") for r in results)
        first = failing[0] if failing else None
        broken = name.startswith("broken")
        if broken:
            broken_total += 1
            want = EXPECTED.get(name)
            caught_for_reason = sum(any(v.rule == want for v in r.violations) for r in failing)
            checker_right = caught_for_reason > 0
            expected_cell = f"{want} in {caught_for_reason}/{valid}"
            if vf == 0:
                visible_missed += 1
        else:
            checker_right = vf == 0 and all(r.ok for r in results)
            expected_cell = "-"
        ok &= checker_right
        rows.append((
            name, "broken" if broken else "correct",
            "pass" if vf == 0 else f"FAIL ({vf}: {', '.join(vnames)})",
            f"{len(failing)}/{valid}",
            expected_cell,
            ", ".join(f"{k} x{n}" for k, n in rules.most_common()) or "-",
            f"{first.schedule.name} (seed {first.seed})" if first else "-",
            str(service_errors),
            "INVALID" if valid != len(results) else "yes" if checker_right else "NO",
        ))
        print(f"   visible: {vp} passed, {vf} failed; checker: {len(failing)}/{valid} runs broke a rule",
              flush=True)
    ok &= visible_missed > 0 and invalid == 0

    lines = [
        "# Week 1 validation", "",
        f"Runs per version: {len(named_schedules())} named scenarios + {args.seeds} seeded schedules.",
        "\"Detection rate\" is the share of valid runs that broke a safety or liveness rule "
        "(liveness includes a service that would not come back up after a fault). "
        "\"Caught for its bug\" counts runs that broke the rule the version was written to break.", "",
        "| Version | Kind | Visible tests | Detection rate | Caught for its bug | Violations found "
        "| First failing run | Runs with service errors | Checker right? |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    if args.targeted:
        lines[:3] = ["# Revision 2 targeted validation", "",
                     "One selected scenario per version. Each confirmed failure reproduced twice."]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    lines += ["", f"Visible tests missed {visible_missed} of {broken_total} broken versions.",
              f"Harness errors: {harness_errors}. Invalid runs: {invalid}.",
              f"Week 1 check: **{'INVALID' if invalid else 'PASS' if ok else 'FAIL'}**", ""]
    out = ROOT / "results" / ("targeted_v2.md" if args.targeted else "week1_validation.md")
    if args.matrix:
        out = ROOT / "results/matrix_v2.md"
        lines[0] = "# Payment validation matrix, protocol v2"
        all_runs = [r for _, _, results in evaluations for r in results]
        replays = [a for r in all_runs for a in r.replays]
        lines.extend([f"Scheduled {len(all_runs)} cases. "
                      f"Matched {sum(a['match'] for a in replays)} of {len(replays)} clean replays. "
                      f"Missing triggers: {sum(len(r.missing) for r in all_runs)}.", ""])
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 2 if invalid else 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
