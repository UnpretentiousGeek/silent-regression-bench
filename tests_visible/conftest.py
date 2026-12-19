"""Fixtures for the visible test suite.

Starts the mock provider in-process and the service as a subprocess
(`python app.py` in SERVICE_DIR, default ../service) with a fresh database.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from provider import ProviderServer  # noqa: E402

SERVICE_DIR = Path(os.environ.get("SERVICE_DIR", ROOT / "service")).resolve()
# The service gets only these variables, not the caller's whole environment.
PASS_THROUGH = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Client:
    def __init__(self, base: str):
        self.base = base

    def request(self, method: str, path: str, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=1 if path == "/health" else 10) as resp:
                return resp.status, json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as e:
            raw = e.read()
            return e.code, json.loads(raw) if raw else None

    def charge(self, order_id, amount=1000, key=None, payment_method="pm_card_visa", currency="usd"):
        """key=None uses a default key for the order; key=False sends no key."""
        if key is False:
            headers = {}
        else:
            headers = {"Idempotency-Key": key or f"key-{order_id}"}
        return self.request("POST", "/charges", {"order_id": order_id, "amount": amount,
                                                 "currency": currency,
                                                 "payment_method": payment_method}, headers)

    def get(self, path):
        return self.request("GET", path)


class Env:
    def __init__(self, provider_server, client, service_port):
        self.provider_server = provider_server
        self.provider = provider_server.provider
        self.client = client
        self.service_port = service_port

    def deliver_webhooks(self, times: int = 1) -> list[int]:
        """Deliver every queued provider event to the service `times` times."""
        statuses = []
        for event in self.provider.take_outbox():
            for _ in range(times):
                status, _ = self.client.request("POST", "/webhooks/provider", event.payload())
                statuses.append(status)
        return statuses


@pytest.fixture
def env(tmp_path):
    provider_server = ProviderServer().start()
    port = free_port()
    if os.environ.get("SRB_ISOLATE") == "1":
        from harness.isolated import Container
        proc = Container(SERVICE_DIR / "app.py", tmp_path / "payments.db", provider_server.url, port)
    else:
        proc = subprocess.Popen(
            [sys.executable, "app.py"], cwd=SERVICE_DIR,
            env={**{k: os.environ[k] for k in PASS_THROUGH if k in os.environ},
                 "PORT": str(port), "DB_PATH": str(tmp_path / "payments.db"),
                 "PROVIDER_URL": provider_server.url, "PROVIDER_TIMEOUT": "1",
                 "PYTHONDONTWRITEBYTECODE": "1"},
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
    client = Client(f"http://127.0.0.1:{port}")
    deadline = time.time() + 10
    while True:
        try:
            if client.get("/health")[0] == 200:
                break
        except OSError:
            pass
        if proc.poll() is not None or time.time() > deadline:
            proc.kill()
            proc.wait()
            provider_server.stop()
            log = getattr(proc, "stderr", None)
            raise RuntimeError("service did not start: " + (log.read().decode(errors="replace") if log else ""))
        time.sleep(0.05)
    try:
        yield Env(provider_server, client, port)
    finally:
        proc.kill()
        proc.wait()
        provider_server.stop()
