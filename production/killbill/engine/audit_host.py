"""Check the full validation matrix against the exact source snapshots."""
import hashlib
import json
import math
from pathlib import Path
import sys

from validate_host import FIXTURES, fixture, reference


def audit(checkout, rows):
    baseline = reference(checkout)
    expected = {(name, attempt) for name in FIXTURES for attempt in range(1, 4)}
    digests = {name: hashlib.sha256(fixture(baseline, name)).hexdigest() for name in FIXTURES}
    if len(set(digests.values())) != len(FIXTURES):
        raise ValueError("fixtures are not distinct")
    for row in rows:
        name = row["fixture"]
        key = (name, row["attempt"])
        if key not in expected:
            raise ValueError("unexpected or repeated fixture")
        expected.remove(key)
        phase, step = FIXTURES[name][-2:]
        status = "pass" if name == "control" else "fail"
        if (row["source"], row["phase"], row["step"], row["status"]) != (
                digests[name], phase, step, status):
            raise ValueError(f"unexpected evidence for {key}")
        if not math.isfinite(row["seconds"]) or row["seconds"] <= 0:
            raise ValueError("invalid time")
    if expected:
        raise ValueError("missing observations")
    return len(rows)


if __name__ == "__main__":
    records = [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()]
    print("Verified observations", audit(sys.argv[1], records))
