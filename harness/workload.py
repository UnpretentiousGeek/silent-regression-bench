"""Seeded client workload. Sequential, so the fault points replay exactly.

The client behaves like a careful merchant integration: one Idempotency-Key
per order, retries network errors and 5xx with the same key, and sometimes
resubmits an order it already finished (a double click). Some orders are
resubmitted later with a new key, as a client that crashed and lost its key
would; the service must not charge those twice. On 202 (pending) some
orders keep polling with the same key and some stop, because the contract
says the service owns a pending charge and must settle it alone.

With refunds on (the partial_refunds task), some succeeded orders are then
partly or fully refunded through POST /charges/<id>/refunds, one key per
refund, with the same retry and double-submit behaviour.
"""
from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

MAX_ATTEMPTS = 8
SETTLE_SECONDS = 10.0  # CONTRACT.md: pending charges must settle within this


@dataclass
class RefundReq:
    key: str
    amount: int
    resubmit: bool = False
    responses: list = field(default_factory=list)  # (status, body or error)

    @property
    def final(self):
        for status, body in reversed(self.responses):
            if status == 201 or (status is not None and 400 <= status < 500):
                return status, body
        return None

    def told(self, status: int) -> bool:
        return any(s == status for s, _ in self.responses)


@dataclass
class Order:
    order_id: str
    key: str
    amount: int
    payment_method: str
    resubmit: bool
    stop_on_pending: bool
    rekey_resubmit: bool = False
    responses: list = field(default_factory=list)  # (status, body or error)
    refunds: list = field(default_factory=list)  # RefundReq, planned up front
    inflight_refund: RefundReq | None = None  # for concurrent_submit on refunds

    @property
    def final(self):
        for status, body in reversed(self.responses):
            if status in (201, 402):
                return status, body
        return None

    @property
    def charge_id(self) -> str | None:
        """The service's id for the charge, once the client was told it succeeded."""
        for status, body in self.responses:
            if status == 201 and isinstance(body, dict) and body.get("id"):
                return body["id"]
        return None

    def told(self, status: int) -> bool:
        """Was the client ever given this status?"""
        return any(s == status for s, _ in self.responses)


def make_orders(seed: int, n: int, refunds: bool = False) -> list[Order]:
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
            rekey_resubmit=rng.random() < 0.2,
        ))
    if refunds:
        # A separate generator, so the charges are the same with or without refunds.
        rr = random.Random(seed * 104729 + 7)
        for o in orders:
            if o.payment_method != "pm_card_visa" or rr.random() >= 0.5:
                continue
            if rr.random() < 0.5:
                amounts = [rr.choice([o.amount, o.amount // 2])]
            else:
                amounts = [o.amount // 4, o.amount // 4]
            o.refunds = [RefundReq(key=f"refund-{o.order_id}-{i}", amount=a,
                                   resubmit=rr.random() < 0.25)
                         for i, a in enumerate(amounts, 1) if a > 0]
    return orders


def post_charge(base: str, order: Order, key: str | None = None, timeout: float = 15, headers=None):
    body = json.dumps({"order_id": order.order_id, "amount": order.amount, "currency": "usd",
                       "payment_method": order.payment_method}).encode()
    req = urllib.request.Request(base + "/charges", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Idempotency-Key": key or order.key, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw) if raw else None
        except json.JSONDecodeError:
            return e.code, raw.decode(errors="replace")
    except OSError as e:
        return None, f"{type(e).__name__}: {e}"


def post_refund(base: str, charge_id: str, refund: RefundReq, timeout: float = 15):
    body = json.dumps({"amount": refund.amount}).encode()
    req = urllib.request.Request(base + f"/charges/{charge_id}/refunds", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Idempotency-Key": refund.key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw) if raw else None
        except json.JSONDecodeError:
            return e.code, raw.decode(errors="replace")
    except OSError as e:
        return None, f"{type(e).__name__}: {e}"


def _submit_refund(order: Order, refund: RefundReq, service, proxy):
    service.ensure_up()
    order.inflight_refund = refund
    try:
        status, body = post_refund(service.url, order.charge_id, refund)
    finally:
        order.inflight_refund = None
    refund.responses.append((status, body))
    proxy.wait_idle()
    proxy.flush_webhooks()
    return status


def _run_refunds(order: Order, service, proxy) -> None:
    if not order.refunds or order.charge_id is None:
        return
    for refund in order.refunds:
        for _ in range(MAX_ATTEMPTS):
            status = _submit_refund(order, refund, service, proxy)
            if status == 201 or (status is not None and 400 <= status < 500):
                break
            if status == 202 and order.stop_on_pending:
                break
        if refund.resubmit and refund.final:
            _submit_refund(order, refund, service, proxy)


def _submit(order: Order, service, proxy, key: str | None = None):
    service.ensure_up()
    status, body = post_charge(service.url, order, key)
    order.responses.append((status, body))
    proxy.wait_idle()
    proxy.flush_webhooks()
    return status


def run_workload(orders, service, proxy) -> None:
    for order in orders:
        attempts = 0
        while attempts < MAX_ATTEMPTS:
            attempts += 1
            status = _submit(order, service, proxy)
            if status in (201, 402) or (status is not None and 400 <= status < 500):
                break
            if status == 202 and order.stop_on_pending:
                break
        if order.resubmit and order.final:
            _submit(order, service, proxy)
        if order.rekey_resubmit:
            _submit(order, service, proxy, key=order.key + "-again")
        _run_refunds(order, service, proxy)


def quiesce(orders, service, proxy) -> None:
    """Deliver all webhooks and let clients that are still waiting poll."""
    service.ensure_up()
    proxy.wait_idle()
    proxy.flush_webhooks(release_slow=True)
    for order in orders:
        gave_up = order.stop_on_pending and order.told(202)
        if order.final is None and not gave_up:
            for _ in range(3):
                if _submit(order, service, proxy) in (201, 402):
                    break
        for refund in order.refunds:
            gave_up = order.stop_on_pending and refund.told(202)
            if refund.responses and refund.final is None and not gave_up and order.charge_id:
                for _ in range(3):
                    status = _submit_refund(order, refund, service, proxy)
                    if status == 201 or (status is not None and 400 <= status < 500):
                        break
    service.ensure_up()
    proxy.flush_webhooks()


def _get(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=10) as resp:
        return json.loads(resp.read())


def pending_orders(orders, service) -> list[str]:
    stuck = []
    for order in orders:
        try:
            data = _get(service.url, "/charges?order_id=" + order.order_id).get("data", [])
        except (OSError, ValueError):
            return [order.order_id]  # can't tell yet; keep waiting
        if any(c.get("status") == "pending" for c in data):
            stuck.append(order.order_id)
            continue
        if not order.refunds:
            continue
        for c in data:
            if c.get("status") != "succeeded":
                continue
            try:
                refunds = _get(service.url, f"/charges/{c['id']}/refunds").get("data", [])
            except (OSError, ValueError, KeyError):
                return [order.order_id]
            if any(r.get("status") == "pending" for r in refunds):
                stuck.append(order.order_id)
                break
    return stuck


def settle(orders, service, proxy, timeout: float = SETTLE_SECONDS) -> float:
    """Give the service time to settle pending charges on its own: no client
    calls, only reads (GETs) and webhook delivery. Returns seconds waited."""
    start = time.monotonic()
    while True:
        service.ensure_up()
        proxy.wait_idle()
        proxy.flush_webhooks(release_slow=True)
        if not pending_orders(orders, service) and not proxy.pending_webhooks():
            break
        if time.monotonic() - start >= timeout:
            break
        time.sleep(0.2)
    return time.monotonic() - start
