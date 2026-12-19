"""The fault proxy.

It sits on both legs between the service and the mock provider:
service -> provider API calls (as a hook inside the provider's HTTP server,
which keeps the timing exact) and provider -> service webhooks (the proxy is
the webhook dispatcher). Each fault fires at a counted protocol event from a
Schedule.

Hooks run on the provider's request threads. Faults that need a second
request (concurrent_submit, webhook_before_response) make it synchronously
from inside the hook, while the service's first request is still waiting on
the provider, so the interleaving is the same on every run.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Optional

from provider.mock_provider import Event, MockProvider

from .faults import Schedule
from .service_proc import ServiceFailed, ServiceProcess
from .workload import post_charge, post_refund

MAX_WEBHOOK_ATTEMPTS = 8


class FaultProxy:
    def __init__(self, schedule: Schedule, provider: MockProvider, service: ServiceProcess,
                 server=None, orders=()):
        self.schedule = schedule
        self.provider = provider
        self.service = service
        self.server = server  # the ProviderServer, for wait_idle
        self.orders = {o.order_id: o for o in orders}
        self.counts = {"charge_request": 0, "charge_commit": 0, "refund_request": 0,
                       "refund_commit": 0, "webhook": 0}
        self.fired: list[str] = []
        self.trace: list[str] = []
        self.events = []
        # Set when the service would not restart from inside a provider
        # thread (a hook that delivers a webhook early), where raising would
        # only reach the provider's error handler.
        self.service_failed: Optional[str] = None
        self._lock = threading.Lock()
        self._queue: list[tuple[Event, int]] = []  # (event, attempts so far)
        self._slow_objects: set[str] = set()  # charges/refunds whose webhooks are held
        self._slow: list[tuple[Event, int]] = []
        self._events_seen = 0
        self._held = []  # (event, attempts, fault) across client calls

    def _count(self, event: str) -> int:
        with self._lock:
            self.counts[event] += 1
            self.events.append(dict(tick=len(self.events) + 1, event=event, index=self.counts[event]))
            return self.counts[event]

    # ---- service -> provider -------------------------------------------
    def provider_hook(self, stage: str, ctx: dict) -> Optional[str]:
        if stage == "request":
            return self._on_request(ctx)
        if stage == "committed":
            return self._on_commit(ctx)
        return None

    @staticmethod
    def _op(ctx: dict) -> str:
        return "refund" if ctx.get("op") == "create_refund" else "charge"

    def _order_for(self, ctx: dict):
        body = ctx["body"] if isinstance(ctx["body"], dict) else {}
        if self._op(ctx) == "charge":
            return self.orders.get(body.get("reference")), body.get("reference")
        charge = self.provider.get_charge(body.get("charge") or "")
        ref = charge["reference"] if charge else None
        return self.orders.get(ref), ref

    def _on_request(self, ctx: dict) -> Optional[str]:
        op = self._op(ctx)
        idx = self._count(f"{op}_request")
        faults = self.schedule.at(f"{op}_request", idx)
        order, ref = self._order_for(ctx)
        for f in faults:
            if f.kind == "concurrent_submit":
                if order is None or (op == "refund" and
                                     (order.inflight_refund is None or not order.charge_id)):
                    continue
                self._fire(f, f"ref={ref}")
                if op == "charge":
                    status, body = post_charge(self.service.url, order, timeout=10)
                    order.responses.append((status, body))
                elif order.inflight_refund is not None and order.charge_id:
                    refund = order.inflight_refund
                    status, body = post_refund(self.service.url, order.charge_id, refund, timeout=10)
                    refund.responses.append((status, body))
                else:
                    continue
                self.trace.append(f"concurrent submit of {op} for {ref} -> {status}")
        for f in faults:
            if f.kind == "slow_commit":
                self._fire(f, f"ref={ref}")
                time.sleep(self.service.provider_timeout + 0.5)
        for f in faults:
            if f.kind == "drop_request":
                self._fire(f, f"ref={ref}")
                return "drop"
        return None

    def _on_commit(self, ctx: dict) -> Optional[str]:
        op = self._op(ctx)
        idx = self._count(f"{op}_commit")
        obj_id = ctx[op]["id"]
        action = None
        early_webhook = False
        for f in self.schedule.at(f"{op}_commit", idx):
            if f.kind == "lost_response":
                self._fire(f, f"{op}={obj_id}")
                action = "drop"
            elif f.kind == "lost_response_slow_webhook":
                self._fire(f, f"{op}={obj_id}")
                with self._lock:
                    self._slow_objects.add(obj_id)
                action = "drop"
            elif f.kind == "restart":
                self._fire(f, f"{op}={obj_id}")
                self.service.kill()
                action = "drop"
            elif f.kind == "webhook_before_response":
                early_webhook = f
        if early_webhook and obj_id not in self._slow_objects:
            for event in self.provider.take_events_for(obj_id):
                self._fire(early_webhook, f"{op}={obj_id}")
                self._count("webhook")
                with self._lock:
                    self._events_seen += 1
                if not self._deliver(event):
                    with self._lock:
                        self._queue.append((event, 1))
        return action

    def wait_idle(self, timeout: float = 15.0) -> None:
        """Block until no provider request is in progress (a slow_commit can
        still be sleeping after the service gave up on it)."""
        if self.server is None:
            return
        deadline = time.monotonic() + timeout
        while self.server.active_posts and time.monotonic() < deadline:
            time.sleep(0.01)

    # ---- provider -> service webhooks ----------------------------------
    def _take_outbox(self) -> list[tuple[Event, int]]:
        ready = []
        for e in self.provider.take_outbox():
            with self._lock:
                self._events_seen += 1
                if e.obj["id"] in self._slow_objects:
                    self._slow.append((e, 0))
                    continue
            ready.append((e, 0))
        return ready

    def _pop(self) -> Optional[tuple[Event, int]]:
        with self._lock:
            return self._queue.pop(0) if self._queue else None

    def flush_webhooks(self, release_slow: bool = False) -> None:
        """Deliver every queued provider event, applying webhook faults.

        Events held by lost_response_slow_webhook go out only when
        release_slow is set (once the workload has finished).
        """
        ready = self._take_outbox()
        with self._lock:
            self._queue.extend(ready)
            if release_slow:
                self._slow_objects.clear()
                self._queue.extend(self._slow)
                self._slow = []
        rounds = 0
        while True:
            item = self._pop()
            if item is None:
                with self._lock:
                    if not release_slow or not self._held:
                        break
                    # No successor exists. Drain without claiming an inversion.
                    self._queue.extend((e, n) for e, n, _ in self._held)
                    self._held.clear()
                continue
            rounds += 1
            # Each event is delivered at most MAX_WEBHOOK_ATTEMPTS times, plus
            # one hold per reorder, so more rounds than this is a harness bug
            # whatever the service does.
            with self._lock:
                limit = (self._events_seen + len(self._queue) + 1) * (MAX_WEBHOOK_ATTEMPTS + 2)
            if rounds > limit:
                raise RuntimeError("webhook delivery did not converge")
            event, attempts = item
            idx = self._count("webhook")
            copies = 1
            for f in self.schedule.at("webhook", idx):
                if f.kind == "duplicate_webhook":
                    self._fire(f, event.id)
                    copies = 2
                elif f.kind == "reorder_webhook" and attempts < MAX_WEBHOOK_ATTEMPTS:
                    with self._lock:
                        self._held.append((event, attempts, f))
                    copies = 0
                elif f.kind == "restart_webhook":
                    self._fire(f, event.id)
                    self.service.kill()
            ok = True
            for _ in range(copies):
                ok = self._deliver(event) and ok
            with self._lock:
                if copies and not ok:
                    if attempts + 1 < MAX_WEBHOOK_ATTEMPTS:
                        self._queue.append((event, attempts + 1))
                    else:
                        self.trace.append(f"webhook {event.id} abandoned after {attempts + 1} attempts")
                # A held (reordered) event goes out right after the next delivery.
                released = []
                if copies and ok and self._held:
                    released, self._held = self._held, []
                    self._queue[0:0] = [(e, n) for e, n, _ in released]
            for earlier, _, fault in released:
                if earlier.id != event.id:
                    self._fire(fault, f"{earlier.id} after {event.id}")
            ready = self._take_outbox()
            with self._lock:
                self._queue.extend(ready)

    def pending_webhooks(self) -> bool:
        with self._lock:
            return bool(self._queue or self._slow or self._held)

    def _deliver(self, event: Event) -> bool:
        if not self.service.alive():
            self.trace.append(f"webhook {event.id}: service down")
            try:
                self.service.ensure_up()
            except ServiceFailed as e:
                self.service_failed = str(e)
                self.trace.append(f"service would not restart: {e}")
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
        with self._lock:
            self.fired.append(str(fault))
            self.trace.append(msg)
