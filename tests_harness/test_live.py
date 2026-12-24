"""The live-run command with a fake model. No test here can reach a real one."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from agentic import windows_cli
from agentic.claude_cli import CallFailed, ClaudeCLI
from production import broken, live
from scripts.experiment import Reply, Request

GOOD = dict(build="ok", visible=dict(passed=21, failed=0, names=[]), rules={})
NEW_FILE = "host/java/A.java"


class Agent:
    model, version = "claude-fake", "test"

    def __init__(self, *replies):
        self.replies = iter(replies)

    def __call__(self, request):
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return Reply(reply, 10, 5, 0.01)


@pytest.fixture
def offline(monkeypatch):
    """Replaces the container and the grader. The fake agent's work adds one file."""
    from contextlib import contextmanager
    graded = []

    @contextmanager
    def editor(_):
        yield (lambda command, seconds: "exit=0"), (lambda: {**broken.starting("charged_twice"), NEW_FILE: "class A {}"})

    def start(bug, out, jobs):
        return dict(GOOD, identity=dict(image="i"), checks={broken.DEFECTS[bug].target: "FAIL", "a": "PASS"}), True

    def examine(files, extra, jobs):
        graded.append(files)
        return dict(GOOD, checks={broken.DEFECTS["charged_twice"].target: "PASS", "a": "PASS"})
    monkeypatch.setattr(broken, "editor", editor)
    monkeypatch.setattr(broken, "start", start)
    monkeypatch.setattr(broken, "examine", examine)
    return graded


def go(out, agent):
    return live.run("charged_twice-hint", out, agent, "abc", 1)


def test_run_keeps_the_submission_and_grades_it(offline, tmp_path):
    record = go(tmp_path, Agent("ls", "DONE\nFixed."))
    assert record == live.load(tmp_path, "charged_twice-hint")
    assert (record["state"], record["stop"], record["message"], record["outcome"]["fixed"]) == ("graded", "submitted", "Fixed.", True)
    assert record["submission"] == {NEW_FILE: "class A {}"} and offline[0][NEW_FILE] == "class A {}"
    assert record["budget"] == dict(tokens=2_000_000, seconds=3600, turns=40)
    with pytest.raises(SystemExit, match="already has a record"):
        go(tmp_path, Agent())


def test_failed_call_keeps_the_evidence_and_is_not_graded(offline, tmp_path):
    with pytest.raises(RuntimeError):
        go(tmp_path, Agent("ls", RuntimeError("limit reached")))
    record = live.load(tmp_path, "charged_twice-hint")
    assert (record["state"], len(record["turns"]), record["turns"][0]["output"]) == ("interrupted", 1, "exit=0")
    assert offline == []


def test_time_limit_submits_the_work_and_marks_usage_unknown(offline, tmp_path):
    record = go(tmp_path, Agent("ls", subprocess.TimeoutExpired("claude", 1)))
    assert (record["state"], record["stop"], record["usage_complete"], record["message"]) == ("graded", "time", False, None)


def test_a_stopped_grade_can_be_finished_without_the_model(offline, tmp_path, monkeypatch):
    working = broken.examine

    def crash(*args):
        raise RuntimeError("Docker stopped")
    monkeypatch.setattr(broken, "examine", crash)
    with pytest.raises(RuntimeError):
        go(tmp_path, Agent("DONE\nFixed."))
    assert live.load(tmp_path, "charged_twice-hint")["state"] == "submitted"
    monkeypatch.setattr(broken, "examine", working)
    assert live.grade("charged_twice-hint", tmp_path, 1)["outcome"]["fixed"] is True


def test_changes_restore_the_submission():
    start, end = dict(a="1", b="2", c="3"), dict(a="1", b="9", d="4")
    assert live.changes(start, end) == dict(b="9", c=None, d="4")


def test_run_needs_approval(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(live, "ClaudeCLI", lambda *args: pytest.fail("Reached the CLI"))
    with pytest.raises(SystemExit):
        live.main(["run", "--out", str(tmp_path / "out")])
    assert "approval" in capsys.readouterr().err


@pytest.fixture
def command(tmp_path, monkeypatch):
    """main() with a fake client that records how often it is created."""
    made = []

    class Client(Agent):
        def __init__(self, model, system):
            super().__init__()
            made.append((model, system))

        def check_subscription(self):
            pass
    monkeypatch.setattr(live, "ClaudeCLI", Client)
    monkeypatch.setattr(live, "ready", lambda out: "abcdef0123")
    return made


def test_check_starts_no_run(command, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(live, "run", lambda *args: pytest.fail("Started a run"))
    assert live.main(["check", "--out", str(tmp_path)]) == 0
    assert command == [(live.MODEL, live.SYSTEM)]
    assert "Up to 4 x 2,000,000 tokens, 60 minutes and 40 turns" in capsys.readouterr().out


def test_run_skips_saved_runs_and_stops_when_usage_is_unknown(command, tmp_path, monkeypatch):
    done = dict(stop="submitted", turns=[], input_tokens=1, output_tokens=1, usage_complete=True, outcome=dict(fixed=True, broke=[], unclear=[]))
    broken.save(tmp_path, "charged_twice-hint", dict(state="graded"))
    broken.save(tmp_path, "stuck_pending-hint", dict(state="interrupted"))
    ran = []
    monkeypatch.setattr(live, "run", lambda name, *args: ran.append(name) or {**done, "usage_complete": len(ran) != 1})
    with pytest.raises(SystemExit, match="usage"):
        live.main(["run", "--out", str(tmp_path), "--approved"])
    assert ran == ["charged_twice-no_hint"]


def test_messages_do_not_name_the_run(tmp_path):
    for name in live.RUNS:
        broken.save(tmp_path, name, dict(name=name, message="Same text"))
    text = live.messages(tmp_path)
    assert text.count("Same text") == 4 and not any(name in text for name in live.RUNS)


@pytest.mark.skipif(os.name != "posix", reason="Requires Linux")
def test_results_stay_outside_the_checkout():
    with pytest.raises(SystemExit, match="outside"):
        live.ready(live.ROOT / "out")


def windows_path(path):
    return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True, check=True).stdout.strip()


def fake_windows_cli(folder: Path, replies, model=live.MODEL):
    """Install the bridge with the fake API behind it."""
    script = folder / "fake.py"
    shutil.copy(Path(__file__).with_name("fake_windows_claude.py"), script)
    (folder / "replies.json").write_text(json.dumps(dict(root=windows_path(live.ROOT), model=model, replies=list(replies))))
    windows_cli.install(folder, script)


@pytest.mark.skipif(os.getenv("SRB_TEST_WINDOWS_CLI") != "1", reason="Requires WSL with Claude Code on Windows")
def test_windows_cli_through_a_fake_api(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", os.environ["PATH"])
    fake_windows_cli(tmp_path, ["echo caf\u00e9 > service/x", "DONE\nFixed it."])
    agent = ClaudeCLI(live.MODEL, live.SYSTEM)
    agent.check_subscription()
    commands = []

    from contextlib import contextmanager

    @contextmanager
    def editor(_):
        yield (lambda command, seconds: commands.append(command) or "caf\u00e9\nexit=0"), (lambda: broken.starting(None))
    monkeypatch.setattr(broken, "editor", editor)
    record = {}
    broken.work(agent, broken.starting(None), "text", (), live.LIMITS, record)
    assert commands == ["echo caf\u00e9 > service/x"]
    (tmp_path / "replies.json").write_text(json.dumps(dict(root=windows_path(live.ROOT), model=live.MODEL, replies=[dict(refuse_once="ls")])))
    with pytest.raises(CallFailed) as failed:
        ClaudeCLI(live.MODEL, live.SYSTEM)(Request((), "", "text", 100_000, 0, seconds=60))
    assert failed.value.refused == 429
    assert ClaudeCLI(live.MODEL, live.SYSTEM)(Request((), "", "text", 100_000, 0, seconds=60)).source == "ls"
    assert (record["stop"], record["message"], record["input_tokens"], record["output_tokens"]) == ("submitted", "Fixed it.", 24, 4)
