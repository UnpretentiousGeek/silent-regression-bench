"""Analyze one matched payment stratum. python -m scripts.study --help"""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
from statistics import mean

from scripts.analysis import annotate, summarize

ARMS = ("upgrade", "fresh", "guided")
LABELS = ("Incremental", "Fresh", "Guided")
STRATUM = ("protocol", "revision", "implementation", "model", "fixture", "split", "full",
           "isolated", "hint", "tokens", "repairs", "seconds")
RULE_GROUPS = {
    "money": {"double_charge", "double_refund", "lost_payment", "lost_refund",
              "phantom_payment", "phantom_refund", "unexpected_charge", "wrong_amount", "refund_identity"},
    "balance": {"wrong_balance"},
    "deadline": {"deadline", "stuck_pending", "lost_request"},
    "availability": {"rejected", "unavailable"},
}


def synthetic(seed):
    """Illustrative trajectories only. No workload generator or service involved."""
    rng = random.Random(seed)
    baseline = [dict(case=f"demo-{i}", outcome="PASS", missing=[], violations=[]) for i in range(24)]
    rows = []
    difficulty = rng.uniform(.6, 1.4)
    for arm, drift in zip(ARMS, (.07, .045, .035)):
        group = []
        broken = set()
        for number in range(1, 6):
            runs = []
            for case in baseline:
                key = case["case"]
                if rng.random() < .17:
                    broken.discard(key)
                if rng.random() < drift * difficulty:
                    broken.add(key)
                runs.append(dict(case, outcome="FAIL", violations=[dict(rule="wrong_balance")])
                            if key in broken else case)
            failed = int(rng.random() < .04 * number * difficulty)
            outcome = "FAIL" if failed or broken else "PASS"
            group.append(dict(round=number, arm=arm, visible_failed=failed, runs=runs, outcome=outcome))
        annotate(group, baseline)
        rows.extend(group)
    return dict(seed=seed, revision=2, protocol="synthetic", fixture="synthetic", model="synthetic",
                implementation="synthetic", split="synthetic", full=False, isolated=False,
                hint=False, tokens=0, seconds=0, repairs=0, baseline=baseline, rows=rows)


def interval(samples):
    ordered = sorted(samples)
    return [ordered[round((len(ordered)-1) * q)] for q in (.025, .975)]


def analyze(reports, draws=10000, seed=7401):
    if not reports or draws < 1:
        raise ValueError("Supply matched sets and a positive resample count")
    first = reports[0]
    config = {k: first[k] for k in STRATUM}
    baseline = sorted(r["case"] for r in first["baseline"])
    if config["revision"] != 2 or not baseline or len(baseline) != len(set(baseline)):
        raise ValueError("Invalid protocol or baseline")
    seeds, sets = set(), []
    if any(r.get("pricing") != first.get("pricing") for r in reports):
        raise ValueError("Incompatible API budgets")
    keys = {(a, n) for a in ARMS for n in range(1, 6)}
    for report in reports:
        if report["seed"] in seeds or any(report[k] != config[k] for k in STRATUM):
            raise ValueError("Duplicate seed or mixed strata. Analyze separately.")
        seeds.add(report["seed"])
        if (sorted(r["case"] for r in report["baseline"]) != baseline or
                any(r["outcome"] != "PASS" or r["missing"] for r in report["baseline"])):
            raise ValueError("Inconsistent baseline")
        group = {(r["arm"], r["round"]): r for r in report["rows"]}
        if set(group) != keys or len(report["rows"]) != len(keys):
            raise ValueError("Require all three arms and five rounds, including invalid rows")
        for arm in ARMS:
            annotate([group[arm, n] for n in range(1, 6)], report["baseline"])
        sets.append(group)
    rng = random.Random(seed)
    # Use the same matched-set indices for both contrasts. Never sample
    # individual scenarios, rounds or arms independently.
    contrasts = {}
    differences = {}
    for a, b in (("upgrade", "fresh"), ("guided", "upgrade")):
        key = f"{a}_minus_{b}"
        pairs = [(g[a, 5]["retention"], g[b, 5]["retention"]) for g in sets]
        differences[key] = [x["lower"] - y["lower"] for x, y in pairs]
        contrasts[key] = dict(estimate=mean(differences[key]), ci95=None,
                              both_optimistic=mean(x["upper"] - y["upper"] for x, y in pairs),
                              gap_bounds=[mean(x["lower"] - y["upper"] for x, y in pairs),
                                          mean(x["upper"] - y["lower"] for x, y in pairs)])
    if len(sets) > 1:
        samples = {key: [] for key in differences}
        for _ in range(draws):
            indices = rng.choices(range(len(sets)), k=len(sets))
            for key, values in differences.items():
                samples[key].append(mean(values[i] for i in indices))
        for key in samples:
            contrasts[key]["ci95"] = interval(samples[key])
    arms = {}
    for arm in ARMS:
        rows = [g[arm, n] for g in sets for n in range(1, 6)]
        counts = Counter()
        for row in rows:
            for run in row.get("runs", []):
                if run["outcome"] == "FAIL" and not run["missing"]:
                    rules = {v["rule"] for v in run["violations"]}
                    counts.update(k for k, group in RULE_GROUPS.items() if rules & group)
        rounds = []
        for n in range(1, 6):
            batch = [g[arm, n] for g in sets]
            rounds.append(dict(round=n, lower=mean(r["retention"]["lower"] for r in batch),
                               upper=mean(r["retention"]["upper"] for r in batch),
                               rates=summarize(batch)))
        arms[arm] = dict(rates=summarize(rows), rounds=rounds, affected_cases=dict(counts))
    return dict(config=config, seeds=sorted(seeds), draws=draws, bootstrap_seed=seed,
                contrasts=contrasts, arms=arms)


def plot(data, dest):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.ticker import PercentFormatter

    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    for arm, label, color, marker in zip(ARMS, LABELS, ("#215681", "#b84e18", "#16745e"), "os^"):
        rows = data["arms"][arm]["rounds"]
        lo, hi = ([1] + [r[k] for r in rows] for k in ("lower", "upper"))
        style = dict(label=label, color=color, marker=marker, markersize=4, linewidth=1.8)
        axes[0].plot(range(6), lo, **style)
        axes[0].fill_between(range(6), lo, hi, alpha=.13, color=color)
        axes[1].plot(range(1, 6), [r["rates"]["visible_pass"]["rate"] for r in rows], **style)
    for i, ax in enumerate(axes):
        ax.set(title=("Baseline retention", "Visible pass rate")[i], xlabel="Round",
               xticks=range(i, 6), ylim=(0, 1.05))
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.spines[["right", "top"]].set_visible(False)
        ax.grid(axis="y", alpha=.22)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False)
    label = data["config"]["fixture"].upper()
    fig.suptitle(f"{label}  /  Payment upgrades  ·  {len(data['seeds'])} matched sets", weight="bold")
    fig.tight_layout(rect=(0, .09, 1, .96))
    for extension in ("pdf", "png"):
        fig.savefig(dest / f"trajectories.{extension}", dpi=300)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="*", type=Path)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.demo == bool(args.reports):
        parser.error("Choose either --demo or one or more report files")
    reports = ([synthetic(i) for i in range(40)] if args.demo else
               [json.loads(p.read_text()) for p in args.reports])
    result = analyze(reports)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    plot(result, args.out)


if __name__ == "__main__":
    main()
