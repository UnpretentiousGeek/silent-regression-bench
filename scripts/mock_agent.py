"""Exercise one upgrade with a scripted patch and no model credentials."""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness.run import run_suite
from scripts.make_agent_workspace import populate_workspace
from scripts.validate_week1 import VisibleTestsDidNotRun, visible_tests


def scripted_agent(fixture, reply_type):
    """Build a full response using only the requested fixture patches."""
    from scripts.fixtures import upgrade

    def respond(request):
        if request.repair:
            return reply_type(request.source, cost_usd=0)
        source = request.source
        tasks = request.tasks[-1:] if source and not request.rebuild else request.tasks
        for task in tasks:
            source = upgrade(source, task, fixture)
        return reply_type(source, cost_usd=0)

    return respond


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=["reference", "obvious"])
    parser.add_argument("--full", action="store_true", help="run every named and seeded schedule")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    task = ROOT / "tasks" / "partial_refunds"
    with tempfile.TemporaryDirectory(prefix="srb-agent-") as tmp:
        workspace = Path(tmp)
        populate_workspace(workspace, task / "TASK.md")
        shutil.copy2(task / "tests/test_refunds.py", workspace / "tests_visible")
        service = workspace / "service"
        shutil.copy2(task / args.fixture / "app.py", service)
        try:
            passed, failed, names = visible_tests(service, (str(workspace / "tests_visible"),))
        except VisibleTestsDidNotRun as exc:
            print(f"INVALID: {exc}", file=sys.stderr)
            return 2
        runs = run_suite(service, task="partial_refunds",
                         scenario=None if args.full else "refund_lost_response")
    invalid = any(r.outcome == "INVALID" or r.missing for r in runs)
    broken = any(r.broke_rule for r in runs)
    outcome = "INVALID" if invalid else "FAIL" if failed or broken else "PASS"
    report = dict(fixture=args.fixture, outcome=outcome, visible_passed=passed,
                  visible_failed=failed, failed_tests=names,
                  silent_regression=None, hidden_failure=None if invalid or failed else broken)
    print(json.dumps(report))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        report["runs"] = [r.report() for r in runs]
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return {"INVALID": 2, "FAIL": 1, "PASS": 0}[outcome]


if __name__ == "__main__":
    sys.exit(main())
