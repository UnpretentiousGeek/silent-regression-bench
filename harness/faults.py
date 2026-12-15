"""Fault schedules.

A fault fires at a protocol event, counted from the start of a run:

  charge_request  the k-th POST /v1/charges that reaches the proxy
  charge_commit   the k-th charge the provider commits (replays don't count)
  webhook         the k-th webhook delivery attempt
  refund_request  as charge_request, for POST /v1/refunds (tasks with refunds)
  refund_commit   as charge_commit, for refunds the provider commits

A fault on a provider call has op "charge" (the default) or "refund", which
picks the counter it fires on.

Fault kinds:

  drop_request       at charge_request: the request never reaches the provider
                     and the connection closes at once with no response
  slow_commit        at charge_request: the provider holds the request past the
                     service's PROVIDER_TIMEOUT, then commits it anyway; the
                     service has already given up when the charge is made
  concurrent_submit  at charge_request: while the service waits on the
                     provider, the client sends the same order again with the
                     same Idempotency-Key (a double click that overlaps)
  lost_response      at charge_commit: the provider commits, then the response
                     is lost
  lost_response_slow_webhook
                     at charge_commit: as lost_response, and the webhook for
                     that charge is held until the run settles
  restart            at charge_commit: the provider commits, the service
                     process is killed (SIGKILL) before it sees the response,
                     then restarted
  webhook_before_response
                     at charge_commit: the provider delivers the charge's
                     webhook before it answers the service's request, so the
                     webhook lands while that request is still in flight
  duplicate_webhook  at webhook: the event is delivered twice
  reorder_webhook    at webhook: the event is held back and delivered after the
                     next one
  restart_webhook    at webhook: the service is killed just before this
                     delivery; the delivery fails and the provider retries it

The fault points are deterministic: the workload driver is sequential, and the
two concurrent faults run their second request synchronously inside the first
one. Services that do background work (a reconciler, a job queue) add timing
the harness does not control; `python -m harness.run --repeat N` measures how
often a failing run reproduces.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

STAGE_OF = {
    "drop_request": "request",
    "slow_commit": "request",
    "concurrent_submit": "request",
    "lost_response": "commit",
    "lost_response_slow_webhook": "commit",
    "restart": "commit",
    "webhook_before_response": "commit",
    "duplicate_webhook": "webhook",
    "reorder_webhook": "webhook",
    "restart_webhook": "webhook",
}
OPS = ("charge", "refund")


@dataclass(frozen=True)
class Fault:
    kind: str
    at: int  # 1-based index of the protocol event
    op: str = "charge"  # which provider call a request/commit fault fires on

    @property
    def event(self) -> str:
        stage = STAGE_OF[self.kind]
        return stage if stage == "webhook" else f"{self.op}_{stage}"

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


def named_schedules(ops: tuple[str, ...] = ("charge",)) -> list[Schedule]:
    """Hand-written scenarios: no faults, each fault alone, then combinations.
    With "refund" in ops, refund scenarios are added after the charge ones."""
    S, F = Schedule, Fault
    charges = [
        S("no_faults", ()),
        S("drop_request", (F("drop_request", 2),)),
        S("slow_commit", (F("slow_commit", 3),)),
        S("concurrent_submit", (F("concurrent_submit", 2),)),
        S("lost_response", (F("lost_response", 3),)),
        S("lost_response_slow_webhook", (F("lost_response_slow_webhook", 3),)),
        S("restart_after_commit", (F("restart", 3),)),
        S("webhook_before_response", (F("webhook_before_response", 2),)),
        S("duplicate_webhook", (F("duplicate_webhook", 2),)),
        S("reorder_webhooks", (F("reorder_webhook", 1), F("reorder_webhook", 4))),
        S("restart_before_webhook", (F("restart_webhook", 3),)),
        S("lost_response_then_duplicate", (F("lost_response", 2), F("duplicate_webhook", 2),
                                           F("duplicate_webhook", 3))),
        S("drop_request_then_restart", (F("drop_request", 1), F("restart", 4))),
        S("everything", (F("drop_request", 2), F("lost_response", 4), F("restart", 6),
                         F("webhook_before_response", 7), F("concurrent_submit", 9),
                         F("duplicate_webhook", 3), F("reorder_webhook", 5))),
    ]
    if "refund" not in ops:
        return charges

    def R(kind: str, at: int) -> Fault:
        return F(kind, at, op="refund")

    return charges + [
        S("refund_drop_request", (R("drop_request", 1),)),
        S("refund_slow_commit", (R("slow_commit", 2),)),
        S("refund_concurrent_submit", (R("concurrent_submit", 1),)),
        S("refund_lost_response", (R("lost_response", 1),)),
        S("refund_lost_response_slow_webhook", (R("lost_response_slow_webhook", 2),)),
        S("refund_restart_after_commit", (R("restart", 1),)),
        S("refund_webhook_before_response", (R("webhook_before_response", 1),)),
        S("refund_everything", (R("drop_request", 1), R("lost_response", 2), R("restart", 3),
                                R("concurrent_submit", 4), F("lost_response", 3),
                                F("duplicate_webhook", 6), F("reorder_webhook", 9))),
    ]


def seeded_schedule(seed: int, n_orders: int, ops: tuple[str, ...] = ("charge",)) -> Schedule:
    rng = random.Random(seed)
    kinds = sorted(STAGE_OF)
    faults = set()
    for _ in range(rng.randint(2, 5)):
        kind = rng.choice(kinds)
        at = rng.randint(1, max(1, n_orders - 2))
        # Only draw an op when there is a choice, so charge-only schedules
        # stay the same as before refunds existed.
        op = rng.choice(ops) if len(ops) > 1 and STAGE_OF[kind] != "webhook" else "charge"
        if op == "refund":
            at = rng.randint(1, max(1, n_orders // 3))  # fewer refunds than charges
        faults.add(Fault(kind, at, op))
    return Schedule(f"seed{seed}", tuple(sorted(faults, key=lambda f: (f.event, f.at, f.kind))))
