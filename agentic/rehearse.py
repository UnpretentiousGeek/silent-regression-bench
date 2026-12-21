"""Exercise the editor and full development grader without model calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shlex
import subprocess

from agentic.run import Budget, edit, grade, instructions, round_record
from agentic.workspace import baseline, validate
from scripts.experiment import Reply, digest, estimate, task_order
from scripts.fixtures import upgrade
from scripts.protocol import verify


def reference(request):
    if "Next command or DONE:" in request.prompt:
        if "1 passed" not in request.prompt or "exit=0" not in request.prompt:
            raise RuntimeError("Editor health test failed")
        command = "DONE"
    else:
        source = ""
        for task in request.tasks[:-1]:
            source = upgrade(source, task, "reference")
        if source and not request.rebuild:
            expected = digest(source) + "  service/payments.py"
            check = f"echo {shlex.quote(expected)} | sha256sum -c -"
        else:
            check = "test ! -e service/payments.py"
        source = upgrade(source, request.tasks[-1], "reference")
        # This trusted control deliberately replaces the implementation on each edit.
        command = ("set -e\n" + check + "\n"
                   "test ! -e /var/run/docker.sock && test ! -e harness || exit 1\n"
                   "test \"$(ls /sys/class/net)\" = lo\n"
                   "printf %s " + shlex.quote(source) + " > service/payments.py\n"
                   "printf 'from payments import main\\nmain()\\n' > service/app.py\n"
                   "python -m pytest tests_visible/test_service.py::test_health -q")
    return Reply(command, estimate(request.prompt), estimate(command), 0.0)


def check_grade(files, tasks):
    report = grade(files, tasks, full=True)
    runs = report.get("runs", [])
    expected = 75 + len(tasks) if tasks else 34
    if (report["outcome"] != "PASS" or report.get("visible_failed") != 0
            or not report.get("visible_passed") or len(runs) != expected
            or len({r["case"] for r in runs}) != expected
            or any(r["outcome"] != "PASS" or r["missing"] for r in runs)):
        raise RuntimeError(f"Round {len(tasks)} incomplete or failing: {report['outcome']}")
    return len(runs)


def rehearse(seed, arm, jobs):
    identity = verify()
    original = files = baseline()
    order = task_order(seed)
    print(json.dumps(dict(workload=identity, order=order, arm=arm, seed=seed,
                          implementation=digest(validate(original)))), flush=True)
    # Only scripted submissions are independent of grading. Keep each edit chain serial.
    with ThreadPoolExecutor(jobs) as pool:
        grades = [pool.submit(check_grade, original, ())]
        rows = []
        for number in range(1, 6):
            tasks = order[:number]
            start = original if arm == "fresh" else files
            row = round_record(arm, tasks, start, Budget())
            files = edit(reference, arm, tasks, start, seed, row)
            if (row["turns"] != 2 or row["stop"] != "submitted"
                    or row["prompt_hashes"][0] != digest(instructions(arm, tasks))):
                raise RuntimeError("Unexpected editor conversation")
            expected = rows[-1]["end_hash"] if rows and arm != "fresh" else digest(validate(original))
            if row["start_hash"] != expected:
                raise RuntimeError("Incorrect submission inheritance")
            rows.append(row)
            grades.append(pool.submit(check_grade, files, tasks))
            print(f"Edited round {number}", flush=True)
        counts = []
        for number, future in enumerate(grades):
            counts.append(future.result())
            print(f"Round {number}: {counts[-1]} passes", flush=True)
    return dict(scripted=True, seed=seed, arm=arm, cases=counts, usage="estimated",
                turns=sum(row["turns"] for row in rows), model_calls=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, choices=(0, 1), required=True)
    parser.add_argument("--arm", choices=("upgrade", "fresh", "guided"), required=True)
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    if (os.getenv("SRB_ISOLATE") != "1" or os.getuid() == 0 or os.getenv("DOCKER_HOST")
            or subprocess.check_output(["docker", "context", "show"], text=True).strip() != "default"):
        parser.error("Use an unprivileged isolated worker with local Docker")
    print(json.dumps(rehearse(args.seed, args.arm, args.jobs)))
