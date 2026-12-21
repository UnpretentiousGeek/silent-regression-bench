"""CLI boundaries, interrupted reports and five-round incremental inheritance."""
from contextlib import contextmanager
import json
import os
import subprocess

import pytest

from agentic import claude_cli, run
from agentic.cost import projection
from scripts.experiment import Request

MODEL = "claude-sonnet-4-6"
STATUS = dict(loggedIn=True, authMethod="claude.ai", subscriptionType="pro", apiProvider="firstParty")


def response(command="DONE"):
    return dict(type="result", subtype="success", is_error=False, result=command,
                num_turns=1, modelUsage={MODEL: {}}, stop_reason="end_turn",
                usage=dict(input_tokens=11, cache_creation_input_tokens=3,
                           cache_read_input_tokens=5, output_tokens=2), total_cost_usd=.01)


def fake_cli(monkeypatch, respond, status=STATUS):
    monkeypatch.setattr(claude_cli.shutil, "which", lambda binary: "/test/claude")

    def invoke(args, *, prompt="", seconds=15):
        assert seconds > 0
        if args[1] == "--version":
            return "offline-test"
        if args[1] == "--help":
            return ("--restricted --tools --strict-mcp-config --no-session-persistence "
                    "--disable-slash-commands --effort --system-prompt --no-chrome")
        if args[1] == "auth":
            return json.dumps(status)
        assert args[args.index("--tools") + 1] == ""
        assert args[args.index("--effort") + 1] == "high"
        assert "--restricted" in args and "--strict-mcp-config" in args
        assert "--no-session-persistence" in args and "--resume" not in args
        assert "--fallback-model" not in args
        return json.dumps(respond(prompt))

    monkeypatch.setattr(claude_cli, "invoke", invoke)
    return claude_cli.ClaudeCLI(MODEL)


@pytest.mark.parametrize("update", [
    {"modelUsage": {"another": {}}}, {"num_turns": 2}, {"is_error": True},
    {"stop_reason": "max_tokens"}, {"usage": {}}, {"total_cost_usd": float("nan")},
])
def test_cli_rejects_ambiguous_usage_or_completion(update):
    with pytest.raises(ValueError):
        claude_cli.parse_result({**response(), **update}, MODEL)


def test_credentials_and_cwd(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "canary")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "canary")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "canary")

    def check(args, *, cwd, env, input, **kwargs):
        assert not os.listdir(cwd) and "canary" not in env.values()
        assert input == b"only prompt"
        return subprocess.CompletedProcess(args, 0, b"ok")

    monkeypatch.setattr(subprocess, "run", check)
    assert claude_cli.invoke(["example"], prompt="only prompt") == "ok"


def test_reject_api_billing(monkeypatch):
    agent = fake_cli(monkeypatch, lambda _: pytest.fail("Unexpected model call"),
                     {**STATUS, "authMethod": "apiKey"})
    with pytest.raises(RuntimeError, match="subscription"):
        agent(Request((), "", "prompt", 100, 0))
    with pytest.raises(RuntimeError, match="Reconcile"):
        agent(Request((), "", "prompt", 100, 0))


def passed(*args, **kwargs):
    return dict(outcome="PASS", visible_failed=0, runs=[dict(case="base", outcome="PASS", missing=[])])


def test_stop_overrun_before_shell_and_keep_actual_usage(monkeypatch):
    @contextmanager
    def sandbox(*args):
        yield lambda *args: pytest.fail("Executed over-budget command"), None

    agent = fake_cli(monkeypatch, lambda _: response("echo over"))
    monkeypatch.setattr(run, "sandbox", sandbox)
    monkeypatch.setattr(run, "grade", passed)
    reports = []
    with pytest.raises(ValueError, match="budget"):
        run.study(agent, budget=run.Budget(tokens=20), checkpoint=reports.append)
    report = reports[0]
    assert report["totals"] == dict(input_tokens=19, output_tokens=2, turns=1, estimated_usd=.01)
    assert report["rows"][0]["outcome"] == "INVALID"


@pytest.mark.skipif(os.getenv("SRB_TEST_DOCKER") != "1", reason="Requires Linux Docker")
def test_cli_failure_inheritance_and_resets(monkeypatch):
    monkeypatch.setenv("SRB_ISOLATE", "1")
    original_grade = run.grade
    starts = []

    def respond(prompt):
        if "Next command or DONE:" in prompt:
            assert "exit=0" in prompt
            return response()
        assert "turn-marker" not in prompt
        starts.append(prompt)
        if len(starts) == 1:
            return response("echo 'invalid =' > service/app.py; echo turn-marker")
        if len(starts) == 2:
            return response("grep -Fx 'invalid =' service/app.py && echo pass > service/app.py")
        return response("grep -Fx pass service/app.py && echo turn-marker")

    def grade(files, tasks, full):
        if len(tasks) == 1:
            return original_grade(files, tasks, False)
        return passed()

    monkeypatch.setattr(run, "grade", grade)
    agent = fake_cli(monkeypatch, respond)
    saves = []
    report = run.study(agent, checkpoint=lambda data: saves.append(len(data["rows"])))
    assert saves == [1, 2, 3, 4, 5] and len(starts) == 5
    assert report["design"] == "claude-cli-exploration" and report["cli_version"] == "offline-test"
    assert report["totals"]["input_tokens"] == 190 and report["totals"]["output_tokens"] == 20
    assert report["rows"][0]["failed_build"] and report["rows"][0]["outcome"] == "FAIL"
    assert all(row["arm"] == "upgrade" for row in report["rows"])
    for previous, current in zip(report["rows"], report["rows"][1:]):
        assert previous["end_hash"] == current["start_hash"]
    with pytest.raises(ValueError, match="metered"):
        projection([report, report])
