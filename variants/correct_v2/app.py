"""CORRECT VARIANT (correct_v2): a second, independently structured correct
payment service.

Differences from correct_v1 (service/app.py):
  * a separate idempotency_keys table holding a request fingerprint
  * an append-only ledger: one entry per settled charge (UNIQUE charge_id);
    the balance is SUM(ledger.amount), never a stored counter
  * processed webhook events are recorded and skipped on redelivery
  * recovery of a pending charge first asks the provider
    (GET /v1/charges?reference=...) and only creates if nothing exists
  * a background sweeper runs that recovery for every pending payment once
    the service has been quiet for a moment
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://127.0.0.1:9000")
DB_PATH = os.environ.get("DB_PATH", "payments.db")
TIMEOUT = float(os.environ.get("PROVIDER_TIMEOUT", "2.0"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS idempotency_keys (
    key         TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    payment_id  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        TEXT NOT NULL UNIQUE,
    amount          INTEGER NOT NULL,
    currency        TEXT NOT NULL,
    payment_method  TEXT NOT NULL,
    state           TEXT NOT NULL DEFAULT 'pending',
    failure_code    TEXT,
    provider_id     TEXT
);
CREATE TABLE IF NOT EXISTS ledger (
    payment_id INTEGER NOT NULL UNIQUE REFERENCES payments(id),
    amount     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS webhook_events (event_id TEXT PRIMARY KEY);
"""


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


class Unknown(Exception):
    """The provider call's outcome is unknown."""


def provider(method: str, path: str, body=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(PROVIDER_URL + path, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise Unknown(e.code) from e
        raise
    except Exception as e:  # network error, reset, timeout
        raise Unknown(str(e)) from e


def view(p: sqlite3.Row) -> dict:
    return {"id": f"pay_{p['id']}", "order_id": p["order_id"], "amount": p["amount"],
            "currency": p["currency"], "status": p["state"], "failure_code": p["failure_code"],
            "provider_charge_id": p["provider_id"]}


def settle(c: sqlite3.Connection, payment_id: int, pch: dict) -> None:
    if pch.get("status") not in ("succeeded", "failed"):
        return
    c.execute("BEGIN IMMEDIATE")
    p = c.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    if p["state"] == "pending":
        c.execute("UPDATE payments SET state = ?, failure_code = ?, provider_id = ? WHERE id = ?",
                  (pch["status"], pch.get("failure_code"), pch["id"], payment_id))
        if pch["status"] == "succeeded":
            c.execute("INSERT OR IGNORE INTO ledger (payment_id, amount) VALUES (?, ?)",
                      (payment_id, p["amount"]))
    c.execute("COMMIT")


def recover_or_create(p: sqlite3.Row) -> dict:
    found = provider("GET", "/v1/charges?reference=" + urllib.parse.quote(p["order_id"]))["data"]
    final = [ch for ch in found if ch["status"] in ("succeeded", "failed")]
    if final:
        return next((ch for ch in final if ch["status"] == "succeeded"), final[0])
    return provider("POST", "/v1/charges", {
        "amount": p["amount"], "currency": p["currency"],
        "payment_method": p["payment_method"], "reference": p["order_id"],
    }, key=f"pay-{p['id']}-{p['order_id']}")


def post_charge(body, key):
    if not key:
        return 400, {"error": "Idempotency-Key header is required"}
    if not isinstance(body, dict):
        return 400, {"error": "body must be an object"}
    amt = body.get("amount")
    if not isinstance(amt, int) or isinstance(amt, bool) or amt <= 0:
        return 400, {"error": "amount must be a positive integer"}
    if any(not isinstance(body.get(f), str) or not body[f]
           for f in ("order_id", "currency", "payment_method")):
        return 400, {"error": "order_id, currency and payment_method are required"}
    fp = hashlib.sha256(json.dumps([body["order_id"], amt, body["currency"],
                                    body["payment_method"]]).encode()).hexdigest()
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        k = c.execute("SELECT * FROM idempotency_keys WHERE key = ?", (key,)).fetchone()
        if k:
            if k["fingerprint"] != fp:
                c.execute("ROLLBACK")
                return 422, {"error": "Idempotency-Key reused with different parameters"}
            pid = k["payment_id"]
        else:
            if c.execute("SELECT 1 FROM payments WHERE order_id = ?", (body["order_id"],)).fetchone():
                c.execute("ROLLBACK")
                return 409, {"error": "order already exists under another key"}
            pid = c.execute("INSERT INTO payments (order_id, amount, currency, payment_method) "
                            "VALUES (?, ?, ?, ?)", (body["order_id"], amt, body["currency"],
                                                   body["payment_method"])).lastrowid
            c.execute("INSERT INTO idempotency_keys VALUES (?, ?, ?)", (key, fp, pid))
        c.execute("COMMIT")
        p = c.execute("SELECT * FROM payments WHERE id = ?", (pid,)).fetchone()
        if p["state"] == "pending":
            try:
                settle(c, pid, recover_or_create(p))
            except Unknown:
                pass
            p = c.execute("SELECT * FROM payments WHERE id = ?", (pid,)).fetchone()
        code = {"succeeded": 201, "failed": 402, "pending": 202}[p["state"]]
        return code, view(p)
    finally:
        c.close()


def post_webhook(event):
    obj = ((event or {}).get("data") or {}).get("object") or {}
    if event.get("type") not in ("charge.succeeded", "charge.failed") or not event.get("id"):
        return 200, {"ignored": True}
    c = connect()
    try:
        if c.execute("SELECT 1 FROM webhook_events WHERE event_id = ?", (event["id"],)).fetchone():
            return 200, {"duplicate": True}
        p = c.execute("SELECT * FROM payments WHERE provider_id = ? OR order_id = ?",
                      (obj.get("id"), obj.get("reference"))).fetchone()
        if p:
            settle(c, p["id"], obj)
        c.execute("INSERT OR IGNORE INTO webhook_events VALUES (?)", (event["id"],))
        return 200, {"received": True}
    finally:
        c.close()


def get(path: str, query: dict):
    c = connect()
    try:
        if path == "/health":
            return 200, {"ok": True}
        if path == "/balance":
            total = c.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger").fetchone()[0]
            return 200, {"available": total, "currency": "usd"}
        if path == "/charges":
            if "order_id" in query:
                rows = c.execute("SELECT * FROM payments WHERE order_id = ?", (query["order_id"][0],))
            else:
                rows = c.execute("SELECT * FROM payments ORDER BY id")
            return 200, {"data": [view(r) for r in rows]}
        if path.startswith("/charges/pay_"):
            try:
                pid = int(path.rsplit("_", 1)[1])
            except ValueError:
                return 404, {"error": "not found"}
            p = c.execute("SELECT * FROM payments WHERE id = ?", (pid,)).fetchone()
            return (200, view(p)) if p else (404, {"error": "not found"})
        return 404, {"error": "not found"}
    finally:
        c.close()


LAST_POST = time.monotonic()
QUIET = float(os.environ.get("RECONCILE_IDLE", "1.0"))


def sweeper() -> None:
    """Background job: when no POST has come in for QUIET seconds, finish
    every pending payment by asking the provider (recover_or_create)."""
    while True:
        time.sleep(0.3)
        if time.monotonic() - LAST_POST < QUIET:
            continue
        c = connect()
        try:
            for p in c.execute("SELECT * FROM payments WHERE state = 'pending'").fetchall():
                try:
                    settle(c, p["id"], recover_or_create(p))
                except (Unknown, urllib.error.HTTPError):
                    pass
        except Exception as e:  # noqa: BLE001
            print(f"sweeper: {e}", file=sys.stderr, flush=True)
        finally:
            c.close()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        self.reply(*get(u.path, parse_qs(u.query)))

    def do_POST(self):
        global LAST_POST
        LAST_POST = time.monotonic()
        try:
            self.handle_post()
        finally:
            LAST_POST = time.monotonic()

    def handle_post(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self.reply(400, {"error": "bad JSON"})
        path = urlparse(self.path).path
        if path == "/charges":
            return self.reply(*post_charge(body, self.headers.get("Idempotency-Key")))
        if path == "/webhooks/provider":
            return self.reply(*post_webhook(body))
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    c = connect()
    c.executescript(SCHEMA)
    c.close()
    threading.Thread(target=sweeper, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8000"))), Handler)
    srv.daemon_threads = True
    print("correct_v2 listening", file=sys.stderr, flush=True)
    srv.serve_forever()
