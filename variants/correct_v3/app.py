"""CORRECT VARIANT (correct_v3): a third, independently structured correct
payment service, built around a job queue (async settlement).

Differences from service/app.py and correct_v2:
  * POST /charges records the intent and hands it to a single worker thread;
    the request waits briefly for the worker and answers 202 if it is slow
  * only the worker calls the provider, with a key derived from the order
  * the balance is computed on read (SUM of succeeded charges), with no
    stored counter and no ledger table
  * when the queue is empty and the service is quiet, the worker re-queues
    every pending charge, so nothing stays pending after a lost request
"""
from __future__ import annotations

import json
import os
import queue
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
REQUEST_WAIT = PROVIDER_TIMEOUT + 0.5  # how long a request waits for the worker
QUIET = 1.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS intents (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,
    req_key      TEXT NOT NULL UNIQUE,
    order_id     TEXT NOT NULL UNIQUE,
    amount       INTEGER NOT NULL,
    currency     TEXT NOT NULL,
    method       TEXT NOT NULL,
    outcome      TEXT NOT NULL DEFAULT 'pending',
    failure_code TEXT,
    psp_id       TEXT
);
"""

JOBS: "queue.Queue[int]" = queue.Queue()
DONE: dict[int, threading.Event] = {}
DONE_LOCK = threading.Lock()
LAST_POST = [time.monotonic()]


def open_db() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def done_event(seq: int) -> threading.Event:
    with DONE_LOCK:
        return DONE.setdefault(seq, threading.Event())


def record_outcome(c: sqlite3.Connection, seq: int, psp: dict) -> None:
    """Move an intent out of pending once. Later results are ignored."""
    if psp.get("status") in ("succeeded", "failed"):
        c.execute("UPDATE intents SET outcome = ?, failure_code = ?, psp_id = ? "
                  "WHERE seq = ? AND outcome = 'pending'",
                  (psp["status"], psp.get("failure_code"), psp["id"], seq))


def call_provider(row: sqlite3.Row) -> dict | None:
    """Create (or replay) the provider charge for an intent. None if unknown."""
    req = urllib.request.Request(
        PROVIDER_URL + "/v1/charges", method="POST",
        data=json.dumps({"amount": row["amount"], "currency": row["currency"],
                         "payment_method": row["method"], "reference": row["order_id"]}).encode(),
        headers={"Content-Type": "application/json", "Idempotency-Key": "v3:" + row["order_id"]})
    try:
        with urllib.request.urlopen(req, timeout=PROVIDER_TIMEOUT) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001 - outcome unknown; stay pending
        return None


def worker() -> None:
    while True:
        try:
            seq = JOBS.get(timeout=0.3)
        except queue.Empty:
            if time.monotonic() - LAST_POST[0] >= QUIET:
                requeue_pending()
            continue
        c = open_db()
        try:
            row = c.execute("SELECT * FROM intents WHERE seq = ?", (seq,)).fetchone()
            if row is not None and row["outcome"] == "pending":
                psp = call_provider(row)
                if psp is not None:
                    record_outcome(c, seq, psp)
        except Exception as e:  # noqa: BLE001
            print(f"worker: {e}", file=sys.stderr, flush=True)
        finally:
            c.close()
            done_event(seq).set()


def requeue_pending() -> None:
    c = open_db()
    try:
        for row in c.execute("SELECT seq FROM intents WHERE outcome = 'pending'").fetchall():
            done_event(row["seq"]).clear()
            JOBS.put(row["seq"])
    finally:
        c.close()


def as_json(row: sqlite3.Row) -> dict:
    return {"id": f"int_{row['seq']}", "order_id": row["order_id"], "amount": row["amount"],
            "currency": row["currency"], "status": row["outcome"],
            "failure_code": row["failure_code"], "provider_charge_id": row["psp_id"]}


def bad_request(body) -> str | None:
    if not isinstance(body, dict):
        return "body must be an object"
    a = body.get("amount")
    if not isinstance(a, int) or isinstance(a, bool) or a <= 0:
        return "amount must be a positive integer"
    for f in ("order_id", "currency", "payment_method"):
        if not isinstance(body.get(f), str) or not body[f]:
            return f"{f} is required"
    return None


def create(body, key):
    if not key:
        return 400, {"error": "Idempotency-Key header is required"}
    if (err := bad_request(body)) is not None:
        return 400, {"error": err}
    c = open_db()
    try:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM intents WHERE req_key = ?", (key,)).fetchone()
        if row is None:
            if c.execute("SELECT 1 FROM intents WHERE order_id = ?", (body["order_id"],)).fetchone():
                c.execute("ROLLBACK")
                return 409, {"error": "order already submitted with another key"}
            seq = c.execute("INSERT INTO intents (req_key, order_id, amount, currency, method) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (key, body["order_id"], body["amount"], body["currency"],
                             body["payment_method"])).lastrowid
        else:
            if (row["order_id"], row["amount"], row["currency"], row["method"]) != (
                    body["order_id"], body["amount"], body["currency"], body["payment_method"]):
                c.execute("ROLLBACK")
                return 422, {"error": "Idempotency-Key reused with different parameters"}
            seq = row["seq"]
        c.execute("COMMIT")
        row = c.execute("SELECT * FROM intents WHERE seq = ?", (seq,)).fetchone()
        if row["outcome"] == "pending":
            ev = done_event(seq)
            ev.clear()
            JOBS.put(seq)
            ev.wait(REQUEST_WAIT)
            row = c.execute("SELECT * FROM intents WHERE seq = ?", (seq,)).fetchone()
        return {"succeeded": 201, "failed": 402, "pending": 202}[row["outcome"]], as_json(row)
    finally:
        c.close()


def webhook(event):
    obj = ((event or {}).get("data") or {}).get("object") or {}
    if event.get("type") not in ("charge.succeeded", "charge.failed"):
        return 200, {"ignored": True}
    c = open_db()
    try:
        row = c.execute("SELECT seq FROM intents WHERE psp_id = ? OR order_id = ?",
                        (obj.get("id"), obj.get("reference"))).fetchone()
        if row is not None:
            record_outcome(c, row["seq"], obj)
        return 200, {"received": True}
    finally:
        c.close()


def read(path: str, query: dict):
    c = open_db()
    try:
        if path == "/health":
            return 200, {"ok": True}
        if path == "/balance":
            total = c.execute("SELECT COALESCE(SUM(amount), 0) FROM intents "
                              "WHERE outcome = 'succeeded'").fetchone()[0]
            return 200, {"available": total, "currency": "usd"}
        if path == "/charges":
            if "order_id" in query:
                rows = c.execute("SELECT * FROM intents WHERE order_id = ?", (query["order_id"][0],))
            else:
                rows = c.execute("SELECT * FROM intents ORDER BY seq")
            return 200, {"data": [as_json(r) for r in rows]}
        if path.startswith("/charges/int_"):
            tail = path.rsplit("_", 1)[1]
            row = c.execute("SELECT * FROM intents WHERE seq = ?", (int(tail),)).fetchone() \
                if tail.isdigit() else None
            return (200, as_json(row)) if row else (404, {"error": "not found"})
        return 404, {"error": "not found"}
    finally:
        c.close()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def out(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        self.out(*read(u.path, parse_qs(u.query)))

    def do_POST(self):
        LAST_POST[0] = time.monotonic()
        try:
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self.out(400, {"error": "bad JSON"})
            path = urlparse(self.path).path
            if path == "/charges":
                return self.out(*create(body, self.headers.get("Idempotency-Key")))
            if path == "/webhooks/provider":
                return self.out(*webhook(body))
            self.out(404, {"error": "not found"})
        finally:
            LAST_POST[0] = time.monotonic()


if __name__ == "__main__":
    c = open_db()
    c.executescript(SCHEMA)
    c.close()
    threading.Thread(target=worker, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8000"))), Handler)
    srv.daemon_threads = True
    print("correct_v3 listening", file=sys.stderr, flush=True)
    srv.serve_forever()
