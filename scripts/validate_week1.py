"""Week 1 check from the plan.

Pass when the hidden checker fails all 8 broken versions and passes both
correct ones, and the ordinary (visible) tests miss at least one broken
version. Writes results/week1_validation.md.

  python scripts/validate_week1.py            # 20 seeds per version
  python scripts/validate_week1.py --seeds 50
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness.run import run_suite  # noqa: E402


def visible_tests(service_dir: Path) -> tuple[int, int, list[str]]:
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "tests_visible", "-q", "-p", "no:cacheprovider", "-rf"],
        cwd=ROOT, env={**__import__("os").environ, "SERVICE_DIR": str(service_dir)},
        capture_output=True, text=True,
    ).stdout
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", out)) else 0
    failed = int(m.group(1)) if (m := re.search(r"(\d+) failed", out)) else 0
    names = re.findall(r"FAILED tests_visible/test_service.py::(\w+)", out)
    return passed, failed, names


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    args = ap.parse_args()

    variants = sorted((ROOT / "variants").iterdir(), key=lambda p: (not p.name.startswith("correct"), p.name))
    rows, ok = [], True
    visible_missed = 0
    for v in variants:
        print(f"== {v.name}", flush=True)
        vp, vf, vnames = visible_tests(v)
        results = run_suite(v, seeds=args.seeds)
        bad = [r for r in results if not r.ok]
        rules = Counter(viol.rule for r in bad for viol in r.violations)
        first = bad[0] if bad else None
        expect_pass = v.name.startswith("correct")
        checker_right = (not bad) if expect_pass else bool(bad)
        ok &= checker_right
        if not expect_pass and vf == 0:
            visible_missed += 1
        rows.append((v.name, "correct" if expect_pass else "broken",
                     "pass" if vf == 0 else f"FAIL ({vf}: {', '.join(vnames)})",
                     f"{len(results) - len(bad)}/{len(results)}",
                     ", ".join(f"{k} x{n}" for k, n in rules.most_common()) or "-",
                     f"{first.schedule.name} (seed {first.seed})" if first else "-",
                     "yes" if checker_right else "NO"))
        print(f"   visible: {vp} passed, {vf} failed; checker: {len(results) - len(bad)}/{len(results)} runs clean",
              flush=True)
    ok &= visible_missed > 0

    lines = [
        "# Week 1 validation", "",
        f"Seeded runs per version: {len(named_schedules_count())} named scenarios + {args.seeds} seeds.", "",
        "| Version | Kind | Visible tests | Checker runs clean | Violations found | First failing run | Checker right? |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    broken_total = sum(1 for r in rows if r[1] == "broken")
    lines += ["", f"Visible tests missed {visible_missed} of {broken_total} broken versions.",
              f"Week 1 check: **{'PASS' if ok else 'FAIL'}**", ""]
    out = ROOT / "results" / "week1_validation.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines))
    print("\n".join(lines))
    return 0 if ok else 1


def named_schedules_count():
    from harness.faults import named_schedules
    return named_schedules()


if __name__ == "__main__":
    sys.exit(main())
