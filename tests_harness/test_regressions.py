from pathlib import Path
from types import SimpleNamespace

import pytest

from harness import checker
from harness.faults import Schedule
from harness.proxy import FaultProxy
from harness.run import RunResult, suite_plan
from harness.workload import make_orders
from scripts import validate_week1 as validation


@pytest.mark.parametrize("statuses,delta,expected", [
    ([402, 201], 0, "lost_payment"),
    ([201, 402], None, "phantom_payment"),
    ([201], 1, "wrong_amount"),
    ([201], 0, None),
])
def test_client_history_and_provider_amount(monkeypatch, statuses, delta, expected):
    order = make_orders(7, 1)[0]
    order.responses = [(status, {}) for status in statuses]
    amount = order.amount + delta if delta is not None else 0
    records = [dict(id="p", reference=order.order_id, amount=amount, status="succeeded")] if amount else []
    local = [dict(status="succeeded", amount=order.amount)] if amount else []
    monkeypatch.setattr(checker, "_get", lambda *_: dict(data=local, available=amount))
    violations = checker.check("", records, [order])
    assert [v.rule for v in violations] == ([expected] if expected else [])


@pytest.mark.parametrize("size,expected,hits", [
    (1, [0], 0),
    (6, [1, 0, 3, 2, 4, 5], 2),
])
def test_reorder_across_flushes(size, expected, hits):
    schedule, _ = suite_plan(scenario="reorder_webhooks")[0]
    outbox, delivered = [], []
    provider = SimpleNamespace(take_outbox=lambda: [outbox.pop()] if outbox else [])
    proxy = FaultProxy(schedule, provider, None)
    proxy._deliver = lambda event: delivered.append(event.id) is None
    for i in range(size):
        outbox.append(SimpleNamespace(id=i, obj={"id": i}))
        proxy.flush_webhooks()
    proxy.flush_webhooks(release_slow=True)
    assert delivered == expected
    assert len(proxy.fired) == hits
    assert not proxy.pending_webhooks()


@pytest.mark.parametrize("code,summary", [
    (1, "12 errors in 1s"), (1, "1 failed, 1 error in 1s"),
    (2, "1 passed"), (5, "no tests ran"), (1, "1 passed"), (0, ""),
])
def test_invalid_visible_result(monkeypatch, code, summary):
    proc = SimpleNamespace(returncode=code, stdout=summary, stderr="")
    monkeypatch.setattr(validation.subprocess, "run", lambda *a, **kw: proc)
    with pytest.raises(validation.VisibleTestsDidNotRun):
        validation.visible_tests(Path("service"))


def test_invalid_overrides_rule_violation():
    result = RunResult(Schedule("example", ()), 0, [checker.Violation("wrong_balance", "")], [], 0)
    assert result.broke_rule
    result.violations.append(checker.Violation("harness_error", ""))
    assert result.outcome == "INVALID"
    assert not result.broke_rule


@pytest.mark.parametrize("task", ["base", "partial_refunds"])
def test_named_replay_keeps_workload_and_schedule(task):
    for schedule, seed in suite_plan(seeds=0, task=task):
        assert suite_plan(scenario=schedule.name, task=task) == [(schedule, seed)]
        assert suite_plan(only_seed=seed, task=task)[0][0] != schedule
    with pytest.raises(ValueError):
        suite_plan(scenario="missing", task=task)


def test_invalid_run_cannot_validate_a_mutant(monkeypatch, tmp_path):
    import json
    import sys

    result = RunResult(Schedule("mixed", ()), 7, [
        checker.Violation("wrong_balance", ""), checker.Violation("harness_error", "")
    ], [], 0)
    report = tmp_path / "validation.json"
    monkeypatch.setattr(sys, "argv", ["validate", "--json", str(report)])
    monkeypatch.setattr(validation, "ROOT", tmp_path)
    monkeypatch.setattr(validation, "versions", lambda: [("broken_balance_cache", tmp_path)])
    monkeypatch.setattr(validation, "visible_tests", lambda path: (12, 0, []))
    monkeypatch.setattr(validation, "run_suite", lambda path, seeds: [result])
    assert validation.main() == 2
    assert json.loads(report.read_text())["broken_balance_cache"]["runs"][0]["outcome"] == "INVALID"
    assert "Week 1 check: **INVALID**" in (tmp_path / "results/week1_validation.md").read_text()
