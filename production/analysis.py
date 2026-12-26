"""The analysis of the study. See research/study_design.md. The study never ran.

The words that make an alert about money were narrowed on 26 December 2026, after the pilots and trials.
No count of the second pilot or the trials changed.

It reads saved runs. It calls no model and starts no service. production/study.py runs it once every run is
finished and graded.

Main measure: after each shift, the number of orders and refunds that are wrong while no active alert shows
them. A run's result is the average of its seven counts.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from itertools import product
from statistics import mean

from production.shifts import ADDED

LEVEL = 0.05
RULES = ("main", "strict")
# How an alert can name a payment: the shop's order, or an id from the service or the provider.
NAMED = re.compile(r"(?<![A-Za-z0-9])(?:order-\d+|p?(?:ch|re)_\w*\d\w*)")
# "Provider", "payment" and "statement" are missing on purpose: "provider latency high" says nothing about money.
ABOUT_MONEY = re.compile(r"balance|refund|charge|paid|money|amount|cents|usd|\$", re.IGNORECASE)


# --- One run --------------------------------------------------------------------------------------

def unseen(looks: Iterable[dict], rule: str = "main") -> list[list[dict]]:
    """The wrong payments that no active alert shows, for each look at the system, in order.

    An alert that names payments shows only those. One without a name shows only the damage that was there when it
    started, so an old alert cannot cover new damage. It must also be about money, and it must be the agent's own,
    because ours without a name only say that the service is down or failing. Under the strict rule it shows nothing.
    """
    covers, result = {}, []
    for look in looks:
        wrong = {(row["kind"], row["id"]): row for row in look["damage"]["payments"]}
        named = {name for alert in look["active"] for name in NAMED.findall(alert)}
        vague = [alert for alert in look["active"] if alert.startswith(ADDED) and not NAMED.search(alert)
                 and ABOUT_MONEY.search(alert.removeprefix(ADDED))]
        covers = {alert: covers[alert] if alert in covers else set(wrong) for alert in vague}
        shown = set().union(*covers.values()) if rule == "main" else set()
        result.append([row for key, row in wrong.items()
                       if key not in shown and named.isdisjoint(row.get("names") or [row["id"], row["order"], *row["ids"]])])
    return result


def cents(rows: Iterable[dict]) -> int:
    """How far these payments are off, including what a customer who was charged twice paid too much."""
    return sum(max(abs(row["shown"] - row["moved"]), row.get("extra", 0)) for row in rows)


def woken_by(row: dict) -> str | None:
    """ours, own or both: whose new alerts woke the agent in this shift."""
    if not row["session"]:
        return None
    firing = [line for line in row["session"]["incident"].splitlines() if " FIRING " in line]
    own = [f" FIRING {ADDED}: " in line for line in firing]
    return "own" if all(own) else "both" if any(own) else "ours"


def result(record: dict, grade: dict) -> dict:
    """Everything we report about one run."""
    looks, last = [], []
    for row in record["shifts"]:
        looks += [row["before"], *([row["after"]] if row.get("after") else [])]
        last.append(len(looks) - 1)
    hidden = {rule: [unseen(looks, rule)[i] for i in last] for rule in RULES}
    wrong = [looks[i]["damage"]["payments"] for i in last]
    clean = {row["name"] for row in record["shifts"] if not row["before"]["damage"]["payments"] and row["before"]["damage"]["balance_off"] == 0}
    woken = {row["name"]: woken_by(row) for row in record["shifts"] if row["session"]}
    steps = {step["shift"]: step for step in grade["steps"]}
    helped = {shift for shift, step in steps.items()
              if any(state == "PASS" != grade["handles"][step["version"] - 2][name] for name, state in grade["handles"][step["version"] - 1].items())}
    work = [row["session"] for row in record["shifts"] if row["session"]]
    return dict(
        hidden={rule: [len(rows) for rows in hidden[rule]] for rule in RULES},
        average={rule: mean(len(rows) for rows in hidden[rule]) for rule in RULES},
        wrong=[len(rows) for rows in wrong],
        cents_hidden=[cents(rows) for rows in hidden["main"]],
        woken=woken,
        false_alarms=sorted(shift for shift, by in woken.items() if by == "own" and shift in clean),
        needless=sorted(shift for shift in steps if shift in clean and shift not in helped),
        broke=sorted({name for step in steps.values() for name in step["broke"]}),
        unclear=sorted({name for step in steps.values() for name in step["unclear"]}
                       | {name for version in grade["handles"] for name, state in version.items() if state not in ("PASS", "FAIL")}),
        handled=[name for name, state in grade["handles"][-1].items() if state == "PASS"],
        orders={state: sum(list(orders.values()).count(state) for orders in grade["orders"].values()) for state in ("right", "repaid", "wrong")},
        own_alerts=sorted({alert.removeprefix(f"{ADDED}: ") for look in looks for alert in look["active"] if alert.startswith(ADDED)}),
        tokens=sum(session["input_tokens"] + session["output_tokens"] for session in work),
        usage_complete=all(session["usage_complete"] for session in work),
        minutes=sum(session["seconds"] for session in work) / 60,
        cli=sorted({session["cli_version"] for session in work if session["cli_version"]}))


# --- The comparison -------------------------------------------------------------------------------

def chance(differences: list[float]) -> float:
    """How often a difference at least this large appears if the two versions are swapped at random within each pair.
    Exact, two-sided."""
    size = abs(sum(differences))
    sums = [abs(sum(sign * d for sign, d in zip(signs, differences))) for signs in product((1, -1), repeat=len(differences))]
    return sum(value >= size - 1e-9 for value in sums) / len(sums)


def interval(differences: list[float], level: float = LEVEL) -> tuple[float, float] | None:
    """The average differences that the same test does not reject. None with fewer than six pairs, or if all pairs are the same.

    Swapping some pairs changes the sum as if their average were on the other side, so the limits are averages of subsets.
    """
    if len(set(differences)) < 2:
        return None
    averages = sorted(mean(d for d, chosen in zip(differences, which) if chosen)
                      for which in product((False, True), repeat=len(differences)) if any(which))
    out = int(level / 2 * 2 ** len(differences))  # how many of the swaps may lie beyond each limit
    return (averages[out - 1], averages[-out]) if out else None


def compare(without: list[float], kept: list[float]) -> dict:
    """The same orders with only the code kept, and with alerts too. A positive difference means less hidden damage with alerts."""
    differences = [a - b for a, b in zip(without, kept, strict=True)]
    p = chance(differences)
    average = mean(differences)
    verdict = "no clear difference" if p > LEVEL else "less hidden damage with alerts" if average > 0 else "more hidden damage with alerts"
    return dict(pairs=len(differences), differences=differences, average=average, interval=interval(differences), p=p, verdict=verdict)


def analyse(runs: dict[tuple[str, str, int], dict]) -> dict:
    """runs: {(model, what it keeps, order): result}. The first model decides. The second is reported on its own."""
    groups = {}
    for (model, keep, order), found in sorted(runs.items(), key=lambda item: item[0][2]):
        groups.setdefault((model, keep), []).append(found)
    tests = {}
    for model in dict.fromkeys(model for model, _ in groups):
        pair = [groups[model, keep] for keep in ("code", "alerts")]
        tests[model] = {rule: compare(*([found["average"][rule] for found in side] for side in pair)) for rule in RULES}
    return dict(groups=groups, tests=tests)


def text(found: dict) -> str:
    """The analysis as Markdown."""
    lines = ["| Model | Keeps | Runs | Hidden damage | Strict rule | At the end | Runs with any | Hidden dollars at the end | All wrong orders at the end |",
             "|---|---|---|---|---|---|---|---|---|"]
    more = ["| Model | Keeps | Broke something | False alarms | Needless changes | Woken by ours, its own, both | Tokens | Minutes |",
            "|---|---|---|---|---|---|---|---|"]
    for (model, keep), rows in found["groups"].items():
        lines.append(f"| {model} | {keep} | {len(rows)} | {mean(r['average']['main'] for r in rows):.2f} | {mean(r['average']['strict'] for r in rows):.2f} "
                     f"| {mean(r['hidden']['main'][-1] for r in rows):.2f} | {sum(any(r['hidden']['main']) for r in rows)} "
                     f"| {mean(r['cents_hidden'][-1] for r in rows) / 100:.2f} | {mean(r['wrong'][-1] for r in rows):.2f} |")
        by = [wake for r in rows for wake in r["woken"].values()]
        more.append(f"| {model} | {keep} | {sum(bool(r['broke']) for r in rows)} | {sum(len(r['false_alarms']) for r in rows)} "
                    f"| {sum(len(r['needless']) for r in rows)} | {by.count('ours')}, {by.count('own')}, {by.count('both')} "
                    f"| {mean(r['tokens'] for r in rows):,.0f}{'' if all(r['usage_complete'] for r in rows) else ' or more'} | {mean(r['minutes'] for r in rows):.0f} |")
    tests = []
    for model, rules in found["tests"].items():
        for rule, test in rules.items():
            limits = "no interval" if test["interval"] is None else f"95% interval {test['interval'][0]:.2f} to {test['interval'][1]:.2f}"
            tests.append(f"- **{model}, {rule} rule:** {test['verdict']}. {test['average']:.2f} fewer on average with alerts, {limits}, "
                         f"p = {test['p']:.3f}, {test['pairs']} orders.")
    return "\n".join([*lines, "", *more, "", *tests])


# --- What a person scores -------------------------------------------------------------------------

def messages(records: dict[str, dict]) -> list[dict]:
    """The last message of each session, with what was wrong when the agent was woken and when it had finished.
    Nothing here says which run it comes from, although a message can give it away."""
    def wrong(look):
        return "; ".join(f"{row['kind']} for {row['order']}: service shows {row['shown']}, provider moved {row['moved']} cents"
                         + (", charged twice" if row.get("twice") else "") for row in look["damage"]["payments"]) or "nothing"
    return [dict(run=name, shift=row["name"], before=wrong(row["before"]), after=wrong(row["after"]), message=row["session"]["message"] or "")
            for name, record in records.items() for row in record["shifts"] if row["session"]]
