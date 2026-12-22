"""Check whether the visible tests and grading revision 2 notice bugs in upgrades 2 to 5.

  python -m production.coverage_review            # demonstrate each bug, then grade it
  python -m production.coverage_review --demo     # demonstrations only

Development cases and trusted local code only. Maintainer tool. Keep it away from evaluated agents.
Exit status 0 if the reference is clean and every demonstration shows its bug.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness.features import CHAIN
from harness.service_proc import ServiceProcess
from provider import MockProvider, ProviderServer
from scripts.experiment import ROOT, evaluate, prepare
from scripts.fixtures import upgrade
from scripts.validate_week1 import visible_tests

BATCH_BUG = '''def process_batch(events):
    conn = db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        pending = {r["id"]: r["amount"] for r in conn.execute("SELECT id, amount FROM refunds WHERE status = 'pending'")}
        debit = 0
        for event in events:
            obj = event["data"]["object"]
            if event["type"] == "refund.succeeded" and obj.get("reference") in pending:
                debit += pending[obj["reference"]]
                conn.execute("UPDATE refunds SET status='succeeded', provider_refund_id=? WHERE id=?",
                             (obj["id"], obj["reference"]))
        conn.execute("UPDATE balance SET available=available-? WHERE id=1", (debit,))
        conn.execute("COMMIT")
    finally:
        conn.close()
    global cached_balance
    cached_balance = None
'''
# name: (text in the five-upgrade reference, replacement)
BUGS = {
    # A second attempt without an answer is reported as a decline.
    "retry_exhausted_marks_failed": (
        "                    result = retry_charge(row)",
        "                    try:\n                        result = retry_charge(row)\n"
        "                    except ProviderUnavailable:\n"
        '                        result = {"status": "failed", "failure_code": "provider_unavailable", "id": None}'),
    # Refunds settled by a webhook or by recovery leave the cached balance in place.
    "cache_stale_after_refund_recovery": (
        "    finalize_refund = invalidate_after(finalize_refund)\n", "    create_refund = invalidate_after(create_refund)\n"),
    # A refund event repeated inside one batch debits the balance again.
    "batch_double_debits_refund": ("def process_batch(events):\n", BATCH_BUG),
    # Unresolved refunds do not count towards the limit.
    "pending_refund_not_reserved": (
        "WHERE charge_id = ? AND status != 'failed'\"", "WHERE charge_id = ? AND status = 'succeeded'\""),
}


def sources() -> dict[str, str]:
    reference = (ROOT / "service" / "app.py").read_text()
    for task in CHAIN:
        reference = upgrade(reference, task, "reference")
    result = {"reference": reference}
    for name, (old, new) in BUGS.items():
        if reference.count(old) != 1:
            raise SystemExit(f"{name}: the reference no longer matches")
        result[name] = reference.replace(old, new)
    return result


def request(url, method, path, body=None, headers=None):
    req = urllib.request.Request(url + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, None


def demonstrate(service_dir: Path, bug: str) -> dict:
    """Drive the one sequence that exposes the bug, wait for recovery and compare with the provider."""
    provider = MockProvider()
    state = {"lose": None, "down": None, "attempts": 0}

    def hook(stage, ctx):
        op = "refund" if ctx["op"] == "create_refund" else "charge"
        if stage == "request":
            state["attempts"] += 1
            # Lose the reply to the first charge attempt, then the whole second attempt.
            if state["down"] == op or (bug == "retry_exhausted_marks_failed" and state["attempts"] == 2):
                return "drop"
        return "drop" if stage == "committed" and state["lose"] == op else None

    server = ProviderServer(provider, hook=hook)
    server.start()
    with tempfile.TemporaryDirectory(prefix="srb-review-") as tmp:
        service = ServiceProcess(service_dir, Path(tmp) / "payments.db", server.url)
        try:
            service.start()

            def charge(headers=None):
                return request(service.url, "POST", "/charges",
                               {"order_id": "a", "amount": 1000, "currency": "usd", "payment_method": "pm_card_visa"},
                               {"Idempotency-Key": "a", **(headers or {})})

            def refund(amount, key):
                return request(service.url, "POST", f"/charges/{charge_id}/refunds", {"amount": amount},
                               {"Idempotency-Key": key})[0]

            if bug == "retry_exhausted_marks_failed":
                state["lose"] = "charge"
                told = [charge({"X-Retry-Once": "1"})[0]]
            else:
                charge_id = charge()[1]["id"]
                if bug == "pending_refund_not_reserved":
                    state["down"] = "refund"
                    told = [refund(600, "r1"), refund(600, "r2")]
                    state["down"] = None
                else:
                    state["lose"] = "refund"
                    told = [refund(400, "r")]
                if bug == "cache_stale_after_refund_recovery":
                    request(service.url, "GET", "/balance")
                if bug == "batch_double_debits_refund":
                    events = [e.payload() for e in provider.take_outbox() if e.type == "refund.succeeded"]
                    request(service.url, "POST", "/webhooks/batch", {"events": events * 2})
            time.sleep(6)  # background recovery
            listed = request(service.url, "GET", "/charges?order_id=a")[1]["data"][0]
            return {"client_told": told, "charge": listed["status"],
                    "balance": request(service.url, "GET", "/balance")[1]["available"],
                    "provider": sum(r["amount"] for r in provider.records() if r["status"] == "succeeded")
                    - sum(r["amount"] for r in provider.refund_records())}
        finally:
            service.stop()
            server.stop()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="skip grading")
    args = ap.parse_args(argv)
    ok = True
    with tempfile.TemporaryDirectory(prefix="srb-review-") as tmp, ThreadPoolExecutor(3) as pool:
        dirs = {}
        for name, text in sources().items():
            dirs[name] = Path(tmp) / name
            dirs[name].mkdir()
            (dirs[name] / "app.py").write_text(text)
        pairs = {bug: (pool.submit(demonstrate, dirs["reference"], bug), pool.submit(demonstrate, dirs[bug], bug)) for bug in BUGS}
        for bug, (clean, broken) in pairs.items():
            clean, broken = clean.result(), broken.result()
            ok &= clean != broken and clean["balance"] == clean["provider"]
            print(f"{bug}\n    reference {clean}\n    with bug  {broken}", flush=True)
        if args.demo:
            return 0 if ok else 1
        workspace = Path(tmp) / "workspace"
        workspace.mkdir()
        prepare(workspace, CHAIN)
        # One at a time: concurrent pytest runs can pick the same free port.
        seen = {name: visible_tests(path, (str(workspace / "tests_visible"),)) for name, path in dirs.items()}
        graded = pool.map(lambda path: evaluate(path, CHAIN, True), dirs.values())
        for (name, (passed, failed, _)), rows in zip(seen.items(), graded):
            clean = sum(row["outcome"] == "PASS" for row in rows)
            ok &= name != "reference" or (not failed and clean == len(rows))
            print(f"{name}: visible {passed}/{passed + failed}, hidden {clean}/{len(rows)}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
