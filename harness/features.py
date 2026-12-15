"""Additional cumulative scenarios for the payment upgrades."""
import json
import urllib.request

from .checker import Violation
from .faults import Fault, Schedule
from .workload import post_charge

CHAIN = ("partial_refunds", "async_settlement", "balance_cache", "batch_webhooks", "retry_policy")
PROBES = (
    Schedule("async_restart", ()),
    Schedule("warm_cache_lost_response", (Fault("lost_response", 1),)),
    Schedule("duplicate_batch", (Fault("lost_response", 1), Fault("lost_response", 2))),
    Schedule("retry_after_commit", (Fault("lost_response", 1),)),
)
SCENARIOS = ("refund_lost_response", *(s.name for s in PROBES))


def drive(name, orders, service, proxy, provider):
    """Use dedicated merchants who stop after the first request."""
    headers = {"async_restart": {"Prefer": "respond-async"},
               "retry_after_commit": {"X-Retry-Once": "1"}}.get(name, {})
    failures = []
    for order in orders:
        order.payment_method = "pm_card_visa"
        order.refunds.clear()
        order.responses.append(post_charge(service.url, order, headers=headers))
        proxy.wait_idle()
    try:
        if name == "async_restart":
            if not orders[0].told(202):
                failures.append(Violation("unavailable", "async submission was not accepted"))
            service.kill()
            service.ensure_up()
            proxy.fired.append("restart_after_accept")
        elif name == "warm_cache_lost_response":
            with urllib.request.urlopen(service.url + "/balance", timeout=5) as response:
                response.read()
            proxy.flush_webhooks()
        elif name == "duplicate_batch":
            events = [e.payload() for e in provider.take_outbox()]
            if not events:
                return [Violation("unavailable", "no provider events for batch")]
            batch = [events[-1], *events[::-1]]
            req = urllib.request.Request(service.url + "/webhooks/batch",
                data=json.dumps({"events": batch}).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as response:
                if json.load(response).get("received") != len(batch):
                    failures.append(Violation("unavailable", "batch acknowledgement mismatch"))
            proxy.fired.append("duplicate_batch")
        elif name == "retry_after_commit" and not orders[0].told(201):
            failures.append(Violation("unavailable", "retry did not recover a lost response"))
    except (OSError, ValueError, AttributeError) as exc:
        failures.append(Violation("unavailable", f"{name}: {exc}"))
    proxy.trace.append(f"{name}: {proxy.fired}")
    return failures
