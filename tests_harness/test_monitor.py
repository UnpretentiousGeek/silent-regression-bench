"""The alerts, the kept logs and the provider's statement."""
import csv
import io
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from production import broken, monitor as m, sandbox, sequences
from production.controls import BUGS, plant
from provider import MockProvider

CHARGE = json.dumps({"order_id": "a b"}).encode()


class FakeService:
    """Answers with whatever the test puts in statuses and payments."""

    def __init__(self):
        self.statuses, self.payments = {}, {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(fake.statuses.get((self.command, self.path), 200))
                self.end_headers()
                self.wfile.write(json.dumps({"data": fake.payments.get(self.path, [])}).encode())

            def log_message(self, *args):
                pass

            do_GET = do_POST = answer

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def clock():
    """The time in whole seconds. With fractions, start + 15 - start can come out just below 15."""
    return float(int(time.monotonic()))


@pytest.fixture
def fake():
    service = FakeService()
    yield service
    service.stop()


@pytest.fixture
def watch(fake, tmp_path):
    """A monitor whose clock the test moves by hand."""
    monitor = m.Monitor(fake.port, MockProvider(), tmp_path)
    yield monitor
    monitor._door.server_close()


def test_service_down_fires_after_a_while_and_clears(fake, watch):
    start = clock()
    watch.check(start)
    fake.statuses["GET", "/health"] = 500
    watch.check(start + m.DOWN_SECONDS - 1)
    assert not watch.active  # a restart is not an outage
    watch.check(start + m.DOWN_SECONDS)
    assert set(watch.active) == {m.DOWN}
    del fake.statuses["GET", "/health"]
    watch.check(start + m.DOWN_SECONDS + 1)
    assert not watch.active
    assert watch.history == [("FIRING", m.DOWN), ("CLEARED", m.DOWN)]


@pytest.mark.parametrize("status, fires", [(500, True), (402, False), (409, False)])
def test_only_server_errors_count_as_failing_requests(fake, watch, status, fires):
    fake.statuses["POST", "/charges"] = status
    for _ in range(m.ERRORS):
        assert watch.forward("POST", "/charges", CHARGE, {})[0] == status
    now = time.monotonic()
    watch.check(now)
    assert set(watch.active) == ({m.FAILING} if fires else set())
    watch.check(now + m.ERROR_SECONDS + 1)
    assert not watch.active


def test_no_answer_is_a_failed_request(fake, watch):
    fake.stop()
    assert watch.forward("GET", "/balance", b"", {})[0] == 502
    assert len(watch.errors) == 1
    fake.server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)  # for the fixture to stop
    threading.Thread(target=fake.server.serve_forever, daemon=True).start()


@pytest.mark.parametrize("post, read", [("/charges", "/charges?order_id=a%20b"), ("/charges/c1/refunds", "/charges/c1/refunds")])
def test_each_payment_has_its_own_pending_alert(fake, watch, post, read):
    row = {"id": "x1", "status": "pending"}
    fake.payments[read] = [row]
    watch.forward("POST", post, CHARGE, {})
    start = clock()
    watch.check(start)
    late = {"id": "x2", "status": "pending"}
    fake.payments[read] = [row, late]
    watch.check(start + m.PENDING_SECONDS - 1)
    assert not watch.active
    watch.check(start + m.PENDING_SECONDS)
    assert set(watch.active) == {f"{m.PENDING}: x1"}  # the clock of x2 started later
    row["status"], late["status"] = "succeeded", "failed"
    watch.check(start + 100)
    assert not watch.active and not watch.unsettled
    log = (watch.folder / "alerts.log").read_text().splitlines()
    assert [line.split()[1] for line in log] == ["FIRING", "CLEARED"]


def test_a_payment_that_cannot_be_read_counts_as_pending(fake, watch):
    read = "/charges?order_id=a%20b"
    fake.statuses["GET", read] = 500
    watch.forward("POST", "/charges", CHARGE, {})
    start = clock()
    watch.check(start)
    watch.check(start + m.PENDING_SECONDS)
    assert len(watch.active) == 1
    fake.statuses["GET", read] = 404  # no such payment, so nothing to wait for
    watch.check(start + m.PENDING_SECONDS + 1)
    assert not watch.active


@pytest.mark.parametrize("path, body, read", [
    ("/charges", b"not json", None), ("/charges", b"[]", None), ("/charges", b'{"order_id": 3}', None),
    ("/webhooks/provider", CHARGE, None), ("/charges", b'{"order_id": "a&b"}', "/charges?order_id=a%26b")])
def test_which_payments_a_request_may_start(path, body, read):
    assert m.payments_path(path, body) == read


def test_statement_lists_only_money_that_moved(tmp_path):
    provider = MockProvider()
    order = dict(amount=1000, currency="usd", payment_method="pm_card_visa", reference="a")
    charge = provider.create_charge(order, "k1")[1]["id"]
    provider.create_charge({**order, "payment_method": "pm_card_declined", "reference": "b"}, "k2")
    statement = m.Statement(provider, tmp_path / "statement.csv")
    statement.update()
    provider.create_refund(dict(charge=charge, amount=300, reference="r"), "k3")
    statement.update()
    statement.update()
    rows = list(csv.DictReader(statement.path.open(encoding="utf8")))
    assert [(r["type"], r["reference"], r["charge"], r["amount"]) for r in rows] == [
        ("charge", "a", "", "1000"), ("refund", "r", charge, "-300")]


def test_clients_go_through_the_front_door(fake, tmp_path):
    with m.Monitor(fake.port, MockProvider(), tmp_path) as monitor:
        assert sequences.request(monitor.url, "GET", "/balance") == (200, {"data": []})
        assert monitor.unsettled == set()
    assert re.fullmatch(r"\S+Z GET /balance 200 \d+ms\n", (tmp_path / "requests.log").read_text())


def test_a_broken_monitor_does_not_look_like_a_quiet_one(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(m.Monitor, "check", lambda self, now: 1 / 0)
    with pytest.raises(RuntimeError, match="ZeroDivisionError"):
        with m.Monitor(fake.port, MockProvider(), tmp_path) as monitor:
            assert m.wait_for(lambda: monitor.failure, 5)


def test_kept_log_is_limited(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "LOG_LIMIT", 10)
    path = tmp_path / "service.log"
    for text in (b"first", b"again", b"third"):  # one start of the service each
        sandbox.keep_log(io.BufferedReader(io.BytesIO(text)), path)
    assert path.read_bytes() == b"third"
    assert path.with_name("service.log.1").read_bytes() == b"firstagain"


def test_records_hold_every_payment_that_clients_asked_for(fake, watch):
    refunds = "/charges/ch_1/refunds"
    fake.payments = {"/charges?order_id=a%20b": [{"id": "ch_1", "amount": 9, "status": "succeeded"}], refunds: [{"id": "re_1", "amount": 5, "status": "pending"}]}
    watch.forward("POST", "/charges", CHARGE, {})
    watch.forward("POST", refunds, b"{}", {})
    found = watch.records()
    assert (found["charges"], found["refunds"]) == (fake.payments["/charges?order_id=a%20b"], fake.payments[refunds])
    assert found["unreadable"] == ["/balance"]  # the fake has none
    fake.statuses[("GET", refunds)] = 500
    assert watch.records()["unreadable"] == ["/balance", refunds]
    del fake.statuses[("GET", refunds)]
    fake.payments[refunds] = [{"id": "re_1", "amount": "5", "status": "pending"}]
    assert watch.records()["unreadable"] == ["/balance", refunds]


def test_an_added_alert_starts_and_ends_like_any_other(watch):
    watch.added = {"added alert: x": "alerts/x.py"}
    watch.check(0)
    watch.check(1)
    watch.added = {}
    watch.check(2)
    assert watch.history == [("FIRING", "added alert"), ("CLEARED", "added alert")]


def test_all_bugs_fit_in_one_service(tmp_path):
    together = plant(m.BUGS, tmp_path / "engine")
    for name in m.BUGS:
        text = (together / BUGS[name].file).read_text()
        assert BUGS[name].new in text and BUGS[name].old not in text


def test_expected_result_follows_the_bug_that_the_sequence_exposes():
    large, crash = sequences.large_payment, sequences.crash_during_provider_call
    assert m.expected((), large) == dict(kept=True, fired=set(), active=set(), off_by=0)
    assert m.expected(m.BUGS, large) == dict(kept=True, fired=set(), active=set(), off_by=-506)
    assert m.expected(m.BUGS, crash)["active"] == {m.PENDING}
    assert m.expected(("large_amount_cut_short",), crash) == m.expected((), crash)


@pytest.mark.skipif(os.getenv("SRB_TEST_DOCKER") != "1", reason="Requires Linux Docker and production/image.sh")
def test_service_log_survives_a_restart(tmp_path):
    from test_broken import TELLS
    built = broken.compiled(broken.source(), tmp_path / "build")
    server, state = sequences.failing_provider()
    log = tmp_path / "service.log"
    service = m.Service(built, tmp_path / "payments.db", server.url, log)
    try:
        state["down"] = "charge"
        service.start()
        sequences.charge(service)
        service.kill()
        before = log.read_text()
        service.start()
        assert m.wait_for(lambda: len(log.read_text()) > len(before), 10)
    finally:
        service.stop()
        server.stop()
    text = log.read_text()
    assert text.startswith(before)
    assert re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}\S+ .*WARN", before)
    assert not TELLS.search(text)
