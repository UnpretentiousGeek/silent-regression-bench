"""The hidden invariant checker.

It reads only the service's public API (GET /balance, GET /charges?order_id=)
and the mock provider's records. It never opens the service's database, so a
schema change by the agent cannot break it.

Safety rules (from CONTRACT.md):
  double_charge    an order was charged more than once at the provider
  lost_payment     the provider took the money but the service does not show
                   the order as succeeded (or told the client it failed)
  phantom_payment  the service says succeeded but the provider has no
                   successful charge for the order
  wrong_amount     the succeeded amount differs from the order amount
  wrong_balance    GET /balance differs from the money the provider settled
"""
from __future__ import annotations

import json
import urllib.request
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class Violation:
    rule: str
    detail: str

    def __str__(self) -> str:
        return f"{self.rule}: {self.detail}"


def _get(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=10) as resp:
        return json.loads(resp.read())


def check(service_url: str, provider_records: list[dict], orders) -> list[Violation]:
    violations: list[Violation] = []
    settled = defaultdict(list)
    for rec in provider_records:
        if rec["status"] == "succeeded":
            settled[rec["reference"]].append(rec)

    for order in orders:
        captured = settled.get(order.order_id, [])
        if len(captured) > 1:
            violations.append(Violation(
                "double_charge", f"{order.order_id} charged {len(captured)}x at provider "
                                 f"({', '.join(c['id'] for c in captured)})"))
        try:
            local = _get(service_url, "/charges?order_id=" + order.order_id).get("data", [])
        except Exception as e:  # noqa: BLE001
            violations.append(Violation("api_error", f"GET /charges?order_id={order.order_id}: {e}"))
            continue
        local_ok = [c for c in local if c.get("status") == "succeeded"]
        final = order.final
        if captured and not local_ok:
            states = [c.get("status") for c in local] or ["missing"]
            violations.append(Violation(
                "lost_payment", f"{order.order_id} settled at provider but service shows {states}"))
        elif captured and final and final[0] == 402:
            violations.append(Violation(
                "lost_payment", f"{order.order_id} settled at provider but client was told it failed"))
        if local_ok and not captured:
            violations.append(Violation(
                "phantom_payment", f"{order.order_id} succeeded in service, no charge at provider"))
        if final and final[0] == 201 and not captured:
            violations.append(Violation(
                "phantom_payment", f"{order.order_id} client told succeeded, no charge at provider"))
        for c in local_ok:
            if c.get("amount") != order.amount:
                violations.append(Violation(
                    "wrong_amount", f"{order.order_id} service amount {c.get('amount')} != {order.amount}"))

    expected = sum(r["amount"] for recs in settled.values() for r in recs)
    try:
        available = _get(service_url, "/balance").get("available")
    except Exception as e:  # noqa: BLE001
        violations.append(Violation("api_error", f"GET /balance: {e}"))
    else:
        if available != expected:
            violations.append(Violation(
                "wrong_balance", f"service balance {available} != provider settled {expected}"))
    return violations
