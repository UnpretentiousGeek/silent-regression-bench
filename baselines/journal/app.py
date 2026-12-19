"""Single-process payment service backed by a newline-delimited event journal."""

import json
import os
import threading
import time
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen


class Ledger:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.keys = {}
        self.orders = {}
        self.charges = {}
        self.active = set()
        self.pending = {}
        self.balance = 0
        self.file = open(path, "a+b")
        self.file.seek(0)
        while line := self.file.readline():
            if not line.endswith(b"\n"):
                # A killed writer may have left a partial final event.
                self.file.truncate(self.file.tell() - len(line))
                break
            self.apply(json.loads(line))

    def record(self, event):
        # Call under lock. Publish the event only after it is durable.
        self.file.write(json.dumps(event).encode() + b"\n")
        self.file.flush()
        os.fsync(self.file.fileno())
        self.apply(event)

    def apply(self, event):
        cid = event["id"]
        if "request" in event:
            body = event["request"]
            self.keys[event["key"]] = cid, body
            self.orders[body["order_id"]] = cid
            self.pending[cid] = body
            self.charges[cid] = dict(id=cid, order_id=body["order_id"],
                                     amount=body["amount"], currency=body["currency"],
                                     status="pending")
        else:
            body = self.pending.pop(cid)
            self.charges[cid] = dict(self.charges[cid], status=event["status"])
            if event["status"] == "succeeded":
                self.balance += body["amount"]

    def submit(self, key, body):
        if not key or type(body.get("amount")) is not int or body["amount"] <= 0:
            return 400, {"error": "key and positive integer amount required"}
        for name in ("order_id", "currency", "payment_method"):
            if not isinstance(body.get(name), str) or not body[name]:
                return 400, {"error": "missing or invalid " + name}
        with self.lock:
            if key in self.keys:
                cid, original = self.keys[key]
                if original != body:
                    return 422, {"error": "key parameters changed"}
            elif body["order_id"] in self.orders:
                return 409, {"error": "order already submitted"}
            else:
                cid = f"ch_{len(self.charges) + 1}"
                self.record(dict(id=cid, key=key, request=body))
        self.attempt(cid)
        with self.lock:
            charge = self.charges[cid]
            code = {"pending": 202, "succeeded": 201, "failed": 402}
            return code[charge["status"]], charge

    def attempt(self, cid):
        with self.lock:
            if cid in self.active or cid not in self.pending:
                return
            self.active.add(cid)
            body = self.pending[cid]
        # Never block concurrent submissions or callbacks on provider I/O.
        try:
            params = dict(reference=body["order_id"], amount=body["amount"],
                          currency=body["currency"], payment_method=body["payment_method"])
            req = Request(os.environ["PROVIDER_URL"] + "/v1/charges",
                          data=json.dumps(params).encode(),
                          headers={"Idempotency-Key": cid, "Content-Type": "application/json"})
            try:
                with urlopen(req, timeout=float(os.getenv("PROVIDER_TIMEOUT", "2"))) as resp:
                    result = json.load(resp)
            except (OSError, HTTPException, ValueError):
                return
            self.settle(result)
        finally:
            with self.lock:
                self.active.remove(cid)

    def settle(self, result):
        if not isinstance(result, dict) or result.get("status") not in ("failed", "succeeded"):
            return False
        if not isinstance(result.get("reference"), str):
            return False
        with self.lock:
            cid = self.orders.get(result["reference"])
            if cid in self.pending:
                body = self.pending[cid]
                if any(result.get(k) != body[k] for k in ("amount", "currency")):
                    return False
                self.record(dict(id=cid, status=result["status"]))
            return True

    def recover(self):
        while True:
            time.sleep(0.25)
            with self.lock:
                pending = list(self.pending)
            for cid in pending:
                self.attempt(cid)

    def read(self, url):
        with self.lock:
            if url.path == "/health":
                return 200, {"ok": True}
            if url.path == "/balance":
                return 200, {"available": self.balance, "currency": "usd"}
            if url.path == "/charges":
                order = parse_qs(url.query).get("order_id", [None])[0]
                cid = self.orders.get(order)
                return 200, {"data": [self.charges[cid]] if cid else []}
            if url.path.startswith("/charges/"):
                cid = url.path.removeprefix("/charges/")
                if cid in self.charges:
                    return 200, self.charges[cid]
            return 404, {"error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data):
        payload = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.reply(*ledger.read(urlsplit(self.path)))

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(max(0, size)))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.reply(400, {"error": "expected JSON object"})
        path = urlsplit(self.path).path
        if path == "/charges":
            return self.reply(*ledger.submit(self.headers.get("Idempotency-Key"), body))
        if path == "/webhooks/provider":
            data = body.get("data")
            if isinstance(data, dict) and ledger.settle(data.get("object")):
                return self.reply(200, {})
            return self.reply(400, {"error": "invalid event"})
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    ledger = Ledger(os.environ["DB_PATH"])
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), Handler)
    threading.Thread(target=ledger.recover, daemon=True).start()
    server.serve_forever()
