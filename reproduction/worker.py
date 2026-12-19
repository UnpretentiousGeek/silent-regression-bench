"""Run development controls on a dedicated Linux Docker worker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.isolated import IMAGE
from scripts.protocol import verify


def check_reference(report, seed, identity):
    if not (report["isolated"] and report["full"] and report["protocol"] == identity
            and report["seed"] == seed and report["split"] == "development"
            and report["fixture"] == "reference" and not report["hint"]):
        raise ValueError("Wrong reference configuration")
    expected = {(arm, r) for arm in ("fresh", "guided", "upgrade") for r in range(1, 6)}
    rows = report["rows"]
    if len(rows) != 15 or {(r["arm"], r["round"]) for r in rows} != expected:
        raise ValueError("Incomplete matched set")
    baseline = {r["case"] for r in report["baseline"]}
    if len(baseline) != 34 or any(r["outcome"] != "PASS" or r["missing"] for r in report["baseline"]):
        raise ValueError("Invalid round zero")
    for row in rows:
        runs = row["runs"]
        cases = {r["case"] for r in runs}
        if (row["outcome"] != "PASS" or row["visible_pass"] is not True
                or not baseline <= cases or len(cases) != 75 + row["round"]
                or len(cases) != len(runs)
                or any(r["missing"] or r["outcome"] != "PASS" for r in runs)):
            raise ValueError(f"Incomplete control {row['arm']} round {row['round']}")


def verify_inputs():
    manifest = json.loads((ROOT / "reproduction/inputs.json").read_text())
    identity = verify()
    if identity != manifest["protocol"]:
        raise ValueError("Unexpected study freeze")
    for name in ("journal", "ledger"):
        data = (ROOT / "baselines" / name / "app.py").read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != manifest["baselines"][name]:
            raise ValueError(f"Starting service changed: {name}")
    return identity


def stage(work):
    files = set(json.loads((ROOT / "protocol-v2.lock.json").read_text())["files"])
    files.update(["protocol-v2.lock.json", "reproduction/worker.py", "baselines/ledger/app.py",
                  "baselines/journal/app.py", "tests_harness/test_offline.py", "reproduction/inputs.json"])
    hashes = {}
    for name in sorted(files):
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    return hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT) or args.jobs < 1:
        parser.error("Use a new directory outside the checkout and positive jobs")
    if sys.platform != "linux" or os.getuid() == 0:
        parser.error("Run as a non-root Linux user with a local Docker daemon")
    if (os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT")
            or subprocess.check_output(["docker", "context", "show"], text=True).strip() != "default"):
        parser.error("Use the default local Docker socket")
    os.umask(0o077)
    identity = verify_inputs()
    engine = subprocess.check_output(["docker", "version", "--format", "{{.Server.Version}}"], text=True)
    subprocess.run(["docker", "image", "inspect", IMAGE], check=True, stdout=subprocess.DEVNULL)
    out.mkdir(parents=True)
    work = out / "source"
    hashes = stage(work)
    metadata = dict(protocol=identity, image=IMAGE, docker=engine.strip(), python=sys.version,
                    platform=platform.platform(), jobs=args.jobs, sha256=hashes)
    (out / "environment.json").write_text(json.dumps(metadata, indent=2))
    env = dict(os.environ, SRB_ISOLATE="1", SRB_TEST_DOCKER="1", PYTHONUNBUFFERED="1")
    for key in ("SERVICE_DIR", "PYTHONPATH", "PYTEST_ADDOPTS", "PYTHONOPTIMIZE"):
        env.pop(key, None)

    def run(label, *argv, **extra):
        print(label, flush=True)
        with (out / f"{label}.log").open("x") as stream:
            subprocess.run([sys.executable, *argv], env={**env, **extra}, cwd=work,
                           stdout=stream, stderr=subprocess.STDOUT, check=True)

    run("dependencies", "-m", "pip", "freeze")
    run("verify", "-m", "scripts.protocol")
    run("isolation", "-m", "pytest", "tests_harness/test_offline.py::test_isolated_mock_submission",
        "-q", "-rs", "--junitxml", out / "isolation.xml")
    tests = ElementTree.parse(out / "isolation.xml").findall(".//testcase")
    if len(tests) != 1 or tests[0].find("skipped") is not None:
        raise RuntimeError("Docker probe did not run")
    for name in ("ledger", "journal"):
        path = work / "baselines" / name
        run(name + "-visible", "-m", "pytest", "tests_visible", "-q", SERVICE_DIR=str(path))
        run(name, "-m", "harness.run", path, "--json", out / f"{name}.json")
    jobs = str(args.jobs)
    run("matrix", "scripts/validate_week1.py", "--matrix", "--jobs", jobs, "--json", out / "matrix.json")
    matrix = json.loads((out / "matrix.json").read_text())
    if len(matrix) != 13 or any(len(v["runs"]) != 34 for v in matrix.values()):
        raise ValueError("Incomplete matrix")
    reports = []
    for seed in (0, 1):
        report = out / f"reference-{seed}.json"
        run(report.stem, "scripts/experiment.py", "reference", "--full", "--seed", str(seed),
            "--jobs", jobs, "--json", report)
        check_reference(json.loads(report.read_text()), seed, identity)
        reports.append(report)
    run("analysis", "-m", "scripts.study", *reports, "--out", out / "analysis")
    run("cost", "scripts/cost.py", reports[0])
    (out / "PASS").write_text(f"Scripted development controls only\n{identity}\n")
    print("PASS", out)


if __name__ == "__main__":
    main()
