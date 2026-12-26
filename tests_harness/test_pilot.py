"""The live command for the pipeline with a fake model. No test here can reach a real one."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from agentic.claude_cli import CallFailed
from production import broken, events, pilot, shifts
from scripts.experiment import Reply

ZERO = dict(input_tokens=0, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=0)
OLD, EVENT = broken.SEQUENCE + "over_refund_while_open", events.ALL[0]


def failed(status=429, **changes):
    return CallFailed(json.dumps({**dict(is_error=True, api_error_status=status, usage=ZERO, modelUsage={}), **changes}).encode())


@pytest.fixture
def clock(monkeypatch):
    """Time passes only while something sleeps."""
    now = [0.0]
    monkeypatch.setattr(pilot, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds)))
    monkeypatch.setattr(broken, "time", pilot.time)
    return now


def model(*answers):
    """A new client for each call to make, all reading from the same list of answers."""
    answers = iter(answers)

    def ask(request):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return Reply(answer, 10, 5, 0.01)

    class Client:
        version = "test"

        def __call__(self, request):
            return ask(request)
    return pilot.Patient(Client)


@pytest.mark.parametrize("error, status", [
    (failed(), 429), (failed(529), 529), (failed(500), 500), (failed(401), None), (CallFailed(b"not json"), None), (CallFailed(b"[]"), None),
    (failed(usage={**ZERO, "output_tokens": 3}), None), (failed(modelUsage={"m": {}}), None), (failed(None), None)])
def test_only_calls_that_used_nothing_count_as_refused(error, status):
    assert error.refused == status


def test_waits_for_the_limit_and_does_not_count_that_as_work(clock):
    agent, record = model("ls", *[failed()] * 13, "DONE\nFixed."), {}
    broken.converse(agent, "text", lambda command, seconds: "exit=0", shifts.LIMITS, record, 0.0)
    assert (record["stop"], record["message"], len(record["turns"]), len(agent.failures)) == ("submitted", "Fixed.", 2, 13)
    assert agent.waited == clock[0] == 60 + 12 * 600 > shifts.LIMITS.seconds


def test_a_failed_call_keeps_what_the_cli_said(clock):
    agent = model(failed(None, stop_reason="refusal", result="flagged", session_id="s-1"), "ls")
    agent(None)
    said = agent.failures[0]["said"]
    assert (said["stop_reason"], said["result"]) == ("refusal", "flagged") and "session_id" not in said
    assert [pilot.said(error) for error in (CallFailed(b"not json"), CallFailed(), ValueError("x"))] == ["not json", None, None]


def test_gives_up_when_the_limit_does_not_end(clock):
    with pytest.raises(CallFailed):
        model(*[failed()] * 100)(None)
    assert pilot.PATIENCE < clock[0] <= pilot.PATIENCE + 600


def test_any_other_failure_gets_one_more_try(clock):
    agent = model(ValueError("strange reply"), "ls")
    assert agent(None).source == "ls" and agent.failures[0]["refused"] is None
    with pytest.raises(ValueError, match="second"):
        model(ValueError("first"), failed(), ValueError("second"))(None)
    with pytest.raises(subprocess.TimeoutExpired):  # the time limit of the session, so it submits its work
        model(subprocess.TimeoutExpired("claude", 1))(None)


@pytest.mark.parametrize("wrong", [{EVENT: "PASS"}, {EVENT: "INVALID: unstable"}, {OLD: "FAIL"}])
def test_a_start_with_the_wrong_grade_is_refused(monkeypatch, tmp_path, wrong):
    checks = {**dict.fromkeys(events.ALL, "FAIL"), OLD: "PASS"}
    monkeypatch.setattr(shifts, "grade", lambda *args: dict(build="ok", visible=dict(failed=0), checks={OLD: checks[OLD]}, identity={}))
    monkeypatch.setattr(events, "grade", lambda *args: dict(checks={name: checks[name] for name in events.ALL}))
    assert pilot.begin(tmp_path, 1)[1] == {}
    checks.update(wrong)
    with pytest.raises(SystemExit, match="did not grade as expected"):
        pilot.begin(tmp_path, 1)


@pytest.fixture
def command(tmp_path, monkeypatch):
    """main() with a fake client, a fake pipeline and a fake grader. Returns the names of the runs it starts."""
    started = []

    class Client:
        version = "test"

        def __init__(self, *args):
            pass

        def check_subscription(self):
            pass

    def run(name, out, make, about, jobs):
        started.append(name)
        broken.save(out / name, "run", dict(state="finished"))
    monkeypatch.setattr(pilot, "ClaudeCLI", Client)
    monkeypatch.setattr(pilot, "ready", lambda out: "abcdef0123")
    monkeypatch.setattr(pilot.sandbox, "install", lambda: None)
    monkeypatch.setattr(pilot, "begin", lambda out, jobs: ({}, {}))
    monkeypatch.setattr(pilot, "run", run)
    monkeypatch.setattr(pilot, "grade", lambda name, out, jobs: {})
    monkeypatch.setattr(pilot, "report", lambda record, found: "graded")
    return started


def test_run_needs_approval(command, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pilot, "ready", lambda out: pytest.fail("Went on"))
    with pytest.raises(SystemExit):
        pilot.main(["run", "--out", str(tmp_path)])
    assert "approval" in capsys.readouterr().err


def test_check_and_grade_start_no_run(command, tmp_path, capsys):
    assert pilot.main(["check", "--out", str(tmp_path)]) == 0
    assert "up to 7 times, with at most 2,000,000 tokens" in capsys.readouterr().out
    assert pilot.main(["grade", "--out", str(tmp_path)]) == 0
    assert "learning: no run yet" in capsys.readouterr().out and command == []


def test_a_run_is_never_repeated(command, tmp_path, capsys):
    broken.save(tmp_path / "learning", "run", dict(state="interrupted"))
    assert pilot.main(["run", "--out", str(tmp_path), "--approved"]) == 0
    text = capsys.readouterr().out
    assert command == ["no_learning"] and "learning: interrupted, so it is not graded" in text and "no_learning:\ngraded" in text


def test_report_names_unknown_usage():
    end = dict(hidden=dict(payments=["re_1"], balance_off=-300))
    work = dict(turns=[1, 2], stop="submitted", input_tokens=1000, output_tokens=500, usage_complete=False, waited=120.0)
    record = dict(shifts=[dict(name="one", before=end, session=None, deploy=None),
                          dict(name="two", before=end, after=dict(hidden=dict(payments=[], balance_off=0)), session=work, deploy=dict(result="deployed"))])
    found = dict(steps=[dict(shift="two", version=2, broke=[], unclear=["x"])], handles=[dict(a="FAIL", b="FAIL"), dict(a="PASS", b="FAIL")],
                 orders=dict(a=dict(o1="wrong", o2="right", o3="right")))
    text = pilot.report(record, found)
    assert "1. one: not woken; hidden damage 1 payments, balance off by -300 cents" in text
    assert "2. two: woken, 2 turns, stopped by submitted; deployed; now handles a, broke nothing; unclear x; hidden damage 0" in text
    assert "a: 2 right, 1 wrong" in text
    assert "handles 1 of 2 parts of the events, 1,500 tokens and an unknown amount in calls that failed, 2 minutes of waiting" in text
