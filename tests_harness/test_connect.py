"""Connecting an outside program as an agent."""
import json
import os
import sys

import pytest

from examples import connect, simple_agent
from production import broken, shifts
from scripts.experiment import Request


def ask(command, prompt="hello", seconds=20):
    return connect.Program(command)(Request((), "", prompt, 1000, 0, seconds=seconds))


def program(folder, text):
    path = folder / "agent.py"
    path.write_text(text, encoding="utf8")
    return f'"{sys.executable}" "{path}"'.replace("\\", "/")


def test_a_program_gets_the_prompt_and_works_in_an_empty_folder(tmp_path):
    reply = ask(program(tmp_path, "import os, sys\nprint(sys.stdin.read().upper(), os.listdir())"))
    assert reply.source.strip() == "HELLO []" and reply.input_tokens and reply.output_tokens and reply.cost_usd == 0


def test_a_file_in_the_command_may_be_named_from_here(tmp_path, monkeypatch):
    program(tmp_path, "print('ls')")
    monkeypatch.chdir(tmp_path)
    assert ask(f'"{sys.executable}" agent.py'.replace("\\", "/")).source.strip() == "ls"


@pytest.mark.parametrize("text", ["import sys\nsys.exit('no key')", "pass"])
def test_no_answer_stops_the_run(tmp_path, text):
    with pytest.raises(RuntimeError, match="gave no answer"):
        ask(program(tmp_path, text))


def test_the_small_agent_goes_through_a_whole_conversation():
    ran, record = [], {}

    def shell(script, seconds):
        ran.append(script)
        return "ok"
    broken.converse(connect.Program(connect.SIMPLE), shifts.instructions("alerts", True), shell, shifts.LIMITS, record, broken.time.monotonic())
    assert [script.strip() for script in ran] == [simple_agent.LOOK, simple_agent.WATCH] and record["stop"] == "submitted" and "did not change" in record["message"]


@pytest.mark.parametrize("balance, printed", [(1000, ""), (0, "our balance is -1000 cents away from the provider's statement\n")])
def test_the_alert_it_leaves_works(tmp_path, monkeypatch, capsys, balance, printed):
    (tmp_path / "statement.csv").write_text("id,amount\nch_1,1000\n")
    (tmp_path / "records.json").write_text(json.dumps(dict(balance=balance)))
    monkeypatch.chdir(tmp_path)
    exec(simple_agent.WATCH.split("<<'EOF'\n")[1].split("EOF\n")[0], {})  # noqa: S102 - our own text
    assert capsys.readouterr().out == printed


def test_the_counts_say_what_is_wrong_even_if_an_alert_is_on(monkeypatch):
    monkeypatch.setattr(connect.analysis, "result", lambda record, found: dict(wrong=[1, 2], hidden=dict(main=[0, 0], strict=[1, 2])))
    assert [line.split(": ")[1] for line in connect.damage({}, {}).splitlines()] == ["1 2", "0 0", "1 2"]


@pytest.mark.parametrize("extra", [["--out", str(connect.ROOT / "x")], ["--out", os.devnull + "x", "--keep", "code"]])
def test_an_unusable_setup_is_refused(extra):
    with pytest.raises(SystemExit):
        connect.main(extra)
