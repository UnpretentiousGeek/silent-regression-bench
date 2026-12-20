"""An append-only charge ledger. An intent without an outcome is retryable."""

import json
import os
import sqlite3
import threading
import time
import uuid
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS intents (
    id TEXT PRIMARY KEY,
    client_key TEXT UNIQUE NOT NULL,
    order_id TEXT UNIQUE NOT NULL,
    amount TEXT NOT NULL,
    currency TEXT NOT NULL,
    payment_method TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outcomes (
    id TEXT PRIMARY KEY REFERENCES intents(id),
    provider_id TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('succeeded', 'failed'))
);
CREATE VIEW IF NOT EXISTS charges AS
    SELECT id, order_id, amount, currency, coalesce(status, 'pending') AS status
    FROM intents LEFT JOIN outcomes USING (id);
"""

PROVIDER = os.environ["PROVIDER_URL"].rstrip("/") + "/v1/charges"
TIMEOUT = float(os.getenv("PROVIDER_TIMEOUT", "2"))
STATUS = {"pending": 202, "failed": 402, "succeeded": 201}
FIELDS = ("order_id", "amount", "currency", "payment_method")


def public(row):
    # Decimal text preserves amounts outside SQLite's signed integer range.
    return {**row, "amount": int(row["amount"])}


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()
        self.active = set()

    def fetch(self, charge_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM charges WHERE id=?", (charge_id,)).fetchone()
            return public(row) if row else None

    def for_order(self, order):
        with self.lock:
            rows = self.db.execute("SELECT * FROM charges WHERE order_id=?", (order,))
            return [public(row) for row in rows]

    def balance(self):
        with self.lock:
            rows = self.db.execute("SELECT amount FROM charges WHERE status='succeeded'")
            return sum(int(row[0]) for row in rows)

    def submit(self, key, body):
        amount = body.get("amount")
        if not key or type(amount) is not int or amount <= 0:
            return 400, {"error": "key and positive integer amount required"}
        for field in ("order_id", "currency", "payment_method"):
            if not isinstance(body.get(field), str) or not body[field]:
                return 400, {"error": field}

        with self.lock:
            existing = self.db.execute(
                "SELECT * FROM intents WHERE client_key=?", (key,)
            ).fetchone()
            if existing:
                params = public(existing)
                if any(body[name] != params[name] for name in FIELDS):
                    return 422, {"error": "key reused with different parameters"}
                charge_id = existing["id"]
            else:
                charge_id = uuid.uuid4().hex
                inserted = self.db.execute(
                    """INSERT INTO intents VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(order_id) DO NOTHING""",
                    (charge_id, key, body["order_id"], str(amount),
                     body["currency"], body["payment_method"]),
                )
                if not inserted.rowcount:
                    return 409, {"error": "order already submitted"}

        self.attempt(charge_id)
        charge = self.fetch(charge_id)
        return STATUS[charge["status"]], charge

    def record(self, obj):
        if obj["status"] not in ("succeeded", "failed"):
            raise ValueError("unknown outcome")
        with self.lock:
            self.db.execute(
                """INSERT INTO outcomes
                   SELECT id, ?, ? FROM intents
                   WHERE order_id=? AND amount=? AND currency=?
                   ON CONFLICT(id) DO NOTHING""",
                (obj["id"], obj["status"], obj["reference"],
                 str(obj["amount"]), obj["currency"]),
            )

    def attempt(self, charge_id):
        # Suppress overlapping sends without blocking webhooks or client polls.
        # After a crash the provider deduplicates retries by the durable ID.
        with self.lock:
            if charge_id in self.active:
                return
            row = self.db.execute(
                """SELECT order_id AS reference, amount, currency, payment_method
                   FROM intents LEFT JOIN outcomes USING (id)
                   WHERE id=? AND status IS NULL""", (charge_id,)
            ).fetchone()
            if not row:
                return
            self.active.add(charge_id)
        try:
            request = Request(PROVIDER, data=json.dumps(public(row)).encode(), headers={
                "Content-Type": "application/json", "Idempotency-Key": charge_id,
            })
            with urlopen(request, timeout=TIMEOUT) as response:
                self.record(json.load(response))
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            # A lost response leaves the intent open, even after a late commit.
            pass
        finally:
            with self.lock:
                self.active.remove(charge_id)

    def recover(self):
        while True:
            time.sleep(0.4)
            with self.lock:
                pending = self.db.execute(
                    "SELECT id FROM charges WHERE status='pending'"
                ).fetchall()
            for row in pending:
                self.attempt(row["id"])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/health":
            return self.reply(200, {"ready": True})
        if url.path == "/balance":
            return self.reply(200, {"available": ledger.balance(), "currency": "usd"})
        if url.path == "/charges":
            order = parse_qs(url.query).get("order_id")
            if not order:
                return self.reply(400, {"error": "order_id required"})
            return self.reply(200, {"data": ledger.for_order(order[0])})
        if url.path.startswith("/charges/"):
            charge = ledger.fetch(url.path.removeprefix("/charges/"))
            if charge:
                return self.reply(200, charge)
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            size = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(size)) if size > 0 else None
            if not isinstance(body, dict):
                raise ValueError
            if path == "/charges":
                return self.reply(*ledger.submit(self.headers.get("Idempotency-Key"), body))
            if path == "/webhooks/provider":
                obj = body["data"]["object"]
                if body["type"] != "charge." + obj["status"]:
                    raise ValueError
                ledger.record(obj)
                return self.reply(200, {})
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"error": "invalid request"})
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    ledger = Ledger(os.environ["DB_PATH"])
    with ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), Handler) as server:
        threading.Thread(target=ledger.recover, daemon=True).start()
        server.serve_forever()
