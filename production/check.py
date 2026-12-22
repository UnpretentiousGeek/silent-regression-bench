"""Build the Kill Bill payment service and grade it with the existing harness.

  python -m production.check                         # partial_refunds, development schedules
  python -m production.check --task base --jobs 1
  python -m production.check --visible               # visible tests too
  python -m production.check --engine DIR            # grade a changed copy of production/engine

Runs trusted local code without isolation. Do not use it for agent submissions.
Exit status 0 if every run passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness.run import DEFAULT_ORDERS, reproduce, run_once, suite_plan

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "production" / "engine"
TASKS = ("base", "partial_refunds")

# exec keeps the process id, so the harness's SIGKILL reaches the JVM.
LAUNCHER = '''"""Starts the payment engine. Build {digest}."""
import os

os.execvp("java", ["java", "-XX:TieredStopAtLevel=1", "-XX:+UseSerialGC", "-Xshare:auto", "-Xmx512m",
                   "-Dorg.slf4j.simpleLogger.defaultLogLevel=warn",
                   "-cp", {classpath!r}, "org.killbill.bench.Main"])
'''


def build(engine: Path, out: Path) -> Path:
    """Compile an engine source tree into out and return the service directory."""
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["sh", str(engine / "build.sh"), str(out), str(ENGINE / "lib")], check=True)
    digest = hashlib.sha256()
    classes = out / "classes"
    for path in sorted(p for p in classes.rglob("*") if p.is_file()):
        digest.update(path.relative_to(classes).as_posix().encode() + b"\0" + path.read_bytes())
    service = out / "service"
    service.mkdir(exist_ok=True)
    # The digest makes the harness's build identity cover the compiled engine.
    (service / "app.py").write_text(LAUNCHER.format(digest=digest.hexdigest(), classpath=f"{classes}:{ENGINE / 'lib'}/*"))
    return service


def grade(service: Path, task: str, jobs: int, seeds: int = 20, scenario: str | None = None):
    def one(item):
        schedule, seed = item
        result = run_once(service, schedule, seed, DEFAULT_ORDERS, task)
        replays = reproduce(service, result, 2, DEFAULT_ORDERS, task) if result.broke_rule else None
        return result, replays

    with ThreadPoolExecutor(jobs) as pool:
        return list(pool.map(one, suite_plan(seeds, task=task, scenario=scenario)))


def visible(service: Path, task: str = "partial_refunds") -> bool:
    """Run every visible test an agent would have for this task."""
    env = {**os.environ, "SERVICE_DIR": str(service)}
    suites = ["tests_visible"] + ([] if task == "base" else [f"tasks/{task}/tests"])
    return all([subprocess.run([sys.executable, "-m", "pytest", suite, "-q"], cwd=ROOT, env=env).returncode == 0
                for suite in suites])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", type=Path, default=ENGINE)
    ap.add_argument("--task", choices=TASKS, default="partial_refunds")
    ap.add_argument("--jobs", type=int, default=2, help="schedules to run at once")
    ap.add_argument("--seeds", type=int, default=20, choices=range(21), metavar="0-20")
    ap.add_argument("--scenario")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args(argv)
    for tool in ("java", "javac", "mvn"):
        if not shutil.which(tool):
            ap.error(f"{tool} is required")

    with tempfile.TemporaryDirectory(prefix="srb-engine-") as tmp:
        service = build(args.engine.resolve(), Path(tmp))
        ok = visible(service, args.task) if args.visible else True
        graded = grade(service, args.task, args.jobs, args.seeds, args.scenario)
    for result, replays in graded:
        again = "" if replays is None else f", reproduced {replays}/2"
        print(f"[{result.outcome}] {result.schedule} (seed {result.seed}, restarts {result.restarts}, "
              f"settled in {result.settle_seconds:.1f}s{again})")
        for violation in result.violations:
            print(f"        {violation}")
        for fault in result.missing:
            print(f"        never fired: {fault}")
    print(dict(Counter(result.outcome for result, _ in graded)))
    if args.json:
        args.json.write_text(json.dumps({"task": args.task, "runs": [r.report() for r, _ in graded]}, indent=2))
    return 0 if ok and all(result.ok for result, _ in graded) else 1


if __name__ == "__main__":
    sys.exit(main())
