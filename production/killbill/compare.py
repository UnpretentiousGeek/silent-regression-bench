"""Compare successful, complete payment test inventories from payment-tests.sh."""

import hashlib
import re
import sys
from collections import Counter
from pathlib import Path


def inventory(path):
    log = Path(path).read_text(encoding="utf-8", errors="replace")
    summary = re.findall(
        r"^\[INFO\] Tests run: (\d+), Failures: 0, Errors: 0, Skipped: 0\s*$",
        log, re.MULTILINE,
    )
    tests = Counter()
    for line in log.splitlines():
        if line.lstrip().startswith("<testcase "):
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', line))
            tests[attrs["classname"], attrs["name"]] += 1
    if ("[INFO] BUILD SUCCESS" not in log or not tests or not summary
            or sum(tests.values()) != int(summary[-1])):
        raise ValueError(f"{path} lacks a complete successful payment test run")
    digest = hashlib.sha256()
    for cls, name in sorted(tests.elements()):
        digest.update(f"{cls}#{name}\n".encode())
    print(path, sum(tests.values()), digest.hexdigest())
    return tests


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("Usage: python3 compare.py upstream.log extraction.log [...]")
    baseline = inventory(sys.argv[1])
    for path in sys.argv[2:]:
        other = inventory(path)
        if other != baseline:
            sys.exit(f"{path} missing {baseline - other}, extra {other - baseline}")
