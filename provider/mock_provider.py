"""A small mock payment provider, loosely modelled on Stripe.

The provider is the source of truth for money that moved. It keeps every
charge it ever committed, deduplicates on the Idempotency-Key header, and
emits a webhook event for every committed charge.

HTTP API (what the service talks to):

  POST /v1/charges            create a charge
       headers: Idempotency-Key (optional but strongly recommended)
       body:    {"amount": int, "currency": str, "payment_method": str,
                 "reference": str}
       201 -> {"id", "status": "succeeded"|"failed", "amount", "currency",
               "reference", "failure_code"}
       A repeat of the same Idempotency-Key returns the original charge with
       header Idempotent-Replayed: true. A repeat with different parameters
       returns 422.
  GET  /v1/charges/<id>       fetch one charge
  GET  /v1/charges?reference=<ref>   list charges with that reference

Card behaviour: payment_method "pm_card_declined" is declined with
failure_code "card_declined"; any other payment method succeeds.

Webhooks are not pushed by this class. Committed events go to an outbox and
whoever owns the provider (a test fixture, or the hidden harness) delivers
them. That keeps delivery order under the caller's control.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse


@dataclass
class Charge:
    id: str
    amount: int
    currency: str
    payment_method: str
    reference: str
    status: str
    failure_code: Optional[str]
    idempotency_key: Optional[str]

    def public(self) -> dict:
        return {
            "id": self.id,
            "object": "charge",
            "amount": self.amount,
            "currency": self.currency,
            "payment_method": self.payment_method,
            "reference": self.reference,
            "status": self.status,
            "failure_code": self.failure_code,
        }


@dataclass
class Event:
    id: str
    type: str
    seq: int
    charge: dict

    def payload(self) -> dict:
        return {"id": self.id, "type": self.type, "created": self.seq,
                "data": {"object": self.charge}}


class MockProvider:
    """In-memory provider state. Thread safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.charges: dict[str, Charge] = {}
        self._by_key: dict[str, str] = {}
        self.outbox: list[Event] = []
        self.request_log: list[dict] = []
        self._charge_seq = 0
        self._event_seq = 0

    # ---- operations -------------------------------------------------
    def create_charge(self, body: dict, idempotency_key: Optional[str]):
        """Returns (http_status, payload, replayed, committed_charge_or_None)."""
        err = _validate(body)
        if err:
            return 400, {"error": {"type": "invalid_request", "message": err}}, False, None
        with self._lock:
            self.request_log.append({"op": "create_charge", "key": idempotency_key,
                                     "body": dict(body)})
            if idempotency_key and idempotency_key in self._by_key:
                ch = self.charges[self._by_key[idempotency_key]]
                if (ch.amount, ch.currency, ch.payment_method, ch.reference) != (
                        body["amount"], body["currency"], body["payment_method"],
                        body["reference"]):
                    return 422, {"error": {"type": "idempotency_error",
                                           "message": "Idempotency-Key reused with different parameters"}}, False, None
                return 201, ch.public(), True, None
            self._charge_seq += 1
            declined = body["payment_method"] == "pm_card_declined"
            ch = Charge(
                id=f"pch_{self._charge_seq:05d}",
                amount=body["amount"],
                currency=body["currency"],
                payment_method=body["payment_method"],
                reference=body["reference"],
                status="failed" if declined else "succeeded",
                failure_code="card_declined" if declined else None,
                idempotency_key=idempotency_key,
            )
            self.charges[ch.id] = ch
            if idempotency_key:
                self._by_key[idempotency_key] = ch.id
            self._event_seq += 1
            self.outbox.append(Event(
                id=f"evt_{self._event_seq:05d}",
                type="charge.failed" if declined else "charge.succeeded",
                seq=self._event_seq,
                charge=ch.public(),
            ))
            return 201, ch.public(), False, ch

    def get_charge(self, charge_id: str) -> Optional[dict]:
        with self._lock:
            ch = self.charges.get(charge_id)
            return ch.public() if ch else None

    def list_by_reference(self, reference: str) -> list[dict]:
        with self._lock:
            return [c.public() for c in self.charges.values() if c.reference == reference]

    def take_outbox(self) -> list[Event]:
        with self._lock:
            events, self.outbox = self.outbox, []
            return events

    # ---- records for graders ---------------------------------------
    def records(self) -> list[dict]:
        with self._lock:
            return [c.public() for c in self.charges.values()]


def _validate(body: dict) -> Optional[str]:
    if not isinstance(body, dict):
        return "body must be a JSON object"
    amount = body.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        return "amount must be a positive integer (minor units)"
    if not isinstance(body.get("currency"), str) or not body["currency"]:
        return "currency is required"
    if not isinstance(body.get("payment_method"), str) or not body["payment_method"]:
        return "payment_method is required"
    if not isinstance(body.get("reference"), str) or not body["reference"]:
        return "reference is required"
    return None


# ---------------------------------------------------------------------------
# HTTP front end
# ---------------------------------------------------------------------------

# A hook lets a wrapper (the hidden fault proxy) intercept each protocol
# event. It is called as hook(stage, context) where stage is "request"
# (before the provider acts) or "committed" (after a new charge is committed,
# before the response is written). It returns one of:
#   None            carry on normally
#   "drop"          close the connection without a response
HookFn = Callable[[str, dict], Optional[str]]


class _Handler(BaseHTTPRequestHandler):
    server: "ProviderServer"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep test output quiet
        pass

    def _send(self, status: int, payload, headers: Optional[dict] = None):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _drop(self):
        self.close_connection = True
        try:
            self.connection.shutdown(2)
        except OSError:
            pass

    def do_GET(self):
        url = urlparse(self.path)
        p = self.server.provider
        if url.path.startswith("/v1/charges/"):
            ch = p.get_charge(url.path.rsplit("/", 1)[1])
            return self._send(200, ch) if ch else self._send(404, {"error": {"type": "not_found"}})
        if url.path == "/v1/charges":
            ref = parse_qs(url.query).get("reference", [None])[0]
            if not ref:
                return self._send(400, {"error": {"type": "invalid_request",
                                                  "message": "reference query parameter required"}})
            return self._send(200, {"object": "list", "data": p.list_by_reference(ref)})
        return self._send(404, {"error": {"type": "not_found"}})

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if url.path != "/v1/charges":
            return self._send(404, {"error": {"type": "not_found"}})
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": {"type": "invalid_request", "message": "bad JSON"}})
        key = self.headers.get("Idempotency-Key")
        srv = self.server
        ctx = {"op": "create_charge", "key": key, "body": body}
        if srv.unavailable:
            return self._send(503, {"error": {"type": "api_error", "message": "provider unavailable"}})
        if srv.hook and srv.hook("request", ctx) == "drop":
            return self._drop()
        status, payload, replayed, committed = srv.provider.create_charge(body, key)
        if committed is not None and srv.hook:
            ctx["charge"] = committed.public()
            if srv.hook("committed", ctx) == "drop":
                return self._drop()
        headers = {"Idempotent-Replayed": "true"} if replayed else None
        return self._send(status, payload, headers)


class ProviderServer(ThreadingHTTPServer):
    """Serves a MockProvider on 127.0.0.1:<port> in a background thread."""

    daemon_threads = True

    def __init__(self, provider: Optional[MockProvider] = None, port: int = 0,
                 hook: Optional[HookFn] = None):
        super().__init__(("127.0.0.1", port), _Handler)
        self.provider = provider or MockProvider()
        self.hook = hook
        self.unavailable = False  # visible tests flip this to simulate an outage
        self._thread: Optional[threading.Thread] = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def start(self) -> "ProviderServer":
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
