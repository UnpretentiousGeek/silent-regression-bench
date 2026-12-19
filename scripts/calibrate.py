"""Measure recovery on two independent controls without tuning the pinned window."""
import json
from concurrent.futures import ThreadPoolExecutor

from harness.run import ROOT, SETTLE_SECONDS, run_suite


def measure(name):
    results = run_suite(ROOT / "variants" / name)
    return dict(control=name, runs=len(results), maximum=max(r.settle_seconds for r in results),
                incomplete=[r.report() for r in results if not r.ok])


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        controls = list(pool.map(measure, ("correct_v2", "correct_v3")))
    # Require at least a twofold margin before accepting the contract window.
    accepted = all(not c["incomplete"] and 2 * c["maximum"] <= SETTLE_SECONDS for c in controls)
    print(json.dumps(dict(deadline=SETTLE_SECONDS, controls=controls, accepted=accepted), indent=2))
    raise SystemExit(0 if accepted else 2)
