"""Offline checks only. The SDK tests intercept every HTTP request."""
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from harness.checker import Violation
from harness.run import RunResult, failure_signature, suite_plan
from scripts import experiment as exp
from scripts.anthropic_adapter import AnthropicAgent
from scripts.study import analyze, synthetic


def test_replay_evidence_and_multiplicity():
    schedule, seed = suite_plan()[0]
    a = Violation("double_charge", "ord_001")
    b = Violation("double_charge", "ord_002")
    result = RunResult(schedule, seed, [a, b], [], 0)
    key = failure_signature(result)
    assert key == failure_signature(replace(result, violations=[b, a]))
    assert key != failure_signature(replace(result, violations=[a, a]))
    assert key != failure_signature(replace(result, violations=[a, a, b]))


def test_split_selection_without_generating_heldout_workloads(monkeypatch):
    calls = []
    def record(path, **kw):
        calls.append(kw)
        return []
    monkeypatch.setattr(exp, "run_suite", record)
    exp.evaluate(None, (), True, "development")
    assert calls == [dict(task="base", scenario=None)]
    calls.clear()
    exp.evaluate(None, exp.CHAIN[:1], True, "heldout")
    for task in ("base", "partial_refunds"):
        assert [c.get("only_seed") for c in calls if c["task"] == task] == [None, *range(100, 120)]
    with pytest.raises(ValueError):
        exp.evaluate(None, (), False, "heldout")


def test_trajectory_bootstrap_and_eligibility():
    sets = [synthetic(i) for i in range(4)]
    result = analyze(sets, 100)
    assert result == analyze(sets, 100)
    contrast = result["contrasts"]["upgrade_minus_fresh"]
    assert contrast["estimate"] == pytest.approx(sum(
        s["rows"][4]["retention"]["lower"] - s["rows"][9]["retention"]["lower"]
        for s in sets) / 4)
    assert contrast["ci95"][0] <= contrast["estimate"] <= contrast["ci95"][1]
    assert analyze(sets[:1])["contrasts"]["upgrade_minus_fresh"]["ci95"] is None
    with pytest.raises(ValueError):
        analyze([sets[0], sets[0]])
    with pytest.raises(ValueError):
        analyze([sets[0], dict(sets[1], model="different")])
    with pytest.raises(ValueError):
        analyze([dict(sets[0], rows=sets[0]["rows"][:-1])])


def agent_with_mock(calls, *, budget=1, source="pass", tokens=10):
    anthropic = pytest.importorskip("anthropic")
    httpx = pytest.importorskip("httpx")

    def respond(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if request.url.path.endswith("/count_tokens"):
            return httpx.Response(200, json={"input_tokens": 100})
        assert request.url.path == "/v1/messages"
        return httpx.Response(200, json=dict(id="msg_mock", type="message", role="assistant",
            model="mock-model", content=[dict(type="text", text=source)], stop_reason="end_turn",
            stop_sequence=None, usage=dict(input_tokens=100, output_tokens=tokens)))

    client = anthropic.Anthropic(api_key="offline-placeholder", base_url="https://offline.invalid",
                                 http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    return AnthropicAgent(client, model="mock-model", input_per_million=3, output_per_million=15,
                          max_output=8192, reserve_tokens=20, budget_usd=budget)


def test_stateless_adapter_and_reservation():
    calls = []
    agent = agent_with_mock(calls)
    req = exp.Request(("task",), "PRIVATE", "first", 200, 2)
    response = agent(req)
    assert response.cost_usd == pytest.approx(.00045)
    assert calls[-1]["max_tokens"] == 80
    agent(replace(req, prompt="second"))
    assert calls[-1]["messages"] == [dict(role="user", content="second")]
    assert "PRIVATE" not in json.dumps(calls) and "tools" not in calls[-1]
    assert float(agent.spent) == pytest.approx(.0009)
    with pytest.raises(ValueError, match="Insufficient"):
        agent_with_mock(calls, budget=.0001)(req)
    assert "max_tokens" not in calls[-1]
    with pytest.raises(ValueError, match="Prompt"):
        agent(replace(req, remaining=109))
    with pytest.raises(RuntimeError, match="Reconcile"):
        agent(req)
    with pytest.raises(ValueError, match="exceeded"):
        agent_with_mock([], tokens=81)(req)
    with pytest.raises(TimeoutError):
        agent_with_mock([])(replace(req, seconds=0))


def test_no_adapter_host_fallback(monkeypatch):
    monkeypatch.delenv("SRB_ISOLATE", raising=False)
    with pytest.raises(ValueError, match="SRB_ISOLATE"):
        exp.grade(agent_with_mock([]), "upgrade", 1, "", None)


@pytest.mark.skipif(os.getenv("SRB_TEST_DOCKER") != "1", reason="opt in to Docker integration")
def test_isolated_mock_submission(monkeypatch, tmp_path):
    # The only accessible input is the submitted file. Verify process,
    # filesystem and network restrictions from inside every service launch.
    marker = tmp_path / "private"
    marker.write_text("host only")
    monkeypatch.setenv("SRB_ISOLATE", "1")
    monkeypatch.setenv("SRB_PRIVATE_CANARY", "host only")
    source = Path("tasks/partial_refunds/reference/app.py").read_text()
    checks = f"""
import os, socket
assert os.getuid() != 0
assert not os.path.exists({str(marker)!r})
assert not os.path.exists({str(exp.ROOT / 'PLAN.md')!r})
assert not os.path.exists('/var/run/docker.sock')
assert 'SRB_PRIVATE_CANARY' not in os.environ
assert set(os.listdir('/sys/class/net')) == {{'lo'}}
assert os.statvfs('/').f_flag & os.ST_RDONLY
"""
    source = source.replace("class Handler(", checks + "\nclass Handler(", 1)
    assert checks in source
    calls = []
    args = SimpleNamespace(tokens=32000, seed=0, full=False, hint=False, repairs=0)
    row, _, _ = exp.grade(agent_with_mock(calls, source=source), "upgrade", 1,
                          Path("service/app.py").read_text(), args)
    assert row["outcome"] == "PASS", row.get("error", row.get("runs"))
    assert row["visible_passed"] and len(row["runs"]) == 2
    assert len(calls) == 2 and row["usage"] == "reported"


def test_protocol_checkout_formats(tmp_path, monkeypatch):
    from scripts import protocol
    monkeypatch.setattr(protocol, "ROOT", tmp_path)
    for name in ("CONTRACT.md", "requirements.txt", "requirements-study.txt", "PAYMENT_PROTOCOL.md"):
        (tmp_path / name).touch()
    source = tmp_path / "service" / "app.py"
    source.parent.mkdir()
    source.write_bytes(b"pass\n")
    expected = protocol.snapshot()
    assert "service/app.py" in expected["files"]
    source.write_bytes(b"pass\r\n")
    assert protocol.snapshot() == expected
    source.write_bytes(b"raise\r\n")
    assert protocol.snapshot() != expected


def test_protocol_drift(monkeypatch):
    from scripts import protocol
    current = protocol.snapshot()
    assert protocol.verify() == current["identity"]
    monkeypatch.setattr(protocol, "snapshot", lambda: dict(current, identity="different"))
    with pytest.raises(ValueError, match="drift"):
        protocol.verify()


def test_three_round_pilot_and_heldout_controls(monkeypatch):
    def fake_runs(path, task, scenario=None, only_seed=None):
        # Only synthetic stub schedules. Do not draw any held-out inputs.
        from harness.faults import Schedule
        return [RunResult(Schedule("stub", ()), only_seed or 1000, [], [], 0)]

    monkeypatch.setattr(exp, "run_suite", fake_runs)
    monkeypatch.setattr(exp, "visible_tests", lambda *_: (1, 0, []))
    args = SimpleNamespace(seed=1, jobs=1, full=False, final_only=False, repairs=0,
                           hint=True, pilot=True, tokens=32000, fixture="mock")
    def mock(request):
        return exp.Reply("pass", 10, 5)

    report = exp.experiment(mock, args)
    assert len(report["rows"]) == 3 and not report["comparisons"]
    args.split = "heldout"
    with pytest.raises(ValueError):
        exp.experiment(mock, args)
    args.full, args.hint, args.pilot = True, False, False
    report = exp.experiment(mock, args)
    assert len(report["baseline"]) == 20 and len(report["baseline_controls"]) == 1
    for row in report["rows"]:
        assert len(row["runs"]) == 40
        assert all(run["reserved"] for run in row["runs"])
        assert all(not run["reserved"] for run in row["controls"])
        assert row["retention"]["total"] == 20
