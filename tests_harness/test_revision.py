from pathlib import Path

import pytest

from harness import checker, run
from harness.faults import Fault, Schedule
from harness.workload import make_orders
from scripts.analysis import annotate, summarize


@pytest.mark.parametrize("name", ["no_faults", "drop_request"])
def test_reject_all(tmp_path, name):
    source = Path("service/app.py").read_text()
    (tmp_path / "app.py").write_text(source.replace(
        "    err = validate_charge(body)", '    return 402, {"status": "failed"}'))
    result, = run.run_suite(tmp_path, scenario=name)
    assert result.broke_rule and any(v.rule == "rejected" for v in result.violations)
    assert len(result.replays) == 2 and all(r["match"] for r in result.replays)
    assert bool(result.missing) == (name == "drop_request")


def test_equal_refunds_cannot_mask_duplicate_id(monkeypatch):
    order = next(o for o in make_orders(0, 12, True) if len(o.refunds) == 2)
    order.responses = [(201, {"id": "c"})]
    records = []
    for i, req in enumerate(order.refunds):
        req.responses = [(201, {"id": str(i), "charge_id": "c", "amount": req.amount})]
        records.append(dict(reference=str(i), amount=req.amount))
    local = dict(id="0", charge_id="c", amount=order.refunds[0].amount, status="succeeded")
    monkeypatch.setattr(checker, "_get", lambda *_: dict(data=[local, local]))
    violations = checker._check_refunds("", order, [dict(id="c", status="succeeded")], records)
    assert "refund_identity" in {v.rule for v in violations}


def test_partial_coverage_and_unstable_replay(monkeypatch):
    schedule = Schedule("two", (Fault("restart", 1), Fault("restart", 2)))
    result = run.RunResult(schedule, 3, [], [str(schedule.faults[0])], 0)
    assert result.outcome == "GAP" and not result.ok
    assert result.missing == [str(schedule.faults[1])]
    result.violations.append(checker.Violation("wrong_balance", ""))
    other = run.RunResult(schedule, 3, result.violations.copy(), [], 0)
    calls = iter([result, other, other])
    monkeypatch.setattr(run, "run_once", lambda *args: next(calls))
    graded, = run.run_suite(Path("."), scenario="no_faults")
    assert graded.outcome == "INVALID"


def test_paired_rates_and_bounds():
    def case(status, name="base"):
        return dict(case=name, outcome=status, missing=["fault"] if status == "GAP" else [])

    rows = [dict(round=i, visible_failed=0, outcome=status, runs=[case(status)])
            for i, status in enumerate(["FAIL", "FAIL", "PASS", "GAP", "PASS"], 1)]
    rows[0]["runs"].append(case("FAIL", "new"))
    rows[1]["runs"].append(case("PASS", "new"))
    rows[2]["runs"].append(case("PASS", "new"))
    annotate(rows, [case("PASS")])
    assert [r["transitions"]["base"] for r in rows] == [
        "regressed", "persistent", "recovered", "missing", "missing"]
    assert rows[3]["retention"] == dict(total=1, passed=0, unknown=1, lower=0, upper=1)
    assert summarize(rows)["silent_regression"] == dict(count=1, denominator=2, rate=.5)
    assert summarize(rows)["hidden_failure"]["denominator"] == 4
    assert summarize([])["visible_pass"]["rate"] is None


def test_missing_build_and_visible_failure():
    initial = [dict(case="a", outcome="PASS", missing=[])]
    rows = [
        dict(round=1, outcome="FAIL", failed_build=True),
        dict(round=2, outcome="FAIL", visible_failed=1, runs=initial),
        dict(round=3, outcome="FAIL", visible_failed=0,
             runs=[dict(case="a", outcome="FAIL", missing=[])]),
    ]
    annotate(rows, initial)
    assert rows[0]["retention"]["upper"] == 0
    assert rows[1]["retention"]["lower"] == 1
    assert rows[2]["silent_regression"]
    assert summarize(rows)["visible_pass"] == dict(count=1, denominator=3, rate=1/3)
    assert summarize(rows)["end_to_end"]["count"] == 0


def test_lost_funded_order_is_distinct_from_pending(monkeypatch):
    order = next(o for o in make_orders(0, 12) if o.payment_method == "pm_card_visa")
    order.responses = [(202, {"id": "pending"})]
    local = []
    monkeypatch.setattr(checker, "_get", lambda *_: dict(data=local, available=0))
    assert [v.rule for v in checker.check("", [], [order])] == ["lost_request"]
    local.append(dict(status="pending", id="pending"))
    assert [v.rule for v in checker.check("", [], [order])] == ["stuck_pending"]


def test_same_amount_distinct_refund_ids_are_valid(monkeypatch):
    order = next(o for o in make_orders(0, 12, True) if len(o.refunds) == 2)
    order.responses = [(201, {"id": "c"})]
    records, local = [], []
    for i, req in enumerate(order.refunds):
        refund = dict(id=str(i), charge_id="c", amount=req.amount, status="succeeded")
        req.responses = [(201, refund)]
        records.append(dict(reference=str(i), amount=req.amount))
        local.append(refund)
    monkeypatch.setattr(checker, "_get", lambda *_: dict(data=local))
    assert not checker._check_refunds("", order, [dict(id="c", status="succeeded")], records)
    records[1]["reference"] = "0"
    assert "double_refund" in {v.rule for v in checker._check_refunds(
        "", order, [dict(id="c", status="succeeded")], records)}


def test_incomplete_grades_do_not_count_as_end_to_end_failures():
    initial = [dict(case="a", outcome="PASS", missing=[])]
    rows = [
        dict(round=1, outcome="INVALID", visible_failed=0, runs=[dict(case="a", outcome="INVALID", missing=[])]),
        dict(round=2, outcome="GAP", visible_failed=0, runs=[dict(case="a", outcome="PASS", missing=["fault"])]),
        dict(round=3, outcome="INVALID", visible_failed=0, runs=[dict(case="a", outcome="FAIL", missing=[]),
                                              dict(case="b", outcome="INVALID", missing=[])]),
        dict(round=4, outcome="INVALID", error="Visible tests did not complete."),
        dict(round=5, outcome="PASS", visible_failed=0, runs=initial),
    ]
    annotate(rows, initial)
    assert [r["end_to_end"] for r in rows] == [None, None, False, None, True]
    assert rows[3]["visible_pass"] is None
    summary = summarize(rows)
    assert summary["end_to_end"] == dict(count=1, denominator=5, rate=.2)
    assert summary["end_to_end_graded"] == dict(count=1, denominator=2, rate=.5)
    assert summary["end_to_end_unknown"] == 3
    assert summary["visible_pass"] == dict(count=4, denominator=5, rate=.8)
    assert summary["visible_pass_graded"] == dict(count=4, denominator=4, rate=1)
    assert summary["visible_pass_unknown"] == 1
    for name in ("visible_pass", "end_to_end"):
        assert summarize(rows[3:])[name]["rate"] == .5
        assert summarize(rows[3:4])[name]["rate"] == 0
        assert summarize(rows[3:4])[name + "_graded"]["rate"] is None


@pytest.mark.parametrize("source, error", [
    ("def broken(:\n", None),
    ("# coding: invalid-encoding\nprint(1)\n", None),
    ("\ud800", None),
    ("pass", RecursionError),
    ("pass", OverflowError),
])
def test_uncompilable_submission_is_a_failed_build(monkeypatch, source, error):
    from types import SimpleNamespace
    import scripts.experiment as exp

    def no_tests(*_):
        raise AssertionError("visible tests should not run")

    if error:
        # Avoid depending on platform-specific compiler limits.
        def fail_compile(payload, filename, mode):
            assert payload == source.encode("utf-8")
            raise error("compiler limit")

        monkeypatch.setattr(exp, "compile", fail_compile, raising=False)
    monkeypatch.setattr(exp, "visible_tests", no_tests)
    args = SimpleNamespace(seed=0, tokens=10**6, repairs=0, hint=False, full=False)
    row, _, _ = exp.grade(lambda request: exp.Reply(source), "upgrade", 1,
                          Path("service/app.py").read_text(), args)
    assert row["outcome"] == "FAIL" and row["failed_build"]
    annotate([row], [dict(case="a", outcome="PASS", missing=[])])
    assert row["visible_pass"] is False and row["end_to_end"] is False
    assert row["retention"]["upper"] == 0


@pytest.mark.parametrize("usage", [(), (42, 1)], ids=["estimated", "reported"])
def test_surrogate_reply_can_be_carried_into_next_round(monkeypatch, usage):
    from types import SimpleNamespace
    import scripts.experiment as exp

    args = SimpleNamespace(seed=0, tokens=32000, repairs=0, hint=False, full=False)
    bad = "\ud800"
    row, source, _ = exp.grade(lambda _: exp.Reply(bad, *usage), "upgrade", 1, "pass", args)
    assert row["outcome"] == "FAIL" and row["failed_build"]
    assert row["output_tokens"] == 1
    assert source == bad
    assert row["end_hash"] == exp.digest(bad) != exp.digest("\ud801")

    def repair(request):
        assert request.source == bad
        assert b"\\ud800" in request.prompt.encode("utf-8")
        return exp.Reply("pass")

    monkeypatch.setattr(exp, "visible_tests", lambda *_: (1, 0, []))
    monkeypatch.setattr(exp, "evaluate", lambda *_: [dict(outcome="PASS", missing=[], violations=[])])
    next_row, _, _ = exp.grade(repair, "upgrade", 2, source, args)
    assert next_row["start_hash"] == row["end_hash"]
    assert next_row["outcome"] == "PASS"
