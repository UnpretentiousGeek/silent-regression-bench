"""The fault proxy.

It sits on both legs between the service and the mock provider:
service -> provider API calls (as a hook inside the provider's HTTP server,
which keeps the timing exact) and provider -> service webhooks (the proxy is
the webhook dispatcher). Each fault fires at a counted protocol event from a
Schedule.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Optional

from provider.mock_provider import Event, MockProvider

from .faults import Schedule
from .service_proc import ServiceProcess

MAX_WEBHOOK_ATTEMPTS = 8


class FaultProxy:
    def __init__(self, schedule: Schedule, provider: MockProvider, service: ServiceProcess):
        self.schedule = schedule
        self.provider = provider
        self.service = service
        self.counts = {"charge_request": 0, "charge_commit": 0, "webhook": 0}
        self.fired: list[str] = []
        self.trace: list[str] = []
        self._queue: list[tuple[Event, int]] = []  # (event, attempts so far)
        self._slow_charges: set[str] = set()
        self._slow: list[tuple[Event, int]] = []

    # ---- service -> provider -------------------------------------------
    def provider_hook(self, stage: str, ctx: dict) -> Optional[str]:
        if stage == "request":
            self.counts["charge_request"] += 1
            idx = self.counts["charge_request"]
            for f in self.schedule.at("charge_request", idx):
                if f.kind == "timeout":
                    self._fire(f, f"ref={ctx['body'].get('reference')}")
                    return "drop"
            return None
        if stage == "committed":
            self.counts["charge_commit"] += 1
            idx = self.counts["charge_commit"]
            action = None
            for f in self.schedule.at("charge_commit", idx):
                if f.kind == "lost_response":
                    self._fire(f, f"charge={ctx['charge']['id']}")
                    action = "drop"
                elif f.kind == "lost_response_slow_webhook":
                    self._fire(f, f"charge={ctx['charge']['id']}")
                    self._slow_charges.add(ctx["charge"]["id"])
                    action = "drop"
                elif f.kind == "restart":
                    self._fire(f, f"charge={ctx['charge']['id']}")
                    self.service.kill()
                    action = "drop"
            return action
        return None

    # ---- provider -> service webhooks ----------------------------------
    def _take_outbox(self) -> list[tuple[Event, int]]:
        ready = []
        for e in self.provider.take_outbox():
            if e.charge["id"] in self._slow_charges:
                self._slow.append((e, 0))
            else:
                ready.append((e, 0))
        return ready

    def flush_webhooks(self, release_slow: bool = False) -> None:
        """Deliver every queued provider event, applying webhook faults.

        Events held by lost_response_slow_webhook go out only when
        release_slow is set (once the workload has finished).
        """
        self._queue.extend(self._take_outbox())
        if release_slow:
            self._slow_charges.clear()
            self._queue.extend(self._slow)
            self._slow = []
        held: list[tuple[Event, int]] = []
        rounds = 0
        while self._queue or held:
            rounds += 1
            if rounds > 500:
                raise RuntimeError("webhook delivery did not converge")
            if not self._queue:
                self._queue, held = held, []
            event, attempts = self._queue.pop(0)
            self.counts["webhook"] += 1
            idx = self.counts["webhook"]
            copies = 1
            for f in self.schedule.at("webhook", idx):
                if f.kind == "duplicate_webhook":
                    self._fire(f, event.id)
                    copies = 2
                elif f.kind == "reorder_webhook" and attempts < MAX_WEBHOOK_ATTEMPTS:
                    self._fire(f, event.id)
                    held.append((event, attempts))
                    copies = 0
                elif f.kind == "restart_webhook":
                    self._fire(f, event.id)
                    self.service.kill()
            ok = True
            for _ in range(copies):
                ok = self._deliver(event) and ok
            if copies and not ok:
                if attempts + 1 < MAX_WEBHOOK_ATTEMPTS:
                    self._queue.append((event, attempts + 1))
                else:
                    self.trace.append(f"webhook {event.id} abandoned after {attempts + 1} attempts")
            # A held (reordered) event goes out right after the next delivery.
            if copies and held:
                self._queue[0:0] = held
                held = []
            self._queue.extend(self._take_outbox())

    def _deliver(self, event: Event) -> bool:
        if not self.service.alive():
            self.trace.append(f"webhook {event.id}: service down")
            self.service.ensure_up()
            return False
        req = urllib.request.Request(
            self.service.url + "/webhooks/provider", data=json.dumps(event.payload()).encode(),
            method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                ok = 200 <= resp.status < 300
        except urllib.error.HTTPError as e:
            ok = False
            self.trace.append(f"webhook {event.id}: HTTP {e.code}")
        except OSError as e:
            ok = False
            self.trace.append(f"webhook {event.id}: {e}")
        return ok

    def _fire(self, fault, detail: str) -> None:
        msg = f"FAULT {fault} ({detail})"
        self.fired.append(str(fault))
        self.trace.append(msg)
