"""Content lock for the payment study. Verification never executes a workload."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "protocol-v2.lock.json"


def snapshot():
    files = [ROOT / name for name in ("CONTRACT.md", "requirements.txt", "requirements-study.txt",
                                      "PAYMENT_PROTOCOL.md")]
    for directory in ("harness", "scripts", "tasks", "service", "tests_visible", "provider", "variants"):
        files.extend(p for p in (ROOT / directory).rglob("*") if p.suffix in {".py", ".md"})
    hashes = {}
    for path in sorted(files):
        content = path.read_bytes().replace(b"\r\n", b"\n")
        hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(content).hexdigest()
    identity = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return dict(revision=2, identity=identity, files=hashes)


def verify():
    current = snapshot()
    expected = json.loads(LOCK.read_text())
    if expected != current:
        changed = sorted(set(expected["files"].items()) ^ set(current["files"].items()))
        raise ValueError("Protocol drift: " + ", ".join(sorted({p for p, _ in changed})))
    return current["identity"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="Create a new lock only if none exists")
    if parser.parse_args().create:
        with LOCK.open("x") as stream:
            json.dump(snapshot(), stream, indent=2)
            stream.write("\n")
    print(verify())
