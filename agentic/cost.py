"""Estimate one agentic replication stratum from complete development sets."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, stdev

from scripts.study import analyze


def projection(reports):
    if len(reports) < 2:
        raise ValueError("Need at least two independent development sets to estimate variability")
    for report in reports:
        if (report.get("design") != "agentic-development" or not report.get("full")
                or report.get("demo") or report.get("usage") != "reported"
                or report.get("split") != "development" or not report.get("pricing")):
            raise ValueError("Use full metered agent development sets only")
        for row in report["rows"]:
            cost = row.get("cost_usd")
            if cost is None or not math.isfinite(cost) or cost < 0:
                raise ValueError("Reconcile missing or invalid costs first")
            if row["outcome"] in ("INVALID", "GAP"):
                raise ValueError("Cannot size replication from unresolved grades or coverage gaps")

    # Reuse the paired estimator's checks for duplicate seeds, missing rows and mixed strata.
    config = analyze(reports, draws=1)["config"]
    costs = []
    differences = {"upgrade_minus_fresh": [], "guided_minus_upgrade": []}
    for report in reports:
        costs.append(sum(row["cost_usd"] for row in report["rows"]))
        final = {r["arm"]: r["retention"]["lower"] for r in report["rows"] if r["round"] == 5}
        differences["upgrade_minus_fresh"].append(final["upgrade"] - final["fresh"])
        differences["guided_minus_upgrade"].append(final["guided"] - final["upgrade"])
    deviations = {key: stdev(values) for key, values in differences.items()}
    target = max(30, math.ceil((1.96 * max(deviations.values()) / .05) ** 2))
    target += target % 2
    return dict(config=config, measured_sets=len(costs), mean_set_usd=mean(costs),
                min_set_usd=min(costs), max_set_usd=max(costs), paired_sd=deviations,
                projected_sets=target, projected_replication_usd=target * mean(costs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(projection([json.loads(p.read_text(encoding="utf8")) for p in args.reports]), indent=2))
