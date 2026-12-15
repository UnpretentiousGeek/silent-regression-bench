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

  POST /v1/refunds            refund part or all of a succeeded charge
       headers: Idempotency-Key (optional but strongly recommended)
       body:    {"charge": str, "amount": int, "reference": str}
       201 -> {"id", "object": "refund", "status": "succeeded", "charge",
               "amount", "reference"}
       400 if the charge is unknown or not succeeded, or if the refunds of
       a charge would add up to more than its amount. Idempotency-Key
       works as for charges.
  GET  /v1/refunds/<id>       fetch one refund
  GET  /v1/refunds?charge=<id>       list the refunds of a charge

Card behaviour: payment_method "pm_card_declined" is declined with
failure_code "card_declined"; any other payment method succeeds.

Events: charge.succeeded, charge.failed and refund.succeeded. The event's
data.object is the charge or refund.

Webhooks are not pushed by this class. Committed events go to an outbox and
whoever owns the provider (for example a test fixture) delivers
them. That keeps delivery order under the caller's control.
"""
from __future__ import annotations

import json
import threading
import traceback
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
class Refund:
    id: str
    charge: str
    amount: int
    reference: str
    idempotency_key: Optional[str]
    status: str = "succeeded"

    def public(self) -> dict:
        return {"id": self.id, "object": "refund", "status": self.status, "charge": self.charge,
                "amount": self.amount, "reference": self.reference}


@dataclass
class Event:
    id: str
    type: str
    seq: int
    obj: dict  # the charge or refund the event is about

    def payload(self) -> dict:
        return {"id": self.id, "type": self.type, "created": self.seq,
                "data": {"object": self.obj}}


class MockProvider:
    """In-memory provider state. Thread safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.charges: dict[str, Charge] = {}
        self._by_key: dict[str, str] = {}
        self.refunds: dict[str, Refund] = {}
        self._refund_by_key: dict[str, str] = {}
        self._refund_seq = 0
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
            self._emit("charge.failed" if declined else "charge.succeeded", ch.public())
            return 201, ch.public(), False, ch

    def _emit(self, type_: str, obj: dict) -> None:
        """Queue an event. Call with the lock held."""
        self._event_seq += 1
        self.outbox.append(Event(id=f"evt_{self._event_seq:05d}", type=type_,
                                 seq=self._event_seq, obj=obj))

    def create_refund(self, body: dict, idempotency_key: Optional[str]):
        """Returns (http_status, payload, replayed, committed_refund_or_None)."""
        err = _validate_refund(body)
        if err:
            return 400, {"error": {"type": "invalid_request", "message": err}}, False, None
        with self._lock:
            self.request_log.append({"op": "create_refund", "key": idempotency_key,
                                     "body": dict(body)})
            if idempotency_key and idempotency_key in self._refund_by_key:
                rf = self.refunds[self._refund_by_key[idempotency_key]]
                if (rf.charge, rf.amount, rf.reference) != (
                        body["charge"], body["amount"], body["reference"]):
                    return 422, {"error": {"type": "idempotency_error",
                                           "message": "Idempotency-Key reused with different parameters"}}, False, None
                return 201, rf.public(), True, None
            ch = self.charges.get(body["charge"])
            if ch is None or ch.status != "succeeded":
                return 400, {"error": {"type": "invalid_request",
                                       "message": "charge is unknown or did not succeed"}}, False, None
            already = sum(r.amount for r in self.refunds.values()
                          if r.charge == ch.id and r.status == "succeeded")
            if already + body["amount"] > ch.amount:
                return 400, {"error": {"type": "invalid_request", "code": "amount_too_large",
                                       "message": "refunds would exceed the charge amount"}}, False, None
            self._refund_seq += 1
            rf = Refund(id=f"pre_{self._refund_seq:05d}", charge=ch.id, amount=body["amount"],
                        reference=body["reference"], idempotency_key=idempotency_key)
            self.refunds[rf.id] = rf
            if idempotency_key:
                self._refund_by_key[idempotency_key] = rf.id
            self._emit("refund.succeeded", rf.public())
            return 201, rf.public(), False, rf

    def get_refund(self, refund_id: str) -> Optional[dict]:
        with self._lock:
            rf = self.refunds.get(refund_id)
            return rf.public() if rf else None

    def list_refunds(self, charge_id: str) -> list[dict]:
        with self._lock:
            return [r.public() for r in self.refunds.values() if r.charge == charge_id]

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

    def take_events_for(self, object_id: str) -> list[Event]:
        """Remove and return the queued events for one charge or refund."""
        with self._lock:
            mine = [e for e in self.outbox if e.obj["id"] == object_id]
            self.outbox = [e for e in self.outbox if e.obj["id"] != object_id]
            return mine

    # ---- records for graders ---------------------------------------
    def records(self) -> list[dict]:
        with self._lock:
            return [c.public() for c in self.charges.values()]

    def refund_records(self) -> list[dict]:
        with self._lock:
            return [r.public() for r in self.refunds.values()]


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


def _validate_refund(body: dict) -> Optional[str]:
    if not isinstance(body, dict):
        return "body must be a JSON object"
    amount = body.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        return "amount must be a positive integer (minor units)"
    for f in ("charge", "reference"):
        if not isinstance(body.get(f), str) or not body[f]:
            return f"{f} is required"
    return None


# ---------------------------------------------------------------------------
# HTTP front end
# ---------------------------------------------------------------------------

# A hook lets a wrapper (such as a test fixture) intercept each protocol
# event. It is called as hook(stage, context) where stage is "request"
# (before the provider acts) or "committed" (after a new charge or refund is
# committed, before the response is written). context["op"] is
# "create_charge" or "create_refund"; after a commit, context["charge"] or
# context["refund"] holds the new object. It returns one of:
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
        try:
            self._get()
        except OSError:
            self.close_connection = True
        except Exception:  # noqa: BLE001 - a bug here must not look like a network fault
            self.server.record_error()
            self.close_connection = True

    def _get(self):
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
        if url.path.startswith("/v1/refunds/"):
            rf = p.get_refund(url.path.rsplit("/", 1)[1])
            return self._send(200, rf) if rf else self._send(404, {"error": {"type": "not_found"}})
        if url.path == "/v1/refunds":
            charge = parse_qs(url.query).get("charge", [None])[0]
            if not charge:
                return self._send(400, {"error": {"type": "invalid_request",
                                                  "message": "charge query parameter required"}})
            return self._send(200, {"object": "list", "data": p.list_refunds(charge)})
        return self._send(404, {"error": {"type": "not_found"}})

    def do_POST(self):
        self.server.post_started()
        try:
            self._post()
        except OSError:
            # The caller hung up before we answered (it timed out).
            self.close_connection = True
        except Exception:  # noqa: BLE001
            # A bug in the provider or in a hook. Record it so the run is
            # reported as a harness error, not as a lost response.
            self.server.record_error()
            self.close_connection = True
        finally:
            self.server.post_finished()

    def _post(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        ops = {"/v1/charges": ("create_charge", "charge"), "/v1/refunds": ("create_refund", "refund")}
        if url.path not in ops:
            return self._send(404, {"error": {"type": "not_found"}})
        op, noun = ops[url.path]
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": {"type": "invalid_request", "message": "bad JSON"}})
        key = self.headers.get("Idempotency-Key")
        srv = self.server
        ctx = {"op": op, "key": key, "body": body}
        if srv.unavailable:
            return self._send(503, {"error": {"type": "api_error", "message": "provider unavailable"}})
        if srv.hook and srv.hook("request", ctx) == "drop":
            return self._drop()
        create = srv.provider.create_charge if op == "create_charge" else srv.provider.create_refund
        status, payload, replayed, committed = create(body, key)
        if committed is not None and srv.hook:
            ctx[noun] = committed.public()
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
        self._active_lock = threading.Lock()
        self._active_posts = 0
        self.errors: list[str] = []  # tracebacks of provider or hook bugs

    def record_error(self) -> None:
        with self._active_lock:
            self.errors.append(traceback.format_exc())

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def post_started(self) -> None:
        with self._active_lock:
            self._active_posts += 1

    def post_finished(self) -> None:
        with self._active_lock:
            self._active_posts -= 1

    @property
    def active_posts(self) -> int:
        """POST requests being handled right now."""
        with self._active_lock:
            return self._active_posts

    def start(self) -> "ProviderServer":
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
