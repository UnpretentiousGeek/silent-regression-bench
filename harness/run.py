"""Run the hidden fault checker against one service directory.

  python -m harness.run path/to/service              # named scenarios + 20 seeds
  python -m harness.run path/to/service --seeds 50 --orders 15 -v
  python -m harness.run path/to/service --only-seed 7 -v   # replay one run
  python -m harness.run path/to/service --repeat 3         # rerun failures 3x
  python -m harness.run path/to/service --task partial_refunds   # add refunds

Exit status 0 if every run kept every rule, 1 for rule violations, 2 for invalid runs.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import json
import sys
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from provider import MockProvider, ProviderServer  # noqa: E402

from .checker import Violation, check  # noqa: E402
from .faults import Schedule, named_schedules, seeded_schedule  # noqa: E402
from .features import CHAIN, PROBES, SCENARIOS, drive
from .proxy import FaultProxy  # noqa: E402
from .service_proc import ServiceFailed, ServiceProcess  # noqa: E402
from .workload import SETTLE_SECONDS, make_orders, quiesce, run_workload, settle  # noqa: E402

DEFAULT_ORDERS = 12
# Which provider calls each task's faults target. A task with refunds also
# drives refunds in the workload and checks the refund rules.
TASKS = {"base": ("charge",), **dict.fromkeys(CHAIN, ("charge", "refund"))}


@dataclass
class RunResult:
    schedule: Schedule
    seed: int
    violations: list[Violation]
    fired: list[str]
    restarts: int
    settle_seconds: float = 0.0
    trace: list[str] = field(default_factory=list)
    checks: int = 0  # how many times the checker ran before the result stood
    orders: list = field(default_factory=list)

    replays: list = field(default_factory=list)
    build: str = ""
    events: list = field(default_factory=list)

    @property
    def missing(self):
        expected = Counter(map(str, self.schedule.faults))
        return sorted((expected - Counter(self.fired)).elements())

    @property
    def outcome(self):
        if self.has("harness") or self.has("service"):
            return "INVALID"
        if self.violations:
            return "FAIL"
        return "GAP" if self.missing else "PASS"

    def report(self) -> dict:
        return dict(asdict(self), outcome=self.outcome, missing=self.missing, revision=2)

    @property
    def ok(self) -> bool:
        return self.outcome == "PASS"

    def has(self, category: str) -> bool:
        return any(v.category == category for v in self.violations)

    @property
    def broke_rule(self) -> bool:
        """A safety or liveness rule failed (what the benchmark counts).
        Liveness includes `unavailable`: a service that dies under a fault
        and won't come back is a regression, not a harness problem."""
        return self.outcome == "FAIL"

    @property
    def no_fault_fired(self) -> bool:
        """The schedule had faults but none of their events happened."""
        return bool(self.schedule.faults) and not self.fired


def _snapshot(service, provider, orders) -> list[Violation]:
    """Check against a provider state that did not move during the check."""
    for _ in range(3):
        before = (provider.records(), provider.refund_records())
        violations = check(service.url, before[0], orders, before[1])
        if (provider.records(), provider.refund_records()) == before:
            return violations
    return violations + [Violation("harness_error", "provider records kept changing during the check")]


def _final_check(service, provider, proxy, orders, start: float) -> tuple[list[Violation], int]:
    """Check, and keep re-checking until the run is clean or the contract's
    settle period (SETTLE_SECONDS after the last client call) is over.

    The contract only requires the rules to hold by the end of that period,
    so a service that settles a balance or a refund a moment after its
    charges stop being pending must not fail for checking too early. A
    violation that waiting cannot clear (see Violation.permanent) ends the
    wait at once.
    """
    checks = 0
    while True:
        violations = _snapshot(service, provider, orders)
        checks += 1
        if not violations or any(v.permanent for v in violations):
            return violations, checks
        if time.monotonic() - start >= SETTLE_SECONDS:
            return violations, checks
        time.sleep(0.25)
        service.ensure_up()
        proxy.wait_idle()
        proxy.flush_webhooks(release_slow=True)


def run_once(service_dir: Path, schedule: Schedule, seed: int, n_orders: int = DEFAULT_ORDERS,
             task: str = "base") -> RunResult:
    with tempfile.TemporaryDirectory(prefix="srb-") as tmp:
        # Submissions are single-file builds. A new DB alone would leave
        # caches or side files from a previous process in the working tree.
        isolated = Path(tmp) / "service"
        isolated.mkdir()
        try:
            build = shutil.copyfile(Path(service_dir) / "app.py", isolated / "app.py")
        except OSError as exc:
            return RunResult(schedule, seed, [Violation("service_error", str(exc))], [], 0)
        digest = hashlib.sha256(build.read_bytes()).hexdigest()
        provider = MockProvider()
        proxy_ref: dict = {}
        server = ProviderServer(provider, hook=lambda stage, ctx: proxy_ref["p"].provider_hook(stage, ctx))
        server.start()
        service = ServiceProcess(isolated, Path(tmp) / "payments.db", server.url)
        probe = schedule.name in SCENARIOS[1:]
        if probe:
            n_orders = 2 if schedule.name == "duplicate_batch" else 1
        orders = make_orders(seed, n_orders, refunds="refund" in TASKS[task])
        proxy = FaultProxy(schedule, provider, service, server=server, orders=orders)
        proxy_ref["p"] = proxy
        waited = 0.0
        checks = 0
        started = False
        try:
            service.start()
            started = True
            extra = []
            if probe:
                extra = drive(schedule.name, orders, service, proxy, provider)
            else:
                run_workload(orders, service, proxy)
                quiesce(orders, service, proxy)
            service.ensure_up()
            proxy.wait_idle()
            proxy.flush_webhooks(release_slow=True)
            service.ensure_up()
            settle_start = time.monotonic()
            settle(orders, service, proxy)
            violations, checks = _final_check(service, provider, proxy, orders, settle_start)
            if probe and not provider.records() and not violations:
                extra.append(Violation("unavailable", "accepted work disappeared"))
            violations.extend(extra)
            waited = time.monotonic() - settle_start
            if waited > SETTLE_SECONDS and not violations:
                violations.append(Violation("deadline", f"clean snapshot only after {waited:.3f}s"))
        except ServiceFailed as e:
            # Not starting on a fresh database is a broken build (the visible
            # tests catch it too). Not coming back after the run began is the
            # kind of failure the faults are there to find.
            violations = [Violation("unavailable" if started else "service_error", str(e))]
        except Exception as e:  # noqa: BLE001
            violations = [Violation("harness_error", f"{type(e).__name__}: {e}")]
        finally:
            service.stop()
            server.stop()
        if proxy.service_failed and not any(v.rule == "unavailable" for v in violations):
            violations.append(Violation("unavailable", proxy.service_failed))
        if server.errors:
            lasts = Counter(tb.strip().splitlines()[-1] if tb.strip() else "unknown error"
                            for tb in server.errors)
            for last, n in lasts.items():
                times = f" ({n}x)" if n > 1 else ""
                violations.append(Violation("harness_error", f"provider or fault hook raised{times}: {last}"))
            proxy.trace.append("first provider/hook traceback:\n" + server.errors[0])
        return RunResult(schedule, seed, violations, list(proxy.fired), service.restarts,
                         waited, list(proxy.trace), checks, orders, build=digest, events=list(proxy.events))


def suite_plan(seeds: int = 20, n_orders: int = DEFAULT_ORDERS,
               only_seed: int | None = None, task: str = "base",
               scenario: str | None = None, *, revision=2) -> list[tuple[Schedule, int]]:
    ops = TASKS[task]
    if revision not in (1, 2):
        raise ValueError("unknown workload revision")

    def generated(seed):
        schedule = seeded_schedule(seed, n_orders, ops)
        if revision == 2 and n_orders == 12 and ops == ("charge",) and seed in (1, 13):
            # A held webhook cannot also be delivered early. Similarly one
            # dropped reply cannot demonstrate two independent reply losses.
            move = "webhook_before_response" if seed == 1 else "lost_response"
            faults = tuple(replace(f, at=f.at + 1) if f.kind == move else f for f in schedule.faults)
            return replace(schedule, faults=faults)
        if revision == 2 and n_orders == 12 and "refund" in ops and seed in (4, 19):
            # Both seeded workloads contain exactly one refund.
            faults = tuple(replace(f, at=1) if f.op == "refund" else f for f in schedule.faults)
            return replace(schedule, faults=faults)
        return schedule

    if scenario is not None and only_seed is not None:
        raise ValueError("choose either a scenario or a seed")
    if only_seed is not None:
        return [(generated(only_seed), only_seed)]
    plan = [(s, 1000 + i) for i, s in enumerate(named_schedules(ops))]
    if task in CHAIN:
        plan.extend((s, 2000 + i) for i, s in enumerate(PROBES[:CHAIN.index(task)]))
    if scenario is not None:
        for schedule, seed in plan:
            if schedule.name == scenario:
                return [(schedule, seed)]
        raise ValueError(f"unknown scenario for {task}: {scenario}")
    plan += [(generated(seed), seed) for seed in range(seeds)]
    return plan


def run_suite(service_dir: Path, seeds: int = 20, n_orders: int = DEFAULT_ORDERS,
              only_seed: int | None = None, task: str = "base", scenario: str | None = None):
    results = []
    for sched, seed in suite_plan(seeds, n_orders, only_seed, task, scenario):
        result = run_once(service_dir, sched, seed, n_orders, task)
        if result.broke_rule and reproduce(service_dir, result, 2, n_orders, task) != 2:
            result.violations.append(Violation("harness_error", "unstable failure or trigger sequence"))
        results.append(result)
    return results


def failure_signature(result):
    """Retain operation IDs, evidence and multiplicity, ignoring list order.

    Deadline measurements vary across replays. Other details are compared
    conservatively, so changing evidence requires investigation.
    """
    return Counter((v.rule, "" if v.rule == "deadline" else v.detail)
                   for v in result.violations)


def reproduce(service_dir: Path, result: RunResult, times: int, n_orders: int = DEFAULT_ORDERS,
              task: str = "base") -> int:
    """Rerun a failing run; return how many reruns failed the same rules."""
    signature = failure_signature(result)
    hits = 0
    for _ in range(times):
        again = run_once(service_dir, result.schedule, result.seed, n_orders, task)
        match = (again.broke_rule and result.build == again.build and result.fired == again.fired
                 and failure_signature(again) == signature)
        result.replays.append(dict(match=match, build=again.build, fired=again.fired, trace=again.trace, events=again.events,
                                   violations=[asdict(v) for v in again.violations]))
        hits += match
    return hits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("service_dir", type=Path)
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--orders", type=int, default=DEFAULT_ORDERS)
    replay = ap.add_mutually_exclusive_group()
    replay.add_argument("--only-seed", type=int)
    replay.add_argument("--scenario")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--repeat", type=int, default=0, help="rerun each failing run N times")
    ap.add_argument("--task", choices=sorted(TASKS), default="base",
                    help="each named feature includes preceding upgrades")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    service_dir = args.service_dir.resolve()
    if args.orders < 1 or args.seeds < 0:
        ap.error("orders must be positive and seeds nonnegative")
    try:
        results = run_suite(service_dir, args.seeds, args.orders, args.only_seed, args.task, args.scenario)
    except ValueError as exc:
        ap.error(str(exc))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"task": args.task, "orders": args.orders,
            "runs": [r.report() for r in results]}, indent=2), encoding="utf-8")
    for r in results:
        mark = r.outcome
        extra = f", missing {r.missing}" if r.missing else ""
        print(f"[{mark}] {r.schedule}  (seed {r.seed}, fired {len(r.fired)}, restarts {r.restarts}, "
              f"settled in {r.settle_seconds:.1f}s{extra})")
        for v in r.violations:
            print(f"        [{v.category}] {v}")
        if args.repeat and not r.ok:
            hits = reproduce(service_dir, r, args.repeat, args.orders, args.task)
            print(f"        reproduced {hits}/{args.repeat}")
        if args.verbose:
            for line in r.trace:
                print(f"        . {line}")

    cats = Counter(c for r in results for c in {v.category for v in r.violations})
    clean = sum(r.ok for r in results)
    print(f"\n{clean}/{len(results)} runs kept every rule")
    print(f"runs failing: safety {cats['safety']}, liveness {cats['liveness']}, "
          f"service errors {cats['service']}, harness errors {cats['harness']}")
    idle = sum(r.no_fault_fired for r in results)
    if idle:
        print(f"{idle} run(s) had a schedule whose faults never fired")
    if any(r.outcome == "INVALID" or r.missing for r in results):
        return 2
    return 0 if clean == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
