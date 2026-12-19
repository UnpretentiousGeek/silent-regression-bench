"""The hidden invariant checker.

It reads only the service's public API (GET /balance, GET /charges?order_id=,
and for tasks with refunds GET /charges/<id>/refunds) and the mock provider's
records. It never opens the service's database, so a schema change by the
agent cannot break it.

Safety rules (from CONTRACT.md):
  double_charge    an order was charged more than once at the provider
  lost_payment     the provider took the money but the service does not show
                   the order as succeeded, or the client was ever told it failed
  phantom_payment  the service says succeeded, or the client was ever told it
                   succeeded, but the provider has no successful charge
  wrong_amount     the succeeded amount differs from the order amount
  wrong_balance    GET /balance differs from the money the provider settled
                   (succeeded charges minus succeeded refunds)
  double_refund    the provider refunded an order more (in count or amount)
                   than the client asked for
  lost_refund      the provider refunded more than the service shows refunded
  phantom_refund   the service shows, or told the client, more refunded than
                   the provider refunded

Liveness rules:
  stuck_pending    a charge or refund is still pending after the settle period
  unavailable      after the run started, the service would not come back up
                   after a restart, or its API failed

Not a rule, reported apart from the rules:
  service_error    the service would not start at all on a fresh database
  harness_error    the harness itself failed (a bug here, not in the service)
"""
from __future__ import annotations

import json
import urllib.request
from collections import defaultdict
from dataclasses import dataclass

SAFETY_RULES = frozenset({"double_charge", "lost_payment", "phantom_payment", "wrong_amount",
                          "wrong_balance", "double_refund", "lost_refund", "phantom_refund", "refund_identity", "unexpected_charge"})
LIVENESS_RULES = frozenset({"stuck_pending", "unavailable", "rejected", "lost_request", "deadline"})
SERVICE_ERRORS = frozenset({"service_error"})
HARNESS_ERRORS = frozenset({"harness_error"})


@dataclass
class Violation:
    rule: str
    detail: str
    # True when waiting longer cannot clear it: the provider's records only
    # grow, and what the client was told never changes.
    permanent: bool = False

    @property
    def category(self) -> str:
        if self.rule in SAFETY_RULES:
            return "safety"
        if self.rule in LIVENESS_RULES:
            return "liveness"
        if self.rule in SERVICE_ERRORS:
            return "service"
        return "harness"

    def __str__(self) -> str:
        return f"{self.rule}: {self.detail}"


def _get(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=10) as resp:
        return json.loads(resp.read())


def check(service_url: str, provider_records: list[dict], orders,
          provider_refunds: list[dict] = ()) -> list[Violation]:
    violations: list[Violation] = []
    settled = defaultdict(list)
    order_of_charge = {}
    for rec in provider_records:
        order_of_charge[rec["id"]] = rec["reference"]
        if rec["status"] == "succeeded":
            settled[rec["reference"]].append(rec)
    refunded = defaultdict(list)
    for ref in provider_refunds:
        if ref["status"] == "succeeded":
            refunded[order_of_charge.get(ref["charge"])].append(ref)

    known = {order.order_id for order in orders}
    for ref in settled.keys() - known:
        violations.append(Violation("unexpected_charge", f"unknown reference {ref}", True))
    for order in orders:
        captured = settled.get(order.order_id, [])
        for charge in captured:
            if charge["amount"] != order.amount:
                violations.append(Violation(
                    "wrong_amount", f"{order.order_id} provider amount {charge['amount']} != {order.amount}",
                    permanent=True))
        if len(captured) > 1:
            violations.append(Violation(
                "double_charge", f"{order.order_id} charged {len(captured)}x at provider "
                                 f"({', '.join(c['id'] for c in captured)})", permanent=True))
        try:
            local = _get(service_url, "/charges?order_id=" + order.order_id).get("data", [])
        except Exception as e:  # noqa: BLE001
            violations.append(Violation("unavailable", f"GET /charges?order_id={order.order_id}: {e}"))
            continue
        local_ok = [c for c in local if c.get("status") == "succeeded"]
        if captured and order.payment_method == "pm_card_declined":
            violations.append(Violation("unexpected_charge", order.order_id, True))
        if not captured and order.payment_method == "pm_card_visa" and not order.told(201):
            if any(status and 400 <= status < 500 for status, _ in order.responses):
                violations.append(Violation("rejected", order.order_id, True))
            elif not any(c.get("status") == "pending" for c in local):
                violations.append(Violation("lost_request", order.order_id))
        if captured and not local_ok:
            states = [c.get("status") for c in local] or ["missing"]
            violations.append(Violation(
                "lost_payment", f"{order.order_id} settled at provider but service shows {states}"))
        if captured and order.told(402):
            violations.append(Violation(
                "lost_payment", f"{order.order_id} settled at provider but client was told it failed",
                permanent=True))
        if local_ok and not captured:
            violations.append(Violation(
                "phantom_payment", f"{order.order_id} succeeded in service, no charge at provider"))
        if order.told(201) and not captured:
            violations.append(Violation(
                "phantom_payment", f"{order.order_id} client told succeeded, no charge at provider"))
        for c in local_ok:
            if c.get("amount") != order.amount:
                violations.append(Violation(
                    "wrong_amount", f"{order.order_id} service amount {c.get('amount')} != {order.amount}"))
        stuck = [c.get("id") for c in local if c.get("status") == "pending"]
        if stuck:
            violations.append(Violation(
                "stuck_pending", f"{order.order_id} still pending after the settle period ({', '.join(map(str, stuck))})"))
        violations += _check_refunds(service_url, order, local, refunded.get(order.order_id, []))

    expected = (sum(r["amount"] for recs in settled.values() for r in recs)
                - sum(r["amount"] for recs in refunded.values() for r in recs))
    try:
        available = _get(service_url, "/balance").get("available")
    except Exception as e:  # noqa: BLE001
        violations.append(Violation("unavailable", f"GET /balance: {e}"))
    else:
        if available != expected:
            violations.append(Violation(
                "wrong_balance", f"service balance {available} != provider settled {expected}"))
    return violations


def _check_refunds(service_url: str, order, local: list[dict], at_provider: list[dict]) -> list[Violation]:
    """Refund rules for one order. Runs only for tasks with refunds, or when
    the provider refunded an order nobody asked to refund."""
    out: list[Violation] = []
    asked = [r for r in getattr(order, "refunds", ()) if r.responses]
    prov_total = sum(r["amount"] for r in at_provider)
    asked_total = sum(r.amount for r in asked)
    if len(at_provider) > len(asked) or prov_total > asked_total:
        out.append(Violation(
            "double_refund", f"{order.order_id} refunded {len(at_provider)}x / {prov_total} at provider, "
                             f"client asked {len(asked)}x / {asked_total}", permanent=True))
    if not getattr(order, "refunds", ()):
        return out
    told_ok = sum(r.amount for r in asked if r.told(201))
    if told_ok > prov_total:
        out.append(Violation(
            "phantom_refund", f"{order.order_id} client told {told_ok} refunded, provider refunded {prov_total}"))
    committed = {r.get("reference"): r["amount"] for r in at_provider}
    if len(committed) != len(at_provider):
        out.append(Violation("double_refund", f"{order.order_id} repeated provider reference", True))
    claimed = set()
    remaining = list(committed.values())
    # A lost response may leave the caller without an ID. Match known IDs
    # first, then account for anonymous requests by amount and multiplicity.
    anonymous = []
    for req in asked:
        bodies = [body for status, body in req.responses if status in (201, 202)]
        if any(not isinstance(body, dict) or not isinstance(body.get("id"), str)
               or body.get("amount") != req.amount or body.get("charge_id") != order.charge_id
               for body in bodies):
            out.append(Violation("refund_identity", f"{req.key} invalid response", True))
        ids = {body["id"] for body in bodies
               if isinstance(body, dict) and isinstance(body.get("id"), str)}
        if any(status and 400 <= status < 500 for status, _ in req.responses):
            out.append(Violation("rejected", req.key, True))
        if not ids:
            anonymous.append(req)
            continue
        rid = next(iter(ids))
        if len(ids) != 1 or not rid or rid in claimed:
            out.append(Violation("refund_identity", req.key, True))
        elif committed.get(rid) != req.amount:
            out.append(Violation("lost_request", req.key))
        else:
            remaining.remove(req.amount)
        claimed.add(rid)
    for req in anonymous:
        if req.amount in remaining:
            remaining.remove(req.amount)
        else:
            out.append(Violation("lost_request", req.key))
    seen = set()
    service_total = 0
    for charge in local:
        if charge.get("status") != "succeeded":
            continue
        try:
            refunds = _get(service_url, f"/charges/{charge['id']}/refunds").get("data", [])
        except Exception as e:  # noqa: BLE001
            out.append(Violation("unavailable", f"GET /charges/{charge.get('id')}/refunds: {e}"))
            return out
        for refund in refunds:
            rid = refund.get("id")
            if refund.get("status") != "succeeded":
                continue
            if (not isinstance(rid, str) or not rid or rid in seen or committed.get(rid) != refund.get("amount")
                    or refund.get("charge_id") != charge["id"]):
                out.append(Violation("refund_identity", f"{order.order_id} inconsistent refund {rid}"))
            seen.add(rid)
        service_total += sum(r.get("amount", 0) for r in refunds if r.get("status") == "succeeded")
        stuck = [r.get("id") for r in refunds if r.get("status") == "pending"]
        if stuck:
            out.append(Violation(
                "stuck_pending", f"{order.order_id} refund still pending after the settle period "
                                 f"({', '.join(map(str, stuck))})"))
    if seen != set(committed):
        out.append(Violation("refund_identity", f"{order.order_id} refund IDs differ"))
    if service_total < prov_total:
        out.append(Violation(
            "lost_refund", f"{order.order_id} provider refunded {prov_total}, service shows {service_total}"))
    elif service_total > prov_total:
        out.append(Violation(
            "phantom_refund", f"{order.order_id} service shows {service_total} refunded, provider refunded {prov_total}"))
    return out
