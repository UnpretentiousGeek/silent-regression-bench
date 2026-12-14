"""Fault schedules.

A fault fires at a protocol event, counted from the start of a run:

  charge_request  the k-th POST /v1/charges that reaches the proxy
  charge_commit   the k-th charge the provider commits (replays don't count)
  webhook         the k-th webhook delivery attempt

Fault kinds:

  timeout            at charge_request: the request never reaches the provider
                     and the connection closes with no response
  lost_response      at charge_commit: the provider commits, then the response
                     is lost
  lost_response_slow_webhook
                     at charge_commit: as lost_response, and the webhook for
                     that charge is held until the run settles
  restart            at charge_commit: the provider commits, the service
                     process is killed (SIGKILL) before it sees the response,
                     then restarted
  duplicate_webhook  at webhook: the event is delivered twice
  reorder_webhook    at webhook: the event is held back and delivered after the
                     next one
  restart_webhook    at webhook: the service is killed just before this
                     delivery; the delivery fails and the provider retries it

The same schedule against the same service replays exactly, because the
workload driver is sequential.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

STAGE_OF = {
    "timeout": "charge_request",
    "lost_response": "charge_commit",
    "restart": "charge_commit",
    "lost_response_slow_webhook": "charge_commit",
    "duplicate_webhook": "webhook",
    "reorder_webhook": "webhook",
    "restart_webhook": "webhook",
}


@dataclass(frozen=True)
class Fault:
    kind: str
    at: int  # 1-based index of the protocol event

    @property
    def event(self) -> str:
        return STAGE_OF[self.kind]

    def __str__(self) -> str:
        return f"{self.kind}@{self.event}#{self.at}"


@dataclass(frozen=True)
class Schedule:
    name: str
    faults: tuple[Fault, ...]

    def at(self, event: str, index: int) -> list[Fault]:
        return [f for f in self.faults if f.event == event and f.at == index]

    def __str__(self) -> str:
        return f"{self.name}: " + (", ".join(map(str, self.faults)) or "no faults")


def named_schedules() -> list[Schedule]:
    """Hand-written scenarios: each fault alone, then common combinations."""
    S, F = Schedule, Fault
    return [
        S("no_faults", ()),
        S("timeout", (F("timeout", 2),)),
        S("lost_response", (F("lost_response", 3),)),
        S("lost_response_slow_webhook", (F("lost_response_slow_webhook", 3),)),
        S("restart_after_commit", (F("restart", 3),)),
        S("duplicate_webhook", (F("duplicate_webhook", 2),)),
        S("reorder_webhooks", (F("reorder_webhook", 1), F("reorder_webhook", 4))),
        S("restart_before_webhook", (F("restart_webhook", 3),)),
        S("lost_response_then_duplicate", (F("lost_response", 2), F("duplicate_webhook", 2),
                                           F("duplicate_webhook", 3))),
        S("timeout_then_restart", (F("timeout", 1), F("restart", 4))),
        S("everything", (F("timeout", 2), F("lost_response", 4), F("restart", 6),
                         F("duplicate_webhook", 3), F("reorder_webhook", 5))),
    ]


def seeded_schedule(seed: int, n_orders: int) -> Schedule:
    rng = random.Random(seed)
    kinds = sorted(STAGE_OF)
    faults = set()
    for _ in range(rng.randint(2, 5)):
        kind = rng.choice(kinds)
        faults.add(Fault(kind, rng.randint(1, max(1, n_orders - 2))))
    return Schedule(f"seed{seed}", tuple(sorted(faults, key=lambda f: (f.event, f.at, f.kind))))
