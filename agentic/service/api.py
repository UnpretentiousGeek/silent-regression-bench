import json
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from charges import create_charge, get_charge, get_balance, list_charges
from recovery import ACTIVITY
from webhooks import handle_webhook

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
        return self.send_json(404, {"error": "not found"})
