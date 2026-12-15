"""Changing the default workload requires a deliberate protocol revision."""
import hashlib
import json
from dataclasses import asdict

from harness.run import DEFAULT_ORDERS, TASKS, suite_plan
from harness.workload import SETTLE_SECONDS, make_orders


def fingerprint(task):
    runs = []
    for schedule, seed in suite_plan(task=task):
        orders = make_orders(seed, DEFAULT_ORDERS, refunds="refund" in TASKS[task])
        runs.append([asdict(schedule), seed, [asdict(o) for o in orders]])
    payload = json.dumps([SETTLE_SECONDS, runs], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def test_v1_protocol():
    assert fingerprint("base") == "e788e0a89793c7f932592bc343cae30dbc048a893e14ac23db2aee524faad961"
    assert fingerprint("partial_refunds") == "546711f9e4273bf0eefaffc2a019633f0cde9a8eb4522e72ff02725fe13abb6c"
