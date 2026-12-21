"""Accept complete, paired hosted runs and publish only sanitized counts."""
from pathlib import Path
import json
import re
import sys


def check(path, level):
    lines = Path(path).read_text().splitlines()
    assert lines[-2] == f"PASS {level}"
    elapsed = re.fullmatch(rf"round={level} elapsed_seconds=(\d+)", lines[-1])
    assert elapsed
    assert sum(line.endswith(".jar: OK") for line in lines) == 3
    expected = [
        "ordinary 201 [('A', 'OK')]",
        "decline 402 [('A', 'DECLINED')]",
    ]
    if level >= 1:
        expected += ["retry 201 [('A', 'BUSY'), ('A', 'OK')]", "no-retry 402 [('A', 'BUSY')]"]
    if level >= 2:
        expected += ["fallback 201 [('A', 'BUSY'), ('A', 'BUSY'), ('B', 'OK')]",
                     "rejected 402 [('A', 'BUSY'), ('A', 'BUSY'), ('B', 'DECLINED')]"]
    if level >= 3:
        expected += ["partial-one 201 [('B', 'OK')]", "partial-two 201 [('B', 'OK')]",
                     "primary-return 201 [('A', 'OK')]"]
    if level >= 4:
        expected += ["lost 201 [('A', 'BUSY'), ('A', 'BUSY'), ('B', 'LOST')]",
                     "background lookup before client activity lost"]
    if level >= 5:
        expected += ["release 402 [('A', 'DECLINED')]", "hold 201 [('A', 'LOST')]",
                     "over 402 []", "still-full 402 []", "background lookup before client activity hold"]
    for line in expected:
        if lines.count(line) != 1:
            raise ValueError((level, line))
    counts = [int(line.split()[-1]) for line in lines if line.startswith("matched effects ")]
    assert counts == [[1, 1], [2, 2], [3, 3], [3, 6], [4, 7], [6, 9]][level]
    return dict(round=level, elapsed_seconds=int(elapsed[1]), effects=counts, observed=expected)


if __name__ == "__main__":
    if len(sys.argv) != 7 or not __debug__:
        sys.exit("Supply one completed log per round 0 through 5 using ordinary Python.")
    runs = [check(path, i) for i, path in enumerate(sys.argv[1:])]
    for old, new in zip(runs, runs[1:]):
        if not set(old["observed"]).issubset(new["observed"]):
            raise ValueError("missing previous observations")
    print(json.dumps(runs, indent=2))
