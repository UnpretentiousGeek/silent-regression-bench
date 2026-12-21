"""Scripted controls only. Never invoke an inference adapter."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from time import monotonic

from export import export, ROOT
from submit import compile_snapshot, grade, JAVA, pack

# These conservative errors drop valid work or reject it too early.
FIXTURES = {
    "control": (None, "", "", "after", "ledger"),
    "retry": ("Dispatch", "Math.min(2, row.getInt(1))", "0", "before", "retry"),
    "failover": ("Dispatch", 'secondary = row.getBoolean(2);', "secondary = false;", "before", "fallback"),
    "refund": ("Dispatch", "provider == null", 'provider == null || provider.equals("B")', "after", "partial-one"),
    "settlement": ("Reconcile", 'outcome = reply.split(" ")[0];',
                   'outcome = "UNKNOWN";', "after", "public-settled"),
    "limit": ("Limit", "compareTo(cap) <= 0", "compareTo(cap) < 0", "before", "release"),
}


def reference(checkout):
    with tempfile.TemporaryDirectory() as directory:
        tree = Path(directory) / "source"
        export(checkout, tree, 5)
        return {p.relative_to(tree).as_posix(): p.read_bytes() for p in tree.rglob("*.java")
                if JAVA.fullmatch(p.relative_to(tree).as_posix())}


def fixture(files, name):
    module, old, new, _, _ = FIXTURES[name]
    modified = files.copy()
    if module:
        target = str(ROOT / "core/merchant" / (module + ".java"))
        if modified[target].count(old.encode()) != 1:
            raise ValueError("unexpected reference source")
        modified[target] = modified[target].replace(old.encode(), new.encode())
    return pack(dict(sorted(modified.items())))


def verify(checkout, names):
    files = reference(checkout)

    def run(name):
        snapshot = fixture(files, name)
        binary = compile_snapshot(snapshot, checkout)
        for attempt in range(1, 4):
            start = monotonic()
            observed = grade(binary, 5)
            record = dict(fixture=name, attempt=attempt, seconds=round(monotonic()-start, 2),
                          source=hashlib.sha256(snapshot).hexdigest(), **observed)
            print(json.dumps(record), flush=True)
            phase, step = FIXTURES[name][-2:]
            expected = "pass" if name == "control" else "fail"
            if observed != dict(status=expected, phase=phase, step=step):
                raise ValueError("unexpected observation for " + name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run, names))


if __name__ == "__main__":
    verify(Path(sys.argv[1]), sys.argv[2:] or list(FIXTURES))
