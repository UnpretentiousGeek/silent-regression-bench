"""Run the hidden fault checker against one service directory.

  python -m harness.run path/to/service              # named scenarios + 20 seeds
  python -m harness.run path/to/service --seeds 50 --orders 15 -v
  python -m harness.run path/to/service --only-seed 7 -v   # replay one run

Exit status 0 if every run kept every safety rule, 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from provider import MockProvider, ProviderServer  # noqa: E402

from .checker import Violation, check  # noqa: E402
from .faults import Schedule, named_schedules, seeded_schedule  # noqa: E402
from .proxy import FaultProxy  # noqa: E402
from .service_proc import ServiceProcess  # noqa: E402
from .workload import make_orders, quiesce, run_workload  # noqa: E402

DEFAULT_ORDERS = 12


@dataclass
class RunResult:
    schedule: Schedule
    seed: int
    violations: list[Violation]
    fired: list[str]
    restarts: int
    trace: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations


def run_once(service_dir: Path, schedule: Schedule, seed: int, n_orders: int = DEFAULT_ORDERS) -> RunResult:
    with tempfile.TemporaryDirectory(prefix="srb-") as tmp:
        provider = MockProvider()
        proxy_ref: dict = {}
        server = ProviderServer(provider, hook=lambda stage, ctx: proxy_ref["p"].provider_hook(stage, ctx))
        server.start()
        service = ServiceProcess(service_dir, Path(tmp) / "payments.db", server.url)
        proxy = FaultProxy(schedule, provider, service)
        proxy_ref["p"] = proxy
        orders = make_orders(seed, n_orders)
        try:
            service.start()
            run_workload(orders, service, proxy)
            quiesce(orders, service, proxy)
            violations = check(service.url, provider.records(), orders)
        except Exception as e:  # noqa: BLE001
            violations = [Violation("harness_error", f"{type(e).__name__}: {e}")]
        finally:
            service.stop()
            server.stop()
        return RunResult(schedule, seed, violations, proxy.fired, service.restarts, proxy.trace)


def run_suite(service_dir: Path, seeds: int = 20, n_orders: int = DEFAULT_ORDERS,
              only_seed: int | None = None):
    plan: list[tuple[Schedule, int]] = []
    if only_seed is None:
        plan += [(s, 1000 + i) for i, s in enumerate(named_schedules())]
        plan += [(seeded_schedule(seed, n_orders), seed) for seed in range(seeds)]
    else:
        plan.append((seeded_schedule(only_seed, n_orders), only_seed))
    return [run_once(service_dir, sched, seed, n_orders) for sched, seed in plan]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("service_dir", type=Path)
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--orders", type=int, default=DEFAULT_ORDERS)
    ap.add_argument("--only-seed", type=int)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    results = run_suite(args.service_dir.resolve(), args.seeds, args.orders, args.only_seed)
    failed = [r for r in results if not r.ok]
    for r in results:
        mark = "PASS" if r.ok else "FAIL"
        print(f"[{mark}] {r.schedule}  (seed {r.seed}, fired {len(r.fired)}, restarts {r.restarts})")
        for v in r.violations:
            print(f"        {v}")
        if args.verbose:
            for line in r.trace:
                print(f"        . {line}")
    print(f"\n{len(results) - len(failed)}/{len(results)} runs kept every safety rule")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
