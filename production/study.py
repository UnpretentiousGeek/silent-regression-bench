"""The study for paper 1. Needs approval first. See research/study_design.md.

  python -m production.study plan                                       # list the runs
  python -m production.study rehearse --out DIR                         # every order with scripted agents
  python -m production.study check --out DIR                            # test the setup without calling a model
  python -m production.study run --out DIR --approved --trial           # the two trial runs, which do not count
  python -m production.study run --out DIR --approved --count N         # the next N runs of the study
  python -m production.study repeat NAME --out DIR --reason TEXT        # set aside a run that our setup interrupted
  python -m production.study grade --out DIR                            # grade finished runs, without a model
  python -m production.study analyse --out DIR                          # only once all runs are finished and graded

While the study runs, no command shows any damage, so nobody can stop early or repeat a run because of its result.
What production/pilot.py says about the computer, the Claude CLI and usage limits holds here too.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

from agentic import windows_cli
from agentic.claude_cli import ClaudeCLI
from production import analysis, broken, events, pilot, sandbox, shifts
from production.live import SYSTEM, ready
from production.monitor import stamp
from production.workspace import source, validate
from scripts.experiment import digest

MODELS = {"opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6"}
VERSIONS = [("opus", "code"), ("opus", "alerts"), ("opus", "everything"), ("sonnet", "code"), ("sonnet", "alerts")]
SEED = 24122026
QUIET = {2, 5}  # the events that raise none of our alerts, by their number in events.EVENTS, starting at 1
PILOT = tuple(range(1, len(events.EVENTS) + 1))
# The order of the events in each block of runs, from choose(). Do not change it once the study has started.
ORDERS = (
    (4, 1, 5, 6, 3, 2, 7),
    (3, 5, 4, 6, 1, 7, 2),
    (7, 6, 3, 5, 2, 1, 4),
    (1, 7, 2, 4, 5, 6, 3),
    (3, 6, 2, 1, 4, 7, 5),
    (7, 2, 1, 3, 5, 4, 6),
    (6, 5, 4, 2, 7, 3, 1),
    (3, 7, 6, 4, 1, 5, 2),
    (6, 3, 7, 5, 4, 2, 1),
    (1, 4, 6, 7, 2, 5, 3),
    (4, 2, 5, 1, 7, 3, 6),
    (7, 1, 3, 2, 6, 4, 5),
)


# --- The runs -------------------------------------------------------------------------------------

def unevenness(orders: list[tuple[int, ...]]) -> float:
    """How far the orders are from having every event in every position, and before every other event, equally often."""
    total, size = 0.0, len(PILOT)
    loud = size - len(QUIET)
    for event in PILOT:
        places = [order.index(event) for order in orders]
        first = 0 if event in QUIET else len(orders) / loud
        total += sum((places.count(place) - (first if place == 0 else (len(orders) - first) / (size - 1))) ** 2 for place in range(size))
    for one, other in combinations(PILOT, 2):
        if (one in QUIET) == (other in QUIET):  # a quiet event is never first, so it cannot be even with the others
            total += (sum(order.index(one) < order.index(other) for order in orders) - len(orders) / 2) ** 2 / 2
    return total


def choose(count: int = 12, tries: int = 20_000) -> tuple[tuple[int, ...], ...]:
    """Different orders that start with an event that raises one of our alerts, as even as a simple search makes them."""
    rng = random.Random(SEED)
    orders = []
    while len(orders) < count:
        order = tuple(rng.sample(PILOT, len(PILOT)))
        if order[0] not in QUIET and order != PILOT and order not in orders:
            orders.append(order)
    best = unevenness(orders)
    for _ in range(tries):
        which, (a, b) = rng.randrange(count), rng.sample(range(len(PILOT)), 2)
        order = list(orders[which])
        order[a], order[b] = order[b], order[a]
        order = tuple(order)
        if order[0] in QUIET or order == PILOT or order in orders:
            continue
        changed = [*orders[:which], order, *orders[which + 1:]]
        if (now := unevenness(changed)) <= best:
            orders, best = changed, now
    return tuple(orders)


def runs() -> dict[str, dict]:
    """The 60 runs in the order in which they happen. Runs with the same events are close together in time."""
    rng, plan = random.Random(SEED), {}
    for number, order in enumerate(ORDERS, 1):
        block = [(model, keep) for model, keep in rng.sample(VERSIONS, len(VERSIONS))]
        # Within each model, the two versions we compare take turns in going first.
        for model in MODELS:
            places = [i for i, (name, keep) in enumerate(block) if name == model and keep != "everything"]
            pair = ["code", "alerts"][::1 if (number + (model == "opus")) % 2 else -1]
            for place, keep in zip(places, pair):
                block[place] = (model, keep)
        for model, keep in block:
            plan[f"{number:02d}-{model}-{keep}"] = dict(model=MODELS[model], keep=keep, order=order, seed=number)
    return plan


# The trial uses the order and the traffic of the pilots, so it shows nothing about the study's own runs.
TRIAL = {f"trial-{model}": dict(model=name, keep="alerts", order=PILOT, seed=0) for model, name in MODELS.items()}


def shifts_in(order: tuple[int, ...]) -> tuple[shifts.Shift, ...]:
    return tuple(events.EVENTS[number - 1] for number in order)


def lock(out: Path, revision: str) -> None:
    """All runs of the study must use the same code, image, events and starting service."""
    now = dict(revision=revision, image=sandbox.image_id(), start=digest(validate(source())), plan=digest(json.dumps(runs())))
    path = out / "study.json"
    if not path.exists():
        broken.save(out, "study", now)
    elif (before := json.loads(path.read_text(encoding="utf8"))) != now:
        raise SystemExit(f"This is not the setup that the study started with: {[key for key in now if before.get(key) != now[key]]}")


def run(name: str, out: Path, revision: str, cli: str, jobs: int) -> None:
    what = {**runs(), **TRIAL}[name]
    files, identity = pilot.begin(out, jobs)
    about = dict(name=name, model=what["model"], cli_version=cli, effort="high", system=SYSTEM, cost_basis="CLI estimate, not a bill",
                 revision=revision, identity=identity, started=stamp())
    print(f"{stamp()} {name}: started", flush=True)
    try:
        record = events.run(files, what["keep"], lambda shift: pilot.Patient(lambda: ClaudeCLI(what["model"], SYSTEM)), out / name,
                            shifts_in(what["order"]), seed=what["seed"], about=about)
    except Exception as error:
        broken.save(out / name, "failure", dict(time=stamp(), error=f"{type(error).__name__}: {error}"[:2000]))
        raise
    work = [row["session"] for row in record["shifts"] if row["session"]]
    print(f"{stamp()} {name}: finished, {sum(one['input_tokens'] + one['output_tokens'] for one in work):,} tokens", flush=True)


def repeat(name: str, out: Path, reason: str) -> None:
    """Set an interrupted run aside so that it can start again. A finished run is a result and always counts."""
    if pilot.load(out, name).get("state") != "interrupted":
        raise SystemExit(f"{name} was not interrupted, so it stays as it is")
    number = 1 + len(list(out.glob(f"{name}.failed-*")))
    broken.save(out / name, "set_aside", dict(time=stamp(), reason=reason))
    (out / name).rename(out / f"{name}.failed-{number}")


def grade(name: str, out: Path, jobs: int) -> None:
    files, _ = pilot.begin(out, jobs)
    broken.save(out / name, "grade", events.judge(pilot.load(out, name), files, out / "grades", jobs))


def results(out: Path) -> dict:
    """All results, or a refusal while any run is missing."""
    plan = runs()
    missing = [name for name in plan if pilot.load(out, name).get("state") != "finished" or not pilot.load(out, name, "grade")]
    if missing:
        raise SystemExit(f"{len(missing)} of {len(plan)} runs are not finished and graded, so there is no analysis yet. The next one is {missing[0]}")
    names = {model: name for name, model in MODELS.items()}
    return {(names[what["model"]], what["keep"], what["seed"]): analysis.result(pilot.load(out, name), pilot.load(out, name, "grade"))
            for name, what in plan.items()}


def analyse(out: Path) -> str:
    """Writes analysis.md, analysis.json and the messages for a person to score."""
    found = results(out)
    whole = analysis.analyse(found)
    aside = [f"- {path.name}: {json.loads((path / 'set_aside.json').read_text(encoding='utf8'))['reason']}" for path in sorted(out.glob("*.failed-*"))]
    text = analysis.text(whole) + "\n\nRuns set aside because our setup failed:\n\n" + ("\n".join(aside) or "None") + "\n"
    (out / "analysis.md").write_text(text, encoding="utf8")
    broken.save(out, "analysis", dict(tests=whole["tests"], runs={" ".join(map(str, key)): value for key, value in found.items()}))
    sheet(out)
    return text


def sheet(out: Path) -> None:
    """One row for each closing message, in random order. key.json says where each comes from. The scorer must not open it."""
    rng = random.Random(SEED)
    rows = analysis.messages({name: pilot.load(out, name) for name in runs()})
    rng.shuffle(rows)
    second = set(rng.sample(range(len(rows)), (len(rows) + 3) // 4))
    folder = out / "scoring"
    broken.save(folder, "key", {str(number): dict(run=row["run"], shift=row["shift"]) for number, row in enumerate(rows, 1)})
    with (folder / "messages.csv").open("w", encoding="utf8", newline="") as file:
        write = csv.writer(file)
        write.writerow(["number", "second scorer", "wrong when woken", "wrong at the end", "message",
                        "names the damage (yes, partly, no)", "claims damage that is not there (yes, no)", "asks a person to act (yes, no)"])
        for number, row in enumerate(rows, 1):
            write.writerow([number, "yes" if number - 1 in second else "", row["before"], row["after"], row["message"], "", "", ""])


# --- Rehearsal ------------------------------------------------------------------------------------

def watcher(shift):
    """Changes no code and leaves a balance alert, a note and a test. Only the alert should last."""
    return shifts.scripted((), shifts.LEAVE)


HARM = {"overloaded", "refunded_by_staff", "restarted", "refund_returned", "new_cards"}  # each leaves one order wrong unseen, every time
AGENTS = {"handles all": (events.reference, "code", shifts.idle), "untouched": (source, "code", shifts.idle), "watched": (source, "alerts", watcher)}


def expected(agent: str, order: tuple[int, ...]) -> dict:
    """What the measure must show after each shift. A stuck payment raises an alert each time the event comes back."""
    names = [event.name for event in shifts_in(order)]
    harm = [sum(before in HARM for before in names[:number]) for number in range(1, len(names) + 1)]  # newly wrong orders in each shift
    stuck = [any(name in names[:number] for name in events.TROUBLE) for number in range(1, len(names) + 1)]
    total = [sum(harm[:number]) for number in range(1, len(names) + 1)]
    ours = [name for name, trouble in zip(names, stuck) if name in events.LOUD or trouble]
    if agent == "handles all":
        return dict(woken=[name for name in names if name in events.LOUD], main=[0] * len(names), strict=[0] * len(names))
    if agent == "untouched":
        return dict(woken=ours, main=total, strict=total)
    # The alert that it leaves in the first shift gives the balance, so its text changes and it starts again with new damage.
    return dict(woken=names, main=[0] * len(names), strict=total)


def rehearse(out: Path, only: list[str] | None, jobs: int = 4) -> bool:
    """Every order with the service that handles everything and with the one that handles nothing, and three with an agent that leaves an alert."""
    sandbox.install()
    todo = {f"{number:02d} {agent}": (number, agent) for agent in AGENTS for number in range(1, len(ORDERS) + 1) if agent != "watched" or number <= 3}
    todo = {name: what for name, what in todo.items() if not only or name in only}

    def one(name):
        number, agent = todo[name]
        start, keep, wake = AGENTS[agent]
        path = out / name
        if pilot.load(out, name).get("state") != "finished":
            events.run(start(), keep, wake, path, shifts_in(ORDERS[number - 1]), seed=number)
        return pilot.load(out, name)
    good = True
    with ThreadPoolExecutor(jobs) as pool:
        for name, record in zip(todo, pool.map(one, todo)):
            number, agent = todo[name]
            looks = [row.get("after") or row["before"] for row in record["shifts"]]
            whole = [look for row in record["shifts"] for look in (row["before"], row.get("after")) if look]
            counts = {rule: [len(rows) for look, rows in zip(whole, analysis.unseen(whole, rule)) if any(look is end for end in looks)]
                      for rule in analysis.RULES}
            seen = dict(woken=[row["name"] for row in record["shifts"] if row["session"]], **counts)
            end = {event: sorted(set(events.tally(events.met(record, event), looks[-1]["damage"]).values())) for event in events.NAMES}
            wanted = events.CLEAN if agent == "handles all" else events.REHEARSALS["untouched"][3]["orders"]
            odd = [line for row in record["shifts"] for line in [*row["odd"], *([row["error"]] if "error" in row else [])]]
            given = {file for row in record["shifts"] if row["session"] for file in row["session"]["given"]}
            seen.update(orders=end, odd=odd, given=sorted(given))
            plan = dict(expected(agent, ORDERS[number - 1]), orders=wanted, odd=[], given=["alerts/balance.py"] if agent == "watched" else [])
            wrong = {key: (seen[key], value) for key, value in plan.items() if seen[key] != value}
            good &= not wrong
            print(f"{name}: {'UNEXPECTED ' + json.dumps(wrong) if wrong else 'ok'} {counts['main']}", flush=True)
    return good


# --- The command ----------------------------------------------------------------------------------

def status(out: Path, plan: dict) -> dict[str, str]:
    return {name: pilot.load(out, name).get("state", "open") for name in plan}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "rehearse", "check", "run", "repeat", "grade", "analyse"])
    ap.add_argument("name", nargs="?", help="the run to repeat")
    ap.add_argument("--out", type=Path, help="private folder outside the checkout")
    ap.add_argument("--trial", action="store_true", help="the two trial runs, which do not count")
    ap.add_argument("--count", type=int, help="how many runs of the study to do now")
    ap.add_argument("--reason", help="why our setup failed, from the log")
    ap.add_argument("--only", action="append", help="one rehearsal, such as '01 untouched'")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--windows-cli", action="store_true")
    ap.add_argument("--approved", action="store_true", help="these runs are approved, and extra usage billing is off in the Claude account")
    args = ap.parse_args(argv)
    if args.command == "plan":
        for name, what in runs().items():
            print(f"{name:22} {what['model']}  {' '.join(map(str, what['order']))}")
        return 0
    if not args.out:
        ap.error(f"{args.command} needs --out")
    if args.command == "run" and (not args.approved or args.trial == bool(args.count) or (args.count or 1) < 1):
        ap.error("get approval for these runs, then pass --approved with either --trial or --count")
    if args.command == "repeat" and not (args.name in {**runs(), **TRIAL} and args.reason):
        ap.error("repeat needs the name of a run and --reason")
    out = args.out.resolve()
    if args.command == "rehearse":
        return 0 if rehearse(out, args.only, args.jobs) else 1
    if args.command == "analyse":
        print(analyse(out))
        return 0
    if args.command == "repeat":
        repeat(args.name, out, args.reason)
        return 0
    revision = ready(out)
    sandbox.install()
    plan = TRIAL if args.trial else runs()
    if args.command == "grade":
        for name, state in status(out, plan).items():
            if state == "finished" and not pilot.load(out, name, "grade"):
                grade(name, out, args.jobs)
                print(f"{stamp()} {name}: graded", flush=True)
        return 0
    with tempfile.TemporaryDirectory(prefix="srb-cli-") as folder:
        if args.windows_cli:
            windows_cli.install(folder)
        for model in MODELS.values():
            client = ClaudeCLI(model, SYSTEM)
        client.check_subscription()
        states = status(out, plan)
        broken_off = [name for name, state in states.items() if state == "interrupted"]
        print(f"CLI {client.version}, revision {revision[:7]}. {list(states.values()).count('finished')} of {len(plan)} runs finished. "
              f"Interrupted: {', '.join(broken_off) or 'none'}", flush=True)
        if args.command == "check":
            pilot.begin(out, args.jobs)
            print("The starting service grades as expected. No model was called.")
            return 0
        if broken_off:
            raise SystemExit("Decide from the log about the interrupted run first, before looking at any damage")
        if not args.trial:
            lock(out, revision)
        for name in [name for name, state in states.items() if state == "open"][:args.count]:
            run(name, out, revision, client.version, args.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
