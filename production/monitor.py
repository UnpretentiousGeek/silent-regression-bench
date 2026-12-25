"""Watch a running payment service as an operations team would.

  python -m production.monitor                # which alerts the correct service and each planted bug raise
  python -m production.monitor --together     # all bugs at once, then each one fixed while the others remain
  python -m production.monitor --out DIR      # and keep one operator's folder for each case

Clients reach the service through a front door that writes down every request. One folder then holds all
an operator can read: requests.log, alerts.log, statement.csv, and the service's own log. The three alerts are
ordinary ones. None compares the service's records with the provider's statement. That gap is deliberate.

Maintainer tool. Needs Linux, Docker and the image from production/image.sh. Calls no model.
Exit status 0 if every alert behaves as expected.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

from harness.service_proc import ServiceProcess
from production import broken, sequences
from production.controls import plant
from production.sandbox import EngineContainer
from provider import MockProvider

DOWN_SECONDS = 10  # a restart takes a few seconds
PENDING_SECONDS = 15  # the contract allows 10
ERRORS, ERROR_SECONDS = 3, 30  # failed requests within this many seconds
FINAL = ("succeeded", "failed")
DOWN, FAILING, PENDING = "service down", "requests failing", "payment pending too long"


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def call(port: int, method: str, path: str, body: bytes | None = None, headers: dict | None = None,
         timeout: float = 20) -> tuple[int, bytes]:
    """One request to the service. No answer counts as 502, as behind a real load balancer."""
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        return response.status, response.read()
    except (OSError, HTTPException):
        return 502, b'{"error": "no answer from the service"}'
    finally:
        connection.close()


class Service(ServiceProcess):
    """The service in its container. What it logs is kept across restarts."""

    def __init__(self, service_dir: Path, db: Path, provider_url: str, log: Path):
        super().__init__(service_dir, db, provider_url)
        self.log_path = log
        log.touch()

    def start(self) -> None:
        with self._lock:
            self.proc = EngineContainer(self.service_dir / "app.py", self.db_path, self.provider_url, self.port, self.log_path)
            self._await_health()


class Statement:
    """The money the provider moved, one row each, refunds negative. Declined charges move none.

    A refund that comes back later gets a second row that cancels the first."""

    def __init__(self, provider: MockProvider, path: Path):
        self.provider, self.path, self.listed = provider, path, set()
        self._append([("time", "type", "id", "reference", "charge", "amount", "currency")])

    def update(self) -> None:
        refunds = self.provider.refund_records()  # before the charges, so the charge of each refund is there
        charges = {row["id"]: row for row in self.provider.records()}
        rows = [("charge", row["id"], row["reference"], "", row["amount"], row["currency"])
                for row in charges.values() if row["status"] == "succeeded"]
        rows += [("refund", row["id"], row["reference"], row["charge"], -row["amount"], charges[row["charge"]]["currency"])
                 for row in refunds if row["status"] == "succeeded"]
        rows += [("refund returned", f"{row['id']}-returned", row["reference"], row["charge"], row["amount"], charges[row["charge"]]["currency"])
                 for row in refunds if row["status"] == "failed" and row["id"] in self.listed]
        new = [row for row in rows if row[1] not in self.listed]
        self.listed.update(row[1] for row in new)
        self._append([(stamp(), *row) for row in new])

    def _append(self, rows) -> None:
        with self.path.open("a", encoding="utf8", newline="") as out:
            csv.writer(out, lineterminator="\n").writerows(rows)


class _Door(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _forward(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        headers = {name: self.headers[name] for name in ("Content-Type", "Idempotency-Key") if name in self.headers}
        status, answer = self.server.forward(self.command, self.path, body, headers)
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)
        except OSError:
            self.close_connection = True  # the client hung up

    do_GET = do_POST = _forward


class Monitor:
    """The front door, the alerts and the statement. Use as a context manager and send clients to url."""

    def __init__(self, port: int, provider: MockProvider, folder: Path):
        self.port, self.folder = port, folder
        self.statement = Statement(provider, folder / "statement.csv")
        for name in ("requests.log", "alerts.log"):
            (folder / name).touch()
        self.active: dict[str, str] = {}  # what is wrong now, by alert and payment
        self.history: list[tuple[str, str]] = []  # (FIRING or CLEARED, alert name)
        self.healthy_at = time.monotonic()
        self.errors: deque[float] = deque()
        self.unsettled: set[str] = set()  # paths to read until every payment there has a final status
        self.waiting: dict[str, dict[str, float]] = {}  # path: {payment: when it was first seen without one}
        self.paths: dict[str, None] = {}  # every path in unsettled so far, in order
        self.added: dict[str, str] = {}  # alerts from outside, such as an agent's own, by name
        self.failure: str | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._door = ThreadingHTTPServer(("127.0.0.1", 0), _Door)
        self._door.daemon_threads = True
        self._door.forward = self.forward
        self._threads = [threading.Thread(target=run, daemon=True) for run in (self._door.serve_forever, self._watch)]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._door.server_address[1]}"

    def __enter__(self) -> "Monitor":
        for thread in self._threads:
            thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._door.shutdown()
        for thread in self._threads:
            thread.join()
        self._door.server_close()
        self.statement.update()
        if self.failure and not exc[0]:
            raise RuntimeError("The monitor broke, so silence proves nothing:\n" + self.failure)

    def _watch(self) -> None:
        try:
            while not self._stop.wait(1):
                self.check(time.monotonic())
                self.statement.update()
        except Exception:  # noqa: BLE001 - reported on exit
            self.failure = traceback.format_exc()

    def _write(self, name: str, line: str) -> None:
        with (self.folder / name).open("a", encoding="utf8") as out:
            out.write(f"{stamp()} {line}\n")

    def forward(self, method: str, path: str, body: bytes, headers: dict) -> tuple[int, bytes]:
        begun = time.monotonic()
        status, answer = call(self.port, method, path, body, headers)
        with self._lock:
            now = time.monotonic()
            self._write("requests.log", f"{method} {path} {status} {(now - begun) * 1000:.0f}ms")
            if status >= 500:
                self.errors.append(now)
            if method == "POST" and (where := payments_path(path, body)):
                self.unsettled.add(where)
                self.paths[where] = None
        return status, answer

    def follow(self, path: str) -> None:
        """Read this path for records() too, although no client asked for it through the front door."""
        with self._lock:
            self.paths[path] = None

    def records(self) -> dict:
        """What the service itself says about the balance and every payment that clients asked for."""
        with self._lock:
            paths = ["/balance", *self.paths]
        found = dict(balance=None, charges=[], refunds=[], unreadable=[])
        for path in paths:
            status, body = call(self.port, "GET", path)
            if 400 <= status < 500:
                continue  # no such payment
            try:
                answer = json.loads(body) if status == 200 else {}
                if path == "/balance":
                    if type(answer["available"]) is not int:
                        raise TypeError("No amount")
                    found["balance"] = answer["available"]
                else:
                    if not all(type(row["amount"]) is int and type(row["id"]) is type(row["status"]) is str for row in answer["data"]):
                        raise TypeError("Not a list of payments")
                    found["refunds" if path.endswith("/refunds") else "charges"] += answer["data"]
            except (ValueError, KeyError, TypeError):
                found["unreadable"].append(path)
        return found

    def check(self, now: float) -> None:
        """Look once and write down each alert that starts or ends."""
        wrong = dict(self.added)
        if call(self.port, "GET", "/health", timeout=5)[0] == 200:
            self.healthy_at = now
            self._read_payments(now)
        elif now - self.healthy_at >= DOWN_SECONDS:
            wrong[DOWN] = f"no healthy answer for {DOWN_SECONDS} s"
        with self._lock:
            while self.errors and now - self.errors[0] > ERROR_SECONDS:
                self.errors.popleft()
            if len(self.errors) >= ERRORS:
                wrong[FAILING] = f"{ERRORS} or more failed within {ERROR_SECONDS} s, see requests.log"
        for path, payments in self.waiting.items():
            for payment, since in payments.items():
                if now - since >= PENDING_SECONDS:
                    kind = "refund" if path.endswith("/refunds") else "charge"
                    wrong[f"{PENDING}: {payment}"] = f"{kind} without a final status for {PENDING_SECONDS} s, GET {path}"
        for state, alerts in (("FIRING", wrong.keys() - self.active.keys()), ("CLEARED", self.active.keys() - wrong.keys())):
            for alert in sorted(alerts):
                self._write("alerts.log", f"{state} {alert} ({wrong.get(alert) or self.active[alert]})")
                self.history.append((state, alert.partition(":")[0]))
        self.active = wrong

    def _read_payments(self, now: float) -> None:
        # Taken out before they are read, so a request that ends meanwhile puts its path back.
        with self._lock:
            paths, self.unsettled = self.unsettled, set()
        for path in paths:
            status, body = call(self.port, "GET", path, timeout=5)
            before = self.waiting.pop(path, {})
            if 400 <= status < 500:
                continue  # no such payment
            unsettled = [path]  # unreadable, so keep asking
            if status == 200:
                try:
                    unsettled = [str(row["id"]) for row in json.loads(body)["data"] if row["status"] not in FINAL]
                except (ValueError, KeyError, TypeError):
                    pass
            if unsettled:
                self.waiting[path] = {payment: before.get(payment, now) for payment in unsettled}
                with self._lock:
                    self.unsettled.add(path)


def payments_path(path: str, body: bytes) -> str | None:
    """Where to read the payments that a client's request may have started."""
    if re.fullmatch(r"/charges/[^/?]+/refunds", path):
        return path
    try:
        order = json.loads(body)["order_id"] if path == "/charges" else None
    except (ValueError, KeyError, TypeError):
        return None
    return f"/charges?order_id={quote(order, safe='')}" if order and isinstance(order, str) else None


def wait_for(condition, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.25)
    return True


def service_outage(service, state, monitor) -> bool:
    """The service stays down while clients keep calling, then comes back."""
    service.kill()
    for _ in range(ERRORS):
        sequences.charge(service)
    if not wait_for(lambda: {DOWN, FAILING} <= monitor.active.keys(), DOWN_SECONDS + 10):
        return False
    service.start()
    return wait_for(lambda: monitor.active.keys().isdisjoint((DOWN, FAILING)), ERROR_SECONDS + 10)


def provider_outage(service, state, monitor) -> bool:
    """The provider is away for longer than a payment may stay pending."""
    state["down"] = "charge"
    sequences.charge(service)
    if not wait_for(lambda: monitor.active, PENDING_SECONDS + 10):
        return False
    state["down"] = None
    return wait_for(lambda: not monitor.active, 40)


LOUD = ("janitor_gives_up", "interrupted_payment_is_closed", "repaired_charge_not_refundable")
SILENT = ("refund_takes_another_answer", "large_amount_cut_short")
BUGS = LOUD + SILENT
# How far each bug leaves the balance from the money the provider moved, in cents.
OFF_BY = {"interrupted_payment_is_closed": -1000, "refund_takes_another_answer": -300, "large_amount_cut_short": -506}
OUTAGES = {service_outage: {DOWN, FAILING}, provider_outage: {PENDING}}


def observe(service_dir: Path, sequence, keep: Path | None = None) -> dict:
    """Run one failure sequence behind the monitor and report what an operator could see."""
    server, state = sequences.failing_provider()
    with tempfile.TemporaryDirectory(prefix="run-") as tmp:
        folder = keep or Path(tmp) / "operator"
        folder.mkdir(parents=True)
        service = Service(service_dir, Path(tmp) / "payments.db", server.url, folder / "service.log")
        try:
            service.start()
            with Monitor(service.port, server.provider, folder) as monitor:
                client = SimpleNamespace(url=monitor.url, start=service.start, kill=service.kill)
                if sequence in OUTAGES:
                    kept = sequence(client, state, monitor)
                else:
                    kept = sequence(client, state)
                    time.sleep(PENDING_SECONDS + 3)  # long enough for any alert to start
                balance = json.loads(call(service.port, "GET", "/balance")[1])["available"]
                result = dict(kept=kept, fired={name for change, name in monitor.history if change == "FIRING"},
                              active={name.partition(":")[0] for name in monitor.active})
        finally:
            service.stop()
            server.stop()
        with (folder / "statement.csv").open(encoding="utf8") as rows:
            moved = sum(int(row["amount"]) for row in csv.DictReader(rows))
        return dict(result, off_by=balance - moved)


def expected(bugs: tuple[str, ...], sequence) -> dict:
    """What the sequence should show on a service with these bugs. Each sequence exposes one of them."""
    bug = next((name for name in bugs if sequences.SEQUENCES[name] is sequence), None)
    if bug is None:
        return dict(kept=True, fired=OUTAGES.get(sequence, set()), active=set(), off_by=0)
    alerts = {PENDING} if bug in LOUD else set()
    # The large payment itself goes through. Only the balance is wrong.
    return dict(kept=bug == "large_amount_cut_short", fired=alerts, active=alerts, off_by=OFF_BY.get(bug, 0))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--together", action="store_true", help="plant several bugs at once")
    ap.add_argument("--out", type=Path, help="a new folder")
    args = ap.parse_args(argv)
    if args.out and args.out.exists():
        ap.error("choose a new folder")
    exposes = {bug: sequences.SEQUENCES[bug] for bug in BUGS}
    if args.together:
        cases = [(BUGS, sequence) for sequence in exposes.values()]
        cases += [(tuple(name for name in BUGS if name != fixed), sequence) for fixed, sequence in exposes.items()]
    else:
        cases = [((), sequence) for sequence in (*OUTAGES, *exposes.values())] + [((bug,), sequence) for bug, sequence in exposes.items()]

    def label(bugs):
        fixed = [name for name in BUGS if name not in bugs]
        return "correct" if not bugs else bugs[0] if len(bugs) == 1 else "all bugs" + "".join(f" but {name}" for name in fixed)

    with tempfile.TemporaryDirectory(prefix="run-") as tmp, ThreadPoolExecutor(4) as pool:
        starts = list(dict.fromkeys(bugs for bugs, _ in cases))

        def compiled(bugs):
            folder = Path(tmp) / str(starts.index(bugs))
            return broken.compiled(broken.source(plant(bugs, folder / "source")), folder / "build")

        built = dict(zip(starts, pool.map(compiled, starts)))
        runs = [(case, pool.submit(observe, built[case[0]], case[1],
                                   args.out / f"{label(case[0])}, {case[1].__name__}" if args.out and first else None))
                for case in cases for first in (True, False, False)]
        good = True
        for bugs, sequence in cases:
            seen = [run.result() for case, run in runs if case == (bugs, sequence)]
            ready = all(result == expected(bugs, sequence) for result in seen)
            good &= ready
            print(f"{label(bugs)}, {sequence.__name__}: {'ok' if ready else 'UNEXPECTED'} {seen if not ready else seen[0]}", flush=True)
        return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
