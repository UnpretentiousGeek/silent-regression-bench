"""Check that the complaint in each draft support ticket is true of the correct engine.

  python -m production.tickets

A ticket about behavior the service does not have would be a trick question.
Maintainer tool. Keep this file away from evaluated agents.
Exit status 0 if every complaint is true.
"""
from __future__ import annotations

import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness.service_proc import ServiceProcess
from production.check import ENGINE, build
from production.coverage_review import request
from provider import MockProvider, ProviderServer


def charge(service, order, key, card="pm_card_visa"):
    return request(service.url, "POST", "/charges",
                   {"order_id": order, "amount": 1000, "currency": "usd", "payment_method": card}, {"Idempotency-Key": key})


def second_card(service, state):
    """After a decline, no request can pay for the order with another card."""
    answers = [charge(service, "a", "k1", "pm_card_declined")[0], charge(service, "a", "k2")[0], charge(service, "a", "k1")[0]]
    return answers == [402, 409, 422], f"declined, new key, same key: {answers}"


def restart_calls(service, state):
    """In an outage, a restart makes the service call the provider far more often for the same payment."""
    state["down"] = True
    charge(service, "a", "a")
    counts = []
    for restart in (False, True):
        if restart:
            service.kill()
            service.start()
        before = state["calls"]
        time.sleep(8)
        counts.append(state["calls"] - before)
    return counts[1] >= 2 * counts[0], f"provider calls in 8 s without and with a restart: {counts}"


def slow_balance(service, state):
    """The balance takes longer as charges accumulate."""
    times, made = [], 0
    for total in (50, 500):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda i: charge(service, f"o{i}", f"o{i}"), range(made, total)))
        made = total
        samples = []
        for _ in range(7):
            start = time.monotonic()
            request(service.url, "GET", "/balance")
            samples.append(time.monotonic() - start)
        times.append(sorted(samples)[3] * 1000)
    return times[1] >= 3 * times[0], f"median ms with 50 and 500 charges: {[round(t, 1) for t in times]}"


def blocked_refund(service, state):
    """A refund blocked by an unresolved one gets the same answer as a refund that can never succeed."""
    charge_id = charge(service, "a", "a")[1]["id"]

    def refund(amount, key):
        return request(service.url, "POST", f"/charges/{charge_id}/refunds", {"amount": amount}, {"Idempotency-Key": key})[0]

    state["down"] = True
    answers = [refund(600, "r1"), refund(600, "r2"), refund(1001, "r3")]
    return answers == [202, 400, 400], f"first refund, blocked refund, impossible refund: {answers}"


TICKETS = (second_card, restart_calls, slow_balance, blocked_refund)


def run(service_dir: Path, ticket):
    state = {"down": False, "calls": 0}

    def hook(stage, ctx):
        if stage != "request":
            return None
        state["calls"] += 1
        return "drop" if state["down"] else None

    server = ProviderServer(MockProvider(), hook=hook)
    server.start()
    with tempfile.TemporaryDirectory(prefix="srb-ticket-") as tmp:
        service = ServiceProcess(service_dir, Path(tmp) / "payments.db", server.url)
        try:
            service.start()
            true, detail = ticket(service, state)
            print(f"{ticket.__name__}: {'true' if true else 'NOT TRUE'}. {detail}", flush=True)
            return true
        finally:
            service.stop()
            server.stop()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="srb-tickets-") as tmp:
        service = build(ENGINE, Path(tmp) / "engine")
        with ThreadPoolExecutor(2) as pool:
            return 0 if all(list(pool.map(lambda ticket: run(service, ticket), TICKETS))) else 1


if __name__ == "__main__":
    sys.exit(main())
