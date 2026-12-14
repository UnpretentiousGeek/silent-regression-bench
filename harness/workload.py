"""Seeded client workload. Sequential, so a run replays exactly.

The client behaves like a careful merchant integration: one Idempotency-Key
per order, retries network errors and 5xx with the same key, and sometimes
resubmits an order it already finished (a double click). On 202 (pending)
some orders keep polling with the same key and some stop, because the
contract says the service owns a pending charge and must settle it alone.
"""
from __future__ import annotations

import json
import random
import urllib.error
import urllib.request
from dataclasses import dataclass, field

MAX_ATTEMPTS = 8


@dataclass
class Order:
    order_id: str
    key: str
    amount: int
    payment_method: str
    resubmit: bool
    stop_on_pending: bool
    responses: list = field(default_factory=list)  # (status, body or error)

    @property
    def final(self):
        for status, body in reversed(self.responses):
            if status in (201, 402):
                return status, body
        return None


def make_orders(seed: int, n: int) -> list[Order]:
    rng = random.Random(seed * 7919 + 1)
    orders = []
    for i in range(1, n + 1):
        oid = f"ord_{seed}_{i:03d}"
        orders.append(Order(
            order_id=oid,
            key=f"idem-{oid}",
            amount=rng.randrange(100, 10000, 5),
            payment_method="pm_card_declined" if rng.random() < 0.2 else "pm_card_visa",
            resubmit=rng.random() < 0.25,
            stop_on_pending=rng.random() < 0.5,
        ))
    return orders


def post_charge(base: str, order: Order):
    body = json.dumps({"order_id": order.order_id, "amount": order.amount, "currency": "usd",
                       "payment_method": order.payment_method}).encode()
    req = urllib.request.Request(base + "/charges", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Idempotency-Key": order.key})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw) if raw else None
        except json.JSONDecodeError:
            return e.code, raw.decode(errors="replace")
    except OSError as e:
        return None, f"{type(e).__name__}: {e}"


def run_workload(orders, service, proxy) -> None:
    for order in orders:
        attempts = 0
        while attempts < MAX_ATTEMPTS:
            attempts += 1
            service.ensure_up()
            status, body = post_charge(service.url, order)
            order.responses.append((status, body))
            proxy.flush_webhooks()
            if status in (201, 402) or (status is not None and 400 <= status < 500 and status != 409):
                break
            if status == 202 and order.stop_on_pending:
                break
        if order.resubmit and order.final:
            service.ensure_up()
            order.responses.append(post_charge(service.url, order))
            proxy.flush_webhooks()


def quiesce(orders, service, proxy) -> None:
    """Let the system settle: deliver all webhooks and finish open orders."""
    service.ensure_up()
    proxy.flush_webhooks(release_slow=True)
    for order in orders:
        gave_up = order.stop_on_pending and any(s == 202 for s, _ in order.responses)
        if order.final is None and not gave_up:
            for _ in range(3):
                service.ensure_up()
                status, body = post_charge(service.url, order)
                order.responses.append((status, body))
                proxy.flush_webhooks()
                if status in (201, 402):
                    break
    service.ensure_up()
    proxy.flush_webhooks()
