"""Price measured mock prompt/response sizes. No API calls or credentials."""
import argparse
import json
import math
from pathlib import Path

# Standard uncached Claude API prices in USD per million tokens.
# https://platform.claude.com/docs/en/about-claude/pricing
DEFAULT_RATES = {"Haiku 4.5": (1, 5), "Sonnet 4.6": (3, 15)}


def forecast(rows, rates, seeds=5, credits=1000, multiplier=3, sponsors=(5000, 10000, 15000)):
    if not rates or any(not math.isfinite(x) or x < 0 for x in
                        [credits, multiplier, *sponsors, *(v for pair in rates.values() for v in pair)]):
        raise ValueError("Prices and budgets must be finite and nonnegative")
    if any(r["outcome"] in ("INVALID", "GAP") for r in rows):
        raise ValueError("Invalid grading run. Diagnose before projecting costs.")
    upgrades = [r for r in rows if r["arm"] == "upgrade"]
    if [r["round"] for r in upgrades] != list(range(1, 6)):
        raise ValueError("Expected one complete upgrade chain")
    if [r["round"] for r in rows if r["arm"] == "fresh"] not in ([5], list(range(1, 6))):
        raise ValueError("Expected fresh rebuilds or a final-only control")
    pilot = upgrades[:3] * 2  # original and hinted prompt, approximated at the same size

    def price(records, rate):
        return sum(r["input_tokens"] * rate[0] + r["output_tokens"] * rate[1]
                   for r in records) / 1_000_000

    models = {name: dict(pilot=seeds * price(pilot, rate), comparison=seeds * price(rows, rate))
              for name, rate in rates.items()}
    initial = sum(sum(m.values()) for m in models.values())
    unit = sum(price(rows, rate) for rate in rates.values())
    if unit <= 0 or multiplier <= 0 or seeds < 1 or credits < 0:
        raise ValueError("Check prices, multiplier, seed count and credits")
    # A conservative scenario if every token in each allowance were billed as output.
    ceiling = sum(max(rate) for rate in rates.values()) * sum(
        r["token_limit"] for r in pilot + rows) * seeds / 1_000_000
    return dict(models=models, seeds=seeds, credits=credits, initial=initial, ceiling=ceiling,
                multiplier=multiplier, remaining=credits - initial * multiplier,
                per_chain=unit, sponsors=[
                    dict(credits=budget, variants=n, cost=n * seeds * unit * multiplier,
                         seeds_per_variant=math.floor(budget / (n * unit * multiplier)),
                         max_multiplier=budget / (n * seeds * unit))
                    for budget in sponsors for n in (30, 40)])


def markdown(rows, rates, data):
    lines = ["# Offline API budget projection", "",
             "These are estimates based on scripted requests and whole-file responses at three UTF-8 bytes "
             "per token. No model was called. Real tokenization, reasoning, tool use and repairs can change costs.",
             "", "| Arm | Round | Task | Input | Output | Turns |", "|---|---:|---|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['arm']} | {r['round']} | {r['task']} | {r['input_tokens']:,} | "
                     f"{r['output_tokens']:,} | {r['turns']} |")
    k = data["multiplier"]
    lines += ["", "## Initial credits", "",
              f"Assume {data['seeds']} seeds per model. The pilot uses the first three upgrades twice "
              "to approximate the original and hinted prompts. The comparison uses every row above.",
              "", "| Model | Input / output per million | Pilot | Comparison |",
              "|---|---:|---:|---:|"]
    for name, m in data["models"].items():
        x, y = rates[name]
        lines.append(f"| {name} | ${x:g} / ${y:g} | ${m['pilot']:.2f} | ${m['comparison']:.2f} |")
    lines += ["", f"Projected spend is ${data['initial']:.2f}. At {k:g}x usage, "
              f"${data['credits']:,.0f} in credits leaves ${data['remaining']:,.2f}. "
              f"Pricing all allowed tokens at the higher rate gives ${data['ceiling']:.2f} "
              "if the adapter enforces the limits on billed usage.",
              "", "## Separate final study", "",
              f"One seed across all models and all selected arms costs about ${data['per_chain']:.2f} "
              f"before headroom. Each variant below is budgeted as a complete five-round chain and its controls. "
              f"The table applies {k:g}x usage to the estimate. The last column gives the break-even usage "
              f"multiple at {data['seeds']} seeds. The initial credits are excluded.",
              "", f"| Sponsor | Variants | Cost at {data['seeds']} seeds | Affordable seeds per variant | Break-even |",
              "|---:|---:|---:|---:|---:|"]
    for x in data["sponsors"]:
        lines.append(f"| ${x['credits']:,.0f} | {x['variants']} | ${x['cost']:,.2f} | "
                     f"{x['seeds_per_variant']} | {x['max_multiplier']:.1f}x |")
    lines += ["", "Replace the assumed usage multiple with observed API billing after the pilot. "
              "The number of affordable seeds is a budget limit, not a statistical power calculation.",
              "", "[Standard API pricing](https://platform.claude.com/docs/en/about-claude/pricing) "
              "checked December 15, 2026. No cache discounts, batch discounts or premium routing assumed."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--credits", type=float, default=1000)
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--multiplier", type=float, default=3)
    parser.add_argument("--sponsors", type=float, nargs="+", default=[5000, 10000, 15000])
    parser.add_argument("--model", action="append", nargs=3, metavar=("NAME", "INPUT", "OUTPUT"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.report.read_text(encoding="utf-8"))["rows"]
    rates = {name: (float(x), float(y)) for name, x, y in args.model or []} or DEFAULT_RATES
    data = forecast(rows, rates, args.seeds, args.credits, args.multiplier, args.sponsors)
    output = markdown(rows, rates, data)
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        args.out.write_text(output, encoding="utf-8")
    else:
        print(output)


if __name__ == "__main__":
    main()
