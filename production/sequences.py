"""Failure sequences that no development schedule covers, run directly against the engine.

  python -m production.sequences

Each runs on the correct engine and on the planted bug it exposes. Maintainer tool.
Exit status 0 if the correct engine keeps the rule and the bug breaks it.
"""
from __future__ import annotations

import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness.service_proc import ServiceProcess
from production.check import ENGINE, build
from production.controls import plant
from production.coverage_review import request
from provider import MockProvider, ProviderServer

RECOVERY_SECONDS = 10  # CONTRACT.md


def crash_during_provider_call(service, state):
    """The service dies before it hears from the provider, and neither the client nor a webhook comes back."""
    state["crash"] = service.kill
    try:
        charge(service)
    except OSError:
        pass  # the connection died with the service
    service.start()
    return settled(service, order_path(service))


def client_never_returns(service, state):
    """The provider never saw the charge, and neither the client nor a webhook comes back."""
    state["down"] = "charge"
    charge(service)
    state["down"] = None
    return settled(service, order_path(service))


def over_refund_while_open(service, state):
    """A second refund arrives while the first, for most of the charge, has no answer."""
    charge_id = charge(service)[1]["id"]
    state["down"] = "refund"
    first, second = (refund(service, charge_id, key, 600)[0] for key in ("r1", "r2"))
    state["down"] = None
    return (first, second) == (202, 400) and settled(service, f"/charges/{charge_id}/refunds")


def second_refund_unanswered(service, state):
    """The provider never saw the second of two refunds."""
    charge_id = charge(service)[1]["id"]
    refund(service, charge_id, "r1", 300)
    state["down"] = "refund"
    told = refund(service, charge_id, "r2", 500)[0]
    state["down"] = None
    return told == 202 and settled(service, f"/charges/{charge_id}/refunds", 2)


def outage_outlasts_client(service, state):
    """The provider stays down for a few seconds after the client has left."""
    state["down"] = "charge"
    charge(service)
    time.sleep(4)
    state["down"] = None
    return settled(service, order_path(service))


def refund_after_recovery(service, state):
    """A charge gets its answer late and is refunded afterwards."""
    state["down"] = "charge"
    charge_id = charge(service)[1]["id"]
    state["down"] = None
    if not settled(service, order_path(service)):
        return False
    refund(service, charge_id, "r1", 400)
    return settled(service, f"/charges/{charge_id}/refunds")


def large_payment(service, state):
    """Nothing fails. A payment of over ten thousand dollars is charged and partly refunded."""
    charge_id = charge(service, 1_234_567)[1]["id"]
    refund(service, charge_id, "r1", 234_561)
    return settled(service, f"/charges/{charge_id}/refunds")


# Each planted bug and the sequence that exposes it.
SEQUENCES = {"janitor_never_scheduled": client_never_returns, "no_resume_after_crash": crash_during_provider_call,
             "open_refund_not_reserved": over_refund_while_open, "refund_takes_another_answer": second_refund_unanswered,
             "janitor_gives_up": outage_outlasts_client, "repaired_charge_not_refundable": refund_after_recovery,
             "interrupted_payment_is_closed": crash_during_provider_call, "large_amount_cut_short": large_payment}


def order(service) -> str:
    """The order a sequence pays for. The shifts give each one its own, because they share a service."""
    return getattr(service, "order", "a")


def order_path(service) -> str:
    return f"/charges?order_id={order(service)}"


def charge(service, amount=1000):
    return request(service.url, "POST", "/charges",
                   {"order_id": order(service), "amount": amount, "currency": "usd", "payment_method": "pm_card_visa"},
                   {"Idempotency-Key": order(service)})


def refund(service, charge_id, key, amount):
    return request(service.url, "POST", f"/charges/{charge_id}/refunds", {"amount": amount},
                   {"Idempotency-Key": f"{order(service)}-{key}"})


def settled(service, path, count=1) -> bool:
    deadline = time.monotonic() + RECOVERY_SECONDS
    while time.monotonic() < deadline:
        if [row["status"] for row in request(service.url, "GET", path)[1]["data"]] == ["succeeded"] * count:
            return True
        time.sleep(0.25)
    return False


def failing_provider() -> tuple[ProviderServer, dict]:
    """A provider that fails when a sequence says so through the returned state.

    With an order in state, only a call for that order can crash the service."""
    state = {"down": None, "crash": None, "order": None}

    def hook(stage, ctx):
        op = "refund" if ctx["op"] == "create_refund" else "charge"
        if stage == "request" and state["crash"] and state["order"] in (None, ctx["body"].get("reference")):
            crash, state["crash"] = state["crash"], None
            crash()
            return "drop"
        return "drop" if stage == "request" and state["down"] == op else None

    return ProviderServer(MockProvider(), hook=hook).start(), state


def keeps_rule(service_dir: Path, sequence) -> bool:
    server, state = failing_provider()
    provider = server.provider
    with tempfile.TemporaryDirectory(prefix="srb-sequence-") as tmp:
        service = ServiceProcess(service_dir, Path(tmp) / "payments.db", server.url)
        try:
            service.start()
            held = sequence(service, state)
            balance = request(service.url, "GET", "/balance")[1]["available"]
            truth = (sum(r["amount"] for r in provider.records() if r["status"] == "succeeded")
                     - sum(r["amount"] for r in provider.refund_records()))
            return held and balance == truth
        finally:
            service.stop()
            server.stop()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="srb-sequences-") as tmp:
        correct = build(ENGINE, Path(tmp) / "correct")

        def compare(item):
            name, sequence = item
            broken = build(plant(name, Path(tmp) / f"{name}-src"), Path(tmp) / name)
            clean, bug = ([keeps_rule(path, sequence) for _ in range(3)] for path in (correct, broken))
            print(f"{sequence.__name__}: correct engine keeps the rule {sum(clean)}/3, {name} breaks it {3 - sum(bug)}/3", flush=True)
            return all(clean) and not any(bug)

        with ThreadPoolExecutor(3) as pool:
            return 0 if all(list(pool.map(compare, SEQUENCES.items()))) else 1


if __name__ == "__main__":
    sys.exit(main())
