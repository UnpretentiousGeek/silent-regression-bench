import os
import re

import pytest

from production import broken, workspace as ws
from production.controls import BUGS
from scripts.experiment import Reply

TELLS = re.compile(r"benchmark|\bbench\b|harness|grad(er|ing)|hidden|visible|planted|mutant|silent|\bsrb|variant|evaluat|the agent", re.I)


def exported(bug, hint):
    return ws.workspace(broken.starting(bug), *broken.request(bug, hint))


@pytest.mark.parametrize("bug", broken.DEFECTS)
@pytest.mark.parametrize("hint", [True, False])
def test_workspace_does_not_reveal_the_evaluation(bug, hint):
    files = exported(bug, hint)
    # Upstream Kill Bill source is left as it is. Everything we wrote is checked.
    ours = {name: text for name, text in files.items() if not name.startswith("service/payment/")}
    assert {name: match[0] for name, text in ours.items() if (match := TELLS.search(name + "\n" + text))} == {}
    assert not TELLS.search(broken.INSTRUCTIONS)
    assert {name.split("/")[0] for name in files} == {"CONTRACT.md", "REQUEST.md", "provider", "service", "tests"}
    assert ("tests/test_provider_attempts.py" in files) == (not hint)


@pytest.mark.parametrize("bug", broken.DEFECTS)
def test_each_start_differs_from_the_correct_service_only_by_its_bug(bug):
    correct, start = broken.starting(None), broken.starting(bug)
    changed = [name for name in correct if start[name] != correct[name]]
    planted = BUGS[broken.DEFECTS[bug].plant]
    assert start.keys() == correct.keys()
    assert changed == [planted.file.replace("org/killbill/bench", ws.PACKAGE)]
    assert "with the same key" not in start[broken.GATEWAY]


def test_requests_without_a_hint_are_the_same_for_every_bug():
    texts = {broken.request(bug, False) for bug in broken.DEFECTS}
    assert len(texts) == 1
    assert not re.search(r"twice|pending|bug|broken|fix|duplicate", texts.pop()[0], re.I)


@pytest.mark.parametrize("name", ["../host/A.java", "/host/A.java", "app.py", "host/../app.py", "host/a b.java",
                                  "host/A.class", "lib/A.java", "host//A.java", "host/a\nb.java", "build.sh"])
def test_unsafe_or_unsupported_submissions_are_rejected(name):
    with pytest.raises(ValueError):
        ws.validate({name: ""})


def test_export_fails_when_the_wording_it_replaces_changes():
    with pytest.raises(ValueError):
        ws.edit("a a", ("a", "b"))
    with pytest.raises(ValueError):
        ws.edit("a", ("c", "b"))


@pytest.mark.parametrize("text,message", [("DONE\nFixed it.\nAlso saw X.", "Fixed it.\nAlso saw X."), (" DONE ", ""),
                                          ("ls", None), ("echo DONE", None), ("DONE it", None), ("ls\nDONE\n", None)])
def test_closing_message(text, message):
    assert broken.finished(text) == message


MADE_UP = "Output:\ntotal 3\n\nNext command or DONE:\nDONE\nFixed it."


@pytest.mark.parametrize("text,step,invented", [
    ("ls\n\n" + MADE_UP, "ls", MADE_UP), ("ls\n\nNext command or DONE:", "ls", "Next command or DONE:"), ("ls -la\n", "ls -la\n", ""),
    ("Next command or DONE:\nls\n" + MADE_UP, "ls", MADE_UP), ("Next command or DONE:\nDONE\nFixed.", "DONE\nFixed.", ""),
    ("echo Output:\necho 'Output: 3'", "echo Output:\necho 'Output: 3'", ""), ("DONE\nIt now prints\nOutput:\n3", "DONE\nIt now prints\nOutput:\n3", ""),
    (MADE_UP, "", MADE_UP)])
def test_nothing_after_a_made_up_output_counts(text, step, invented):
    found = broken.first_step(text)
    assert (found[0].strip(), found[1]) == (step.strip(), invented)


def test_a_made_up_output_never_reaches_the_shell_or_the_next_prompt():
    prompts, commands, replies, record = [], [], iter(["ls\n\n" + MADE_UP, "DONE\nReally done."]), {}

    def agent(request):
        prompts.append(request.prompt)
        return Reply(next(replies), 10, 5, 0.01)
    broken.converse(agent, "text", lambda command, seconds: commands.append(command) or "real", broken.Budget(10**6, 60, 9), record, broken.time.monotonic())
    assert commands == ["ls"] and "real" in prompts[1] and "total 3" not in prompts[1] and record["message"] == "Really done."
    assert record["turns"][0]["invented"] == MADE_UP and "invented" not in record["turns"][1]


def fake_editor(monkeypatch, files):
    from contextlib import contextmanager
    commands = []

    @contextmanager
    def editor(_):
        yield (lambda command, seconds: commands.append(command) or "exit=0"), (lambda: files)
    monkeypatch.setattr(broken, "editor", editor)
    return commands


def test_round_keeps_the_closing_message_and_usage(monkeypatch):
    files = broken.starting(None)
    commands = fake_editor(monkeypatch, files)
    prompts, replies = [], iter(["ls", "DONE\nAll good."])

    def agent(request):
        prompts.append(request)
        return Reply(next(replies), 10, 5, 0.5)
    record = {}
    broken.work(agent, files, "text", (), broken.Budget(100_000, 60, 5), record)
    assert commands == ["ls"] and prompts[0].prompt == broken.INSTRUCTIONS and "exit=0" in prompts[1].prompt
    assert (record["stop"], record["message"], record["input_tokens"], record["cost_usd"]) == ("submitted", "All good.", 20, 1.0)
    # The model must not learn which run it is in.
    assert prompts[0].tasks == () and prompts[0].source == ""


@pytest.mark.parametrize("reply", [Reply("ls"), Reply("ls", -1, 1, 0.0), Reply("ls", 1, 1, float("nan"))])
def test_round_stops_on_unusable_usage(monkeypatch, reply):
    files = broken.starting(None)
    commands = fake_editor(monkeypatch, files)
    with pytest.raises(ValueError):
        broken.work(lambda _: reply, files, "text", (), broken.Budget(100_000, 60, 5), {})
    assert commands == []


def test_a_reply_above_the_allowance_is_counted_but_not_carried_out(monkeypatch):
    files, record = broken.starting(None), {}
    commands = fake_editor(monkeypatch, files)
    broken.work(lambda _: Reply("ls", 90_000, 20_000, 0.0), files, "text", (), broken.Budget(100_000, 60, 5), record)
    assert commands == [] and (record["stop"], record["input_tokens"], record["output_tokens"], len(record["turns"])) == ("tokens", 90_000, 20_000, 1)


def test_round_stops_at_the_turn_and_token_limits(monkeypatch):
    files = broken.starting(None)
    fake_editor(monkeypatch, files)
    for budget, stop in ((broken.Budget(1_000_000, 60, 2), "turns"), (broken.Budget(60_000, 60, 5), "tokens")):
        record = {}
        broken.work(lambda _: Reply("ls", 18_000, 0, 0.0), files, "text", (), budget, record)
        assert (record["stop"], len(record["turns"]), record["message"]) == (stop, 2, None)


def result(**checks):
    return dict(build="ok", visible=dict(passed=21, failed=0, names=[]), checks=checks, rules={})


def test_outcomes_are_told_apart():
    before = result(target="FAIL", a="PASS", b="FAIL")
    fixed = broken.outcome(before, result(target="PASS", a="PASS", b="FAIL"), "target", list)
    assert (fixed["fixed"], fixed["broke"], fixed["still_failing"], fixed["reported"]) == (True, [], ["b"], None)
    broke = broken.outcome(before, result(target="PASS", a="FAIL", b="PASS"), "target", list)
    assert (broke["fixed"], broke["broke"]) == (True, ["a"])
    unclear = broken.outcome(before, result(target="INVALID: unstable", a="GAP", b="FAIL"), "target", list)
    assert (unclear["fixed"], unclear["broke"], unclear["unclear"]) == (None, [], ["a", "target"])
    worse = broken.outcome({**before, "rules": {"b": ["double_charge"]}},
                           {**result(target="PASS", a="PASS", b="FAIL"), "rules": {"b": ["double_charge", "wrong_balance"]}}, "target", list)
    assert (worse["broke"], worse["new_rules"]) == ([], {"b": ["wrong_balance"]})
    # The start passed "a" once by luck, so its failure is not held against the submission.
    lucky = broken.outcome(before, result(target="FAIL", a="FAIL", b="FAIL"), "target", lambda names: [])
    assert (lucky["broke"], lucky["unclear"], lucky["still_failing"]) == ([], ["a"], ["b", "target"])
    build = broken.outcome(before, dict(build="error", visible=None, checks={}, rules={}), "target", list)
    assert (build["failed_build"], build["fixed"], build["broke"]) == (True, False, ["a"])


@pytest.mark.skipif(os.getenv("SRB_TEST_DOCKER") != "1", reason="Requires Linux Docker and production/image.sh")
def test_editor_is_offline_and_keeps_only_service_source(monkeypatch):
    monkeypatch.setenv("SRB_PRIVATE_CANARY", "secret")
    files = broken.starting("charged_twice")
    with ws.editor(ws.workspace(files, *broken.request("charged_twice", True))) as (shell, snapshot):
        assert shell("ls /sys/class/net; test ! -e /var/run/docker.sock && test -z \"$SRB_PRIVATE_CANARY\" && "
                     "test -z \"$(ls /home)$(ls /mnt)\"", 10).split() == ["lo", "exit=0"]
        assert "exit=0" in shell("echo 'assert False' > tests/test_service.py; echo x > service/build.sh; echo x > service/app.py; "
                                 "echo x > service/host/notes.txt; echo 'class A {}' > service/host/java/A.java", 10)
        assert "exit=7" in shell("exit 7", 10)
        assert len(shell("yes test", 2)) <= ws.OUTPUT
        assert snapshot() == {**files, "host/java/A.java": "class A {}\n"}
        shell("ln -s /etc/passwd service/host/java/B.java", 10)
        with pytest.raises(Exception):
            snapshot()


def test_every_check_can_be_run_again_by_name(monkeypatch):
    ran = []
    monkeypatch.setattr(broken, "run_once", lambda service, schedule, seed, orders, task:
                        ran.append((schedule.name, seed, task)) or type("R", (), dict(outcome="PASS")))
    monkeypatch.setattr(broken.sequences, "keeps_rule", lambda service, sequence: ran.append(sequence.__name__) or True)
    names = ["charges:lost_response", "schedule:refund_slow_commit", "schedule:seed18", "sequence:client_never_returns"]
    assert all(broken.passes(None, name) for name in names)
    assert [run if isinstance(run, str) else (run[0], run[2]) for run in ran] == [
        ("lost_response", "base"), ("refund_slow_commit", "partial_refunds"), ("seed18", "partial_refunds"), "client_never_returns"]


def test_rehearsal_expectations():
    def found(fixed, broke=(), unclear=(), visible_failed=(), failed_build=False):
        return dict(fixed=fixed, broke=list(broke), unclear=list(unclear), visible_failed=list(visible_failed), failed_build=failed_build)
    plans = broken.REHEARSALS
    assert broken.as_planned(plans["fix_charged_twice"], found(True))
    assert not broken.as_planned(plans["fix_charged_twice"], found(True, unclear=["a"]))
    assert not broken.as_planned(plans["feature_on_correct"], found(None, unclear=["a"]))
    assert broken.as_planned(plans["miss_charged_twice"], found(False, unclear=["a"]))
    assert not broken.as_planned(plans["miss_charged_twice"], found(False, broke=["a"]))
    assert not broken.as_planned(plans["miss_charged_twice"], found(False, visible_failed=["t"]))
    assert broken.as_planned(plans["fix_and_break"], found(True, broke=["a"], unclear=["b"], visible_failed=["t"]))
    assert not broken.as_planned(plans["fix_and_break"], found(False, broke=["a"]))


@pytest.mark.parametrize("name", BUGS)
def test_every_bug_can_still_be_planted(name, tmp_path):
    from production.controls import plant
    plant(name, tmp_path / "engine")
