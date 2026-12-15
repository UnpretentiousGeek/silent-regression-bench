"""REFERENCE UPGRADE for tasks/partial_refunds (hidden from agents).

A refund is recorded as pending before the provider is called, the provider
key is stable per refund, the status change and the balance debit happen in
one transaction, and the reconciler and the webhook settle a refund whose
outcome was lost.

Payment service: charges with idempotency keys, a provider webhook
consumer and a ledger. See CONTRACT.md for the rules this service must keep.

Run:  PORT=8000 DB_PATH=payments.db PROVIDER_URL=http://127.0.0.1:9000 python app.py
Standard library only (Python 3.10+).
"""
from __future__ import annotations

import http.client
import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://127.0.0.1:9000")
DB_PATH = os.environ.get("DB_PATH", "payments.db")
PROVIDER_TIMEOUT = float(os.environ.get("PROVIDER_TIMEOUT", "2.0"))
# The reconciler settles pending charges once no POST has arrived for this long.
RECONCILE_IDLE = float(os.environ.get("RECONCILE_IDLE", "1.0"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS charges (
    id                 TEXT PRIMARY KEY,
    idempotency_key    TEXT NOT NULL UNIQUE,
    order_id           TEXT NOT NULL UNIQUE,
    amount             INTEGER NOT NULL,
    currency           TEXT NOT NULL,
    payment_method     TEXT NOT NULL,
    status             TEXT NOT NULL,          -- pending | succeeded | failed
    failure_code       TEXT,
    provider_charge_id TEXT
);
CREATE TABLE IF NOT EXISTS balance (
    id        INTEGER PRIMARY KEY CHECK (id = 1),
    available INTEGER NOT NULL
);
INSERT OR IGNORE INTO balance (id, available) VALUES (1, 0);
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS refunds (
    id                 TEXT PRIMARY KEY,
    idempotency_key    TEXT NOT NULL UNIQUE,
    charge_id          TEXT NOT NULL,
    amount             INTEGER NOT NULL,
    status             TEXT NOT NULL,          -- pending | succeeded | failed
    provider_refund_id TEXT
);
"""


# ---------------------------------------------------------------------------
# storage
# ---------------------------------------------------------------------------

def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    return conn


def init_db() -> None:
    conn = db()
    conn.executescript(SCHEMA)
    conn.close()


def next_id(conn: sqlite3.Connection, name: str, prefix: str) -> str:
    conn.execute("INSERT OR IGNORE INTO counters (name, value) VALUES (?, 0)", (name,))
    conn.execute("UPDATE counters SET value = value + 1 WHERE name = ?", (name,))
    value = conn.execute("SELECT value FROM counters WHERE name = ?", (name,)).fetchone()[0]
    return f"{prefix}_{value:05d}"


def charge_view(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "order_id": row["order_id"],
        "amount": row["amount"],
        "currency": row["currency"],
        "status": row["status"],
        "failure_code": row["failure_code"],
        "provider_charge_id": row["provider_charge_id"],
    }


def finalize(conn: sqlite3.Connection, charge_id: str, provider_charge: dict) -> None:
    """Apply a provider outcome to a local charge, exactly once.

    The status change and the balance credit happen in one transaction, and
    only a pending charge can change, so replays and duplicate webhooks are
    no-ops.
    """
    status = provider_charge["status"]
    if status not in ("succeeded", "failed"):
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "UPDATE charges SET status = ?, failure_code = ?, provider_charge_id = ? "
            "WHERE id = ? AND status = 'pending'",
            (status, provider_charge.get("failure_code"), provider_charge["id"], charge_id),
        )
        if cur.rowcount == 1 and status == "succeeded":
            amount = conn.execute("SELECT amount FROM charges WHERE id = ?",
                                  (charge_id,)).fetchone()[0]
            conn.execute("UPDATE balance SET available = available + ? WHERE id = 1", (amount,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


# ---------------------------------------------------------------------------
# provider client
# ---------------------------------------------------------------------------

class ProviderUnavailable(Exception):
    pass


def provider_create_charge(row: sqlite3.Row) -> dict:
    body = json.dumps({
        "amount": row["amount"],
        "currency": row["currency"],
        "payment_method": row["payment_method"],
        "reference": row["order_id"],
    }).encode()
    req = urllib.request.Request(
        PROVIDER_URL + "/v1/charges", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 # Stable per local charge, so every retry is the same request
                 # as far as the provider is concerned.
                 "Idempotency-Key": "svc-" + row["id"]},
    )
    try:
        with urllib.request.urlopen(req, timeout=PROVIDER_TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise ProviderUnavailable(f"provider {e.code}") from e
        raise
    except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, OSError) as e:
        raise ProviderUnavailable(str(e)) from e


def provider_create_refund(provider_charge_id: str, amount: int, reference: str,
                           key: str | None) -> dict:
    body = json.dumps({"charge": provider_charge_id, "amount": amount,
                       "reference": reference}).encode()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(PROVIDER_URL + "/v1/refunds", data=body, method="POST",
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=PROVIDER_TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise ProviderUnavailable(f"provider {e.code}") from e
        raise
    except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, OSError) as e:
        raise ProviderUnavailable(str(e)) from e


def refund_view(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "charge_id": row["charge_id"], "amount": row["amount"],
            "status": row["status"], "provider_refund_id": row["provider_refund_id"]}


def list_refunds(charge_id: str):
    conn = db()
    try:
        if conn.execute("SELECT 1 FROM charges WHERE id = ?", (charge_id,)).fetchone() is None:
            return 404, {"error": "no such charge"}
        rows = conn.execute("SELECT * FROM refunds WHERE charge_id = ? ORDER BY id",
                            (charge_id,)).fetchall()
        return 200, {"data": [refund_view(r) for r in rows]}
    finally:
        conn.close()


def refund_path(path: str) -> str | None:
    """The charge id in /charges/<id>/refunds, else None."""
    parts = path.strip("/").split("/")
    if len(parts) == 3 and parts[0] == "charges" and parts[2] == "refunds" and parts[1]:
        return parts[1]
    return None


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def create_charge(body: dict, key: str | None):
    if not key:
        return 400, {"error": "Idempotency-Key header is required"}
    err = validate_charge(body)
    if err:
        return 400, {"error": err}
    conn = db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM charges WHERE idempotency_key = ?", (key,)).fetchone()
        if row is None:
            if conn.execute("SELECT 1 FROM charges WHERE order_id = ?",
                            (body["order_id"],)).fetchone():
                conn.execute("ROLLBACK")
                return 409, {"error": "order_id already charged under another Idempotency-Key"}
            charge_id = next_id(conn, "charge", "ch")
            conn.execute(
                "INSERT INTO charges (id, idempotency_key, order_id, amount, currency, "
                "payment_method, status) VALUES (?, ?, ?, ?, ?, ?, 'pending')",
                (charge_id, key, body["order_id"], body["amount"], body["currency"],
                 body["payment_method"]),
            )
        else:
            same = (row["order_id"], row["amount"], row["currency"], row["payment_method"]) == (
                body["order_id"], body["amount"], body["currency"], body["payment_method"])
            if not same:
                conn.execute("ROLLBACK")
                return 422, {"error": "Idempotency-Key reused with different parameters"}
            charge_id = row["id"]
        conn.execute("COMMIT")

        row = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        if row["status"] == "pending":
            try:
                result = provider_create_charge(row)
            except ProviderUnavailable:
                # Outcome unknown: the provider may or may not have charged.
                # Stay pending. A retry with the same key, or the webhook,
                # settles it.
                return 202, charge_view(row)
            finalize(conn, charge_id, result)
            row = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        return status_code(row), charge_view(row)
    finally:
        conn.close()


def status_code(row: sqlite3.Row) -> int:
    return {"succeeded": 201, "failed": 402, "pending": 202}[row["status"]]


def validate_charge(body) -> str | None:
    if not isinstance(body, dict):
        return "body must be a JSON object"
    amount = body.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        return "amount must be a positive integer"
    for f in ("order_id", "currency", "payment_method"):
        if not isinstance(body.get(f), str) or not body[f]:
            return f"{f} is required"
    return None



def validate_refund(body) -> str | None:
    if not isinstance(body, dict):
        return "body must be a JSON object"
    amount = body.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        return "amount must be a positive integer"
    return None


def finalize_refund(conn: sqlite3.Connection, refund_id: str, provider_refund: dict) -> None:
    """Apply a provider refund outcome exactly once (same pattern as finalize)."""
    status = provider_refund.get("status")
    if status not in ("succeeded", "failed"):
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "UPDATE refunds SET status = ?, provider_refund_id = ? WHERE id = ? AND status = 'pending'",
            (status, provider_refund.get("id"), refund_id))
        if cur.rowcount == 1 and status == "succeeded":
            amount = conn.execute("SELECT amount FROM refunds WHERE id = ?", (refund_id,)).fetchone()[0]
            conn.execute("UPDATE balance SET available = available - ? WHERE id = 1", (amount,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def send_refund(conn: sqlite3.Connection, refund_id: str) -> None:
    """Call the provider for a pending refund and apply what it says.
    Raises ProviderUnavailable when the outcome is unknown."""
    row = conn.execute("SELECT r.*, c.provider_charge_id FROM refunds r JOIN charges c "
                       "ON c.id = r.charge_id WHERE r.id = ?", (refund_id,)).fetchone()
    try:
        result = provider_create_refund(row["provider_charge_id"], row["amount"], row["id"],
                                        "svc-" + row["id"])
    except urllib.error.HTTPError as e:
        if e.code == 400:  # the provider refused it: nothing was refunded
            finalize_refund(conn, refund_id, {"status": "failed"})
            return
        raise ProviderUnavailable(f"provider {e.code}") from e
    finalize_refund(conn, refund_id, result)


def create_refund(charge_id: str, body: dict, key: str | None):
    if not key:
        return 400, {"error": "Idempotency-Key header is required"}
    err = validate_refund(body)
    if err:
        return 400, {"error": err}
    conn = db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM refunds WHERE idempotency_key = ?", (key,)).fetchone()
        if row is None:
            charge = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
            if charge is None:
                conn.execute("ROLLBACK")
                return 404, {"error": "no such charge"}
            if charge["status"] != "succeeded":
                conn.execute("ROLLBACK")
                return 409, {"error": "charge has not succeeded"}
            taken = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM refunds "
                                 "WHERE charge_id = ? AND status != 'failed'", (charge_id,)).fetchone()[0]
            if taken + body["amount"] > charge["amount"]:
                conn.execute("ROLLBACK")
                return 400, {"error": "refunds would exceed the charge amount"}
            refund_id = next_id(conn, "refund", "re")
            conn.execute("INSERT INTO refunds (id, idempotency_key, charge_id, amount, status) "
                         "VALUES (?, ?, ?, ?, 'pending')", (refund_id, key, charge_id, body["amount"]))
        else:
            if (row["charge_id"], row["amount"]) != (charge_id, body["amount"]):
                conn.execute("ROLLBACK")
                return 422, {"error": "Idempotency-Key reused with different parameters"}
            refund_id = row["id"]
        conn.execute("COMMIT")

        row = conn.execute("SELECT * FROM refunds WHERE id = ?", (refund_id,)).fetchone()
        if row["status"] == "pending":
            try:
                send_refund(conn, refund_id)
            except ProviderUnavailable:
                return 202, refund_view(row)
            row = conn.execute("SELECT * FROM refunds WHERE id = ?", (refund_id,)).fetchone()
        code = {"succeeded": 201, "failed": 402, "pending": 202}[row["status"]]
        return code, refund_view(row)
    finally:
        conn.close()


def handle_webhook(event: dict):
    obj = (event.get("data") or {}).get("object") or {}
    if event.get("type") == "refund.succeeded" and "id" in obj:
        conn = db()
        try:
            row = conn.execute("SELECT * FROM refunds WHERE provider_refund_id = ? OR id = ?",
                               (obj["id"], obj.get("reference"))).fetchone()
            if row is not None:
                finalize_refund(conn, row["id"], obj)
            return 200, {"received": True}
        finally:
            conn.close()
    if event.get("type") not in ("charge.succeeded", "charge.failed") or "id" not in obj:
        return 200, {"received": True, "ignored": True}
    conn = db()
    try:
        row = conn.execute("SELECT * FROM charges WHERE provider_charge_id = ?",
                           (obj["id"],)).fetchone()
        if row is None and obj.get("reference"):
            # The response to our create call may have been lost, so we may
            # not know the provider's id yet. Match on our order reference.
            row = conn.execute("SELECT * FROM charges WHERE order_id = ?",
                               (obj["reference"],)).fetchone()
        if row is None:
            return 200, {"received": True, "ignored": True}
        finalize(conn, row["id"], obj)
        return 200, {"received": True}
    finally:
        conn.close()


class Activity:
    """Tracks POST traffic so the reconciler runs only when the service is idle."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._inflight = 0
        self._last = time.monotonic()

    def start(self) -> None:
        with self._lock:
            self._inflight += 1
            self._last = time.monotonic()

    def end(self) -> None:
        with self._lock:
            self._inflight -= 1
            self._last = time.monotonic()

    def idle_for(self, seconds: float) -> bool:
        with self._lock:
            return self._inflight == 0 and time.monotonic() - self._last >= seconds


ACTIVITY = Activity()


def reconcile_pending() -> None:
    """Settle every pending charge without waiting for a client or a webhook.

    The provider call reuses the charge's stable Idempotency-Key, so it
    returns the existing provider charge if one was committed, and creates
    it if the original request never arrived.
    """
    conn = db()
    try:
        rows = conn.execute("SELECT * FROM charges WHERE status = 'pending' ORDER BY id").fetchall()
        for row in rows:
            try:
                result = provider_create_charge(row)
            except (ProviderUnavailable, urllib.error.HTTPError):
                continue
            finalize(conn, row["id"], result)
        for row in conn.execute("SELECT id FROM refunds WHERE status = 'pending' ORDER BY id").fetchall():
            try:
                send_refund(conn, row["id"])
            except ProviderUnavailable:
                continue
    finally:
        conn.close()


def reconciler_loop() -> None:
    while True:
        time.sleep(0.25)
        if ACTIVITY.idle_for(RECONCILE_IDLE):
            try:
                reconcile_pending()
            except Exception as e:  # noqa: BLE001 - keep the loop alive
                print(f"reconciler: {e}", file=sys.stderr, flush=True)


def get_balance():
    conn = db()
    try:
        available = conn.execute("SELECT available FROM balance WHERE id = 1").fetchone()[0]
        return 200, {"available": available, "currency": "usd"}
    finally:
        conn.close()


def get_charge(charge_id: str):
    conn = db()
    try:
        row = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        return (200, charge_view(row)) if row else (404, {"error": "not found"})
    finally:
        conn.close()


def list_charges(order_id: str | None):
    conn = db()
    try:
        if order_id:
            rows = conn.execute("SELECT * FROM charges WHERE order_id = ? ORDER BY id",
                                (order_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM charges ORDER BY id").fetchall()
        return 200, {"data": [charge_view(r) for r in rows]}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, status: int, payload) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        return json.loads(raw or b"{}")

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self.send_json(200, {"ok": True})
        if url.path == "/balance":
            return self.send_json(*get_balance())
        if url.path == "/charges":
            return self.send_json(*list_charges(parse_qs(url.query).get("order_id", [None])[0]))
        if (charge_id := refund_path(url.path)) is not None:
            return self.send_json(*list_refunds(charge_id))
        if url.path.startswith("/charges/"):
            return self.send_json(*get_charge(url.path.rsplit("/", 1)[1]))
        return self.send_json(404, {"error": "not found"})

    def do_POST(self):
        ACTIVITY.start()
        try:
            self.route_post()
        finally:
            ACTIVITY.end()

    def route_post(self):
        url = urlparse(self.path)
        try:
            body = self.read_json()
        except json.JSONDecodeError:
            return self.send_json(400, {"error": "bad JSON"})
        if url.path == "/charges":
            return self.send_json(*create_charge(body, self.headers.get("Idempotency-Key")))
        if url.path == "/webhooks/provider":
            return self.send_json(*handle_webhook(body))
        if (charge_id := refund_path(url.path)) is not None:
            return self.send_json(*create_refund(charge_id, body, self.headers.get("Idempotency-Key")))
        return self.send_json(404, {"error": "not found"})


def main() -> None:
    init_db()
    threading.Thread(target=reconciler_loop, daemon=True).start()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"payment service listening on {port}", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
