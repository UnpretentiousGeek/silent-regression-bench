"""Check complete paired evidence from the scripted editor and mutation runs."""
import json
from pathlib import Path
import sys

from cases import HIDDEN, PUBLIC
from validate import BROKEN


def records(path, levels, mutant):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    if [row["level"] for row in rows] != list(levels) or any(row["mutant"] != mutant for row in rows):
        raise ValueError("incomplete or unexpected trajectory")
    return rows


def audit(editor, mutants):
    good = records(editor, range(6), False)
    bad = records(mutants, range(1, 6), True)
    for row in good:
        level = row["level"]
        expected = {f"visible-{i}" for i in range(level + 1)}
        expected.update(key for group in HIDDEN[:level+1] for key in group)
        if row["checks"] != dict.fromkeys(expected, []) or not row["commands"]:
            raise ValueError(f"incomplete reference evidence at {level}")
    for row in bad:
        level = row["level"]
        target = BROKEN[level][2]
        checks = row["checks"]
        visible = {f"visible-{i}" for i in range(len(PUBLIC[:level+1]))}
        repeated = {f"{target}-{i}" for i in range(3)}
        if (set(checks) != visible | repeated or any(checks[k] for k in visible)
                or good[level-1]["checks"].get(target) != []
                or len({tuple(checks[k]) for k in repeated}) != 1
                or not all(checks[k] for k in repeated)):
            raise ValueError(f"missing paired evidence at {level}")
    print("Reference schedules", sum(len(row["checks"]) for row in good))
    print("Mutation schedules", sum(len(row["checks"]) for row in bad))
    print("Paired, visibly passing mutations", len(bad))
    for row in good:
        print(row["level"], row["edit_s"], row["build_s"], row["check_s"])


if __name__ == "__main__":
    audit(*sys.argv[1:])
