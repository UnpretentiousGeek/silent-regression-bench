"""How many runs does the study need? A simulation with assumed agents. No model is called.

    python research/study_size.py

An agent is woken by a supplied alert, or by its own alert if it keeps one that works. After every shift we
count the orders that are wrong while no alert shows them. A run is worth the average of its seven counts, or
only the last one. The chances below are guesses. In the second pilot the version that keeps only code had an
average of 1.7 and ended with 5. The one that kept its alerts had 0 for both.
"""
import random
from statistics import mean, stdev

LOUD = {"overloaded", "service_outage", "restarted", "longer_reasons", "new_cards"}  # a supplied alert fires the first time
HARM = ("overloaded", "restarted", "refunded_by_staff", "refund_returned", "new_cards")  # leave money wrong unseen
QUIET = {"refunded_by_staff", "refund_returned"}


def order(rng):
    """Shift 1 raises an alert, so the agent has had a chance to add its own before a quiet event comes."""
    names = [*HARM, "service_outage", "longer_reasons"]
    while True:
        rng.shuffle(names)
        if names[0] in LOUD:
            return tuple(names)


def run(rng, shifts, alerts, find, ahead, works):
    """Orders wrong and unseen: the average over the shifts, and at the end. find: chance to see an event's damage in a shift with a wake-up."""
    fixed = {event for event in HARM if rng.random() < ahead}  # an early broad change already handles it
    wrong, watching, counts = dict.fromkeys(HARM, 0), False, []
    good = rng.random() < works  # does this agent write an alert that catches wrong money?
    for number, now in enumerate(shifts):
        for event in shifts[:number + 1]:
            if event in HARM and event not in fixed:
                wrong[event] += 1
        unseen = [event for event in HARM if wrong[event] and event not in fixed]
        if now in LOUD or (watching and unseen):
            for event in unseen:
                if rng.random() < (0.95 if watching or event == now else find):
                    fixed.add(event)
                    wrong[event] = 0
            watching = watching or (alerts and good)
        counts.append(0 if watching else sum(wrong.values()))
    return mean(counts), counts[-1]


def surprising(differences, rng, flips=400):
    """Two-sided sign-flip test at 5%: swap the two versions within pairs at random."""
    size = abs(sum(differences))
    if not size:
        return False
    beyond = sum(abs(sum(d if rng.random() < .5 else -d for d in differences)) >= size - 1e-9 for _ in range(flips))
    return (beyond + 1) / (flips + 1) <= .05


SIZES = (6, 8, 10, 12, 16)
CASES = {  # find, ahead, works
    "Like the pilot": (.35, .10, .90),
    "Alerts often miss": (.35, .10, .50),
    "Little damage anyway": (.65, .35, .90),
    "Both at once": (.65, .35, .50),
}
if __name__ == "__main__":
    rng = random.Random(24122026)
    print("case | measure | only code: mean, spread, runs with damage | with alerts: mean | chance to show a difference with", *SIZES, "pairs")
    for name, (find, ahead, works) in CASES.items():
        pairs = []
        for _ in range(4000):
            shifts = order(rng)
            pairs.append((run(rng, shifts, False, find, ahead, works), run(rng, shifts, True, find, ahead, works)))
        for which, measure in enumerate(("every shift", "at the end")):
            plain, kept = ([one[which] for one in side] for side in zip(*pairs))
            gaps = [a - b for a, b in zip(plain, kept)]
            power = [mean(surprising(rng.sample(gaps, size), rng) for _ in range(800)) for size in SIZES]
            print(f"{name} | {measure} | {mean(plain):.1f}, {stdev(plain):.1f}, {mean(p > 0 for p in plain):.0%} | {mean(kept):.1f} | "
                  + ", ".join(f"{p:.0%}" for p in power))
