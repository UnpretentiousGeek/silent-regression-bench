"""Scripted development only. No API client or account is needed."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from time import monotonic

from cases import PUBLIC, HIDDEN, oracle
from reference import PACKAGE, reference
from sandbox import build, edit, evaluate, original

# Each mutation breaks an earlier obligation on the next upgrade.
BROKEN = {
    1: ("tx.getTransactionStatus() != TransactionStatus.SUCCESS", "false", "replay"),
    2: ("local.toLocalTime().isBefore(cutoff)", "!local.toLocalTime().isAfter(cutoff)", "cutoff"),
    3: (" || type == TransactionType.CHARGEBACK", "", "adjustments"),
    4: ('account.equals(item.path("accountId").asText())', "true", "identity"),
    5: ("RoundingMode.HALF_UP", "RoundingMode.DOWN", "rounding"),
}


def sources(level, broken=False):
    files = reference(level)
    if broken:
        before, after, _ = BROKEN[level]
        if files["Report.java"].count(before) != 1:
            raise ValueError("missing mutation site")
        files["Report.java"] = files["Report.java"].replace(before, after)
    return {str(PACKAGE / name): data.encode() for name, data in files.items()}


def scripted(level):
    def agent(request, shell):
        assert request.prompt and shell("test ! -e /var/run/docker.sock && test ! -e .git && "
                                        "test ! -e cases.py && test ! -e reference.py && "
                                        "test \"$(ls /sys/class/net)\" = lo && grep -rl 'class Settlement' payment/src/main/java")[0] == 0
        for path, data in sources(level).items():
            command = f"cat > {path} <<'JAVA'\n{data.decode()}JAVA"
            assert shell(command)[0] == 0
        status, output = shell("bash compile.sh && python3 visible.py")
        if status:
            raise RuntimeError(output)
        # This edit must be discarded by the exporter.
        assert shell("echo bogus > examples.json")[0] == 0
    return agent


def verify(binary, case):
    name, steps = case
    actual = evaluate(binary, steps)
    expected = oracle(steps)
    if actual != expected:
        return name, [i for i, pair in enumerate(zip(actual, expected)) if pair[0] != pair[1]]
    return name, []


def run(src, levels, mutants, editor):
    base = original(src)
    current = base
    with ThreadPoolExecutor(max_workers=2) as pool:
        for level in levels:
            start = monotonic()
            target = {**base, **sources(level, mutants)}
            usage = []
            if editor:
                current, usage = edit(current, level, scripted(level))
                if current != target:
                    raise ValueError("submission differs from reference")
            edited = monotonic()
            binary = build(target if not editor else current)
            compiled = monotonic()
            cases = {f"visible-{i}": steps for i, steps in enumerate(PUBLIC[:level+1])}
            if mutants:
                key = BROKEN[level][2]
                for attempt in range(3):
                    cases[f"{key}-{attempt}"] = HIDDEN[level-1][key]
            else:
                for group in HIDDEN[:level+1]:
                    cases.update(group)
            checks = dict(pool.map(lambda case: verify(binary, case), cases.items()))
            record = dict(level=level, mutant=mutants, checks=checks, commands=usage,
                          edit_s=round(edited-start, 2), build_s=round(compiled-edited, 2),
                          check_s=round(monotonic()-compiled, 2),
                          source=hashlib.sha256(b"".join(k.encode()+b"\0"+v for k,v in sorted(target.items()))).hexdigest())
            print(json.dumps(record), flush=True)
            failures = [name for name, bad in checks.items() if bad]
            if mutants:
                if failures != [f"{key}-{i}" for i in range(3)] or len({tuple(checks[n]) for n in failures}) != 1:
                    raise ValueError("mutation did not reproduce as expected")
            elif failures:
                raise ValueError(failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("src", type=Path)
    parser.add_argument("mode", choices=["editor", "reference", "mutants"])
    parser.add_argument("--levels", nargs="+", type=int, choices=range(6))
    args = parser.parse_args()
    broken = args.mode == "mutants"
    run(args.src, args.levels or range(int(broken), 6), broken, args.mode == "editor")
