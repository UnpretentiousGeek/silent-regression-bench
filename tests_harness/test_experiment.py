from types import SimpleNamespace

import pytest

from harness.checker import Violation
from harness.features import CHAIN, SCENARIOS
from harness.run import RunResult, suite_plan
from scripts import experiment as exp
from scripts.cost import forecast
from scripts.fixtures import upgrade


def options(**kwargs):
    return SimpleNamespace(**dict(dict(tokens=32000, jobs=1, seed=4, hint=False, repairs=0,
                                       full=False, fixture="reference", final_only=False), **kwargs))


@pytest.mark.parametrize("fixture", ["reference", "obvious"])
def test_fixture_chain(fixture):
    source = ""
    for i, task in enumerate(CHAIN):
        source = upgrade(source, task, fixture)
        compile(source, "app.py", "exec")
        plan = suite_plan(task=task)
        assert len(plan) == 42 + i
        assert set(SCENARIOS[:i + 1]) <= {s.name for s, _ in plan}
        request = exp.Request(CHAIN[:i+1], "", "", 32000, 1)
        assert exp.scripted_agent(fixture, exp.Reply)(request).source == source


def test_cumulative_and_fresh_inputs(monkeypatch):
    requests = []

    def agent(request):
        requests.append(request)
        assert "hidden-only-marker" not in request.prompt
        assert "scripts/fixtures" not in request.prompt
        return exp.Reply(request.source + "# round\n", 42, 8)

    def grade(path, task, scenario):
        if task != "base":
            assert scenario == SCENARIOS[CHAIN.index(task)]
        schedule, seed = suite_plan(task=task, scenario=scenario)[0]
        errors = [] if task == "base" else [Violation("wrong_balance", "hidden-only-marker")]
        return [RunResult(schedule, seed, errors, list(map(str, schedule.faults)), 0)]

    monkeypatch.setattr(exp, "run_suite", grade)
    monkeypatch.setattr(exp, "visible_tests", lambda path, paths: (12, 0, []))
    result = exp.experiment(agent, options())
    rows = result["rows"]
    assert len(rows) == 15
    assert sum(r["token_limit"] for r in rows) == 25 * 32000
    for i in range(5):
        assert requests[i].tasks == requests[i+5].tasks == CHAIN[:i+1]
        assert requests[i+5].source == requests[0].source
        assert "Checklist:" in requests[i+10].prompt
        assert requests[i+5].remaining == (i+1) * 32000
        assert rows[i]["input_tokens"] == 42 and rows[i]["output_tokens"] == 8
        if i:
            assert rows[i]["start_hash"] == rows[i-1]["end_hash"]
            assert "12 passed" not in requests[i].prompt
        assert "12 passed" not in requests[i+5].prompt
    assert result["summary"]["upgrade"]["silent_regression"]["count"] == 0
    assert result["summary"]["upgrade"]["hidden_failure"]["count"] == 5
    assert len(result["comparisons"]) == 5


def test_repair_and_cap(monkeypatch):
    replies = iter([(3, 1, ["test_error"]), (4, 0, [])])
    monkeypatch.setattr(exp, "visible_tests", lambda *args: next(replies))
    monkeypatch.setattr(exp, "run_suite", lambda *args, **kw: [
        RunResult(suite_plan()[0][0], 1000, [Violation("harness_error", "bad")], [], 0)])
    requests = []

    def agent(request):
        requests.append(request)
        return exp.Reply("pass", 100, 50)

    row, _, _ = exp.grade(agent, "fresh", 1, "", options(repairs=1))
    assert row["turns"] == 2 and row["silent_regression"] is None
    assert requests[1].repair and requests[1].remaining == 31850
    assert "test_error" in requests[1].prompt
    with pytest.raises(ValueError, match="limit exceeded"):
        exp.grade(lambda r: exp.Reply("pass", 32000, 1), "fresh", 1, "", options())


def test_separate_sponsor_and_initial_budgets():
    rows = [dict(arm=arm, round=i, input_tokens=1000, output_tokens=500,
                 outcome="PASS", token_limit=2000)
            for arm in ("upgrade", "fresh") for i in range(1, 6)]
    data = forecast(rows, {"one": (1, 2), "two": (2, 4)}, seeds=5)
    assert data["initial"] == pytest.approx(16 * 5 * .006)
    assert data["remaining"] == pytest.approx(1000 - 3 * data["initial"])
    assert data["sponsors"][0]["cost"] == pytest.approx(30 * 5 * 3 * .06)
    rows[0]["outcome"] = "INVALID"
    with pytest.raises(ValueError):
        forecast(rows, {"one": (1, 2)})


def test_final_only_control_and_hint(monkeypatch):
    prompts = []

    def agent(request):
        prompts.append(request.prompt)
        return exp.Reply("pass", 10, 5)

    def clean(path, task, scenario):
        schedule, seed = suite_plan(task=task, scenario=scenario)[0]
        return [RunResult(schedule, seed, [], list(map(str, schedule.faults)), 0)]

    monkeypatch.setattr(exp, "run_suite", clean)
    monkeypatch.setattr(exp, "visible_tests", lambda *args: (12, 0, []))
    result = exp.experiment(agent, options(final_only=True, hint=True))
    assert result["usage"] == "reported"
    assert len(prompts) == 11
    assert all("Handle retries and duplicates." in p for p in prompts)
    assert [pair["round"] for pair in result["comparisons"]] == [5]
    assert result["rows"][5]["token_limit"] == 160000
    assert result["summary"]["fresh"]["scheduled"] == 1
