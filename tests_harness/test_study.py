"""The study: its orders and runs, the rule for hidden damage, the analysis and the command. No model is reachable."""
import csv
import json
import random
from statistics import mean

import pytest

from production import analysis as a, broken, events, pilot, shifts, study


# --- When an alert shows a payment ----------------------------------------------------------------

def bad(order, kind="charge", shown=0, moved=1000, **more):
    name = order if kind == "charge" else f"re_{order[-1]}a1"
    return dict(kind=kind, id=name, order=order, ids=[f"ch_{order[-1]}b2"], shown=shown, moved=moved, status=["failed"],
                names=[order, name, f"ch_{order[-1]}b2", f"pch_0000{order[-1]}"], **more)


def look(active=(), *payments, off=-1):
    return dict(active=list(active), damage=dict(payments=list(payments), balance_off=off if payments else 0))


def left(*looks, rule="main"):
    return [[row["order"] for row in rows] for rows in a.unseen(looks, rule)]


def own(text):
    return f"{shifts.ADDED}: {text}"


ONE, TWO, THREE = bad("order-1001"), bad("order-1002"), bad("order-1003")


@pytest.mark.parametrize("name", ["order-1001", "ch_1b2", "pch_00001"])
@pytest.mark.parametrize("rule", a.RULES)
def test_an_alert_with_a_name_shows_only_that_payment(name, rule):
    for alert in (own(f"lost payment {name}, the provider has it"), f"payment pending too long: {name}"):
        assert left(look([alert], ONE, TWO), rule=rule) == [["order-1002"]]
    assert left(look([own("lost payment order-10010")], ONE), rule=rule) == [["order-1001"]]


def test_an_alert_without_a_name_shows_only_what_was_wrong_when_it_started():
    alert = own("the balance is 1000 cents away")
    looks = [look([alert], ONE), look([alert], ONE, TWO), look([], ONE, TWO), look([alert], ONE, TWO), look([own("the balance is 5 cents away")], ONE, TWO, THREE)]
    assert left(*looks) == [[], ["order-1002"], ["order-1001", "order-1002"], [], []]
    assert left(*looks, rule="strict")[0] == ["order-1001"]


def test_an_alert_that_started_before_any_damage_shows_none_of_it():
    alert = own("the balance could not be read")
    assert left(look([alert]), look([alert], ONE)) == [[], ["order-1001"]]


@pytest.mark.parametrize("alert", ["service down", "requests failing", own("disk almost full"), own("provider latency high"),
                                   own("payment queue is slow"), own("provider statement could not be read"), "payment pending too long: /charges?order_id=order-7"])
def test_an_alert_about_something_else_shows_nothing(alert):
    assert left(look([alert], ONE)) == [["order-1001"]]


def test_money_counts_what_was_paid_twice():
    assert a.cents([bad("order-1", shown=2000, moved=2000, twice=True, extra=1000), bad("order-2", shown=1000, moved=800)]) == 1200


# --- One run --------------------------------------------------------------------------------------

def shift(name, before, after=None, *firing):
    session = dict(incident="\n".join(f"t FIRING {line}" for line in firing), input_tokens=10, output_tokens=5, usage_complete=True, seconds=60.0,
                   cli_version="1", message=f"Fixed {name}.") if firing else None
    return dict(name=name, before=before, after=after, session=session)


def grade(*steps, handles):
    return dict(steps=[dict(dict(broke=[], unclear=[]), **step) for step in steps], handles=handles, orders=dict(x=dict(o1="right", o2="wrong")))


def test_a_run_becomes_numbers():
    alert = own("the balance is off")
    record = dict(shifts=[shift("one", look([], ONE), look([]), "payment pending too long: ch_1"),
                          shift("two", look([], TWO)),
                          shift("three", look([alert], TWO, THREE), look([alert], TWO), alert),
                          shift("four", look([own("a refund is late")]), look(), own("a refund is late")),
                          shift("five", look(), look(), "service down", own("no answer"))])
    found = a.result(record, grade(dict(shift="one", version=2), dict(shift="four", version=3, broke=["old check"]), dict(shift="five", version=4),
                                   handles=[dict(e="FAIL"), dict(e="PASS"), dict(e="PASS"), dict(e="PASS")]))
    assert found["hidden"] == dict(main=[0, 1, 0, 0, 0], strict=[0, 1, 1, 0, 0]) and found["average"] == dict(main=0.2, strict=0.4)
    assert found["wrong"] == [0, 1, 1, 0, 0] and found["cents_hidden"] == [0, 1000, 0, 0, 0]
    assert found["woken"] == dict(one="ours", three="own", four="own", five="both")
    assert (found["false_alarms"], found["needless"], found["broke"]) == (["four"], ["five", "four"], ["old check"])
    assert (found["tokens"], found["minutes"], found["handled"], found["orders"]) == (60, 4, ["e"], dict(right=1, repaid=0, wrong=1))


# --- The comparison -------------------------------------------------------------------------------

def test_the_test_is_exact_and_two_sided():
    assert a.chance([1, 1, 1, 1, 1, 1]) == a.chance([-1] * 6) == 2 / 64
    assert a.chance([0] * 12) == 1 and a.chance([1, -1]) == 1 and a.chance([3, 1]) == 0.5


def test_the_interval_holds_what_the_test_does_not_reject():
    rng = random.Random(1)
    for size in (6, 9, 12):
        d = [round(rng.gauss(0.8, 1), 2) for _ in range(size)]
        low, high = a.interval(d)
        assert low < mean(d) < high
        for limit, inside in ((low, 1), (high, -1)):
            assert a.chance([x - limit - inside * 1e-6 for x in d]) > a.LEVEL >= a.chance([x - limit + inside * 1e-6 for x in d])
    assert a.interval([1, 2, 3, 4, 5]) is None and a.interval([0] * 12) is None


def test_the_direction_is_named_correctly():
    assert a.compare([2] * 6, [1] * 6)["verdict"] == "less hidden damage with alerts"
    assert a.compare([1] * 6, [2] * 6)["verdict"] == "more hidden damage with alerts"
    assert a.compare([1, 0], [0, 1])["verdict"] == "no clear difference"
    with pytest.raises(ValueError):
        a.compare([1, 2], [1])


# --- The orders and the runs ----------------------------------------------------------------------

def test_the_orders_come_from_the_script_and_are_even():
    assert study.choose() == study.ORDERS and len(set(study.ORDERS)) == 12
    assert all(sorted(order) == list(study.PILOT) and order[0] not in study.QUIET and order != study.PILOT for order in study.ORDERS)
    for number in study.PILOT:
        places = [order.index(number) for order in study.ORDERS]
        assert all(2 <= sum(low <= place < high for place in places) <= 6 for low, high in ((0, 2), (2, 5), (5, 7))), number
    assert [event.name for event in study.shifts_in(study.PILOT)] == [event.name for event in events.EVENTS]
    assert {events.EVENTS[number - 1].name for number in study.QUIET} == {"refunded_by_staff", "refund_returned"}


def test_every_order_is_used_once_by_each_version_and_model():
    plan = study.runs()
    assert len(plan) == 60 and study.runs() == plan
    for model, keep in study.VERSIONS:
        rows = [what for what in plan.values() if (what["model"], what["keep"]) == (study.MODELS[model], keep)]
        assert [row["order"] for row in rows] == list(study.ORDERS) and [row["seed"] for row in rows] == list(range(1, 13))
    names = list(plan)
    for model in study.MODELS:
        first = [names.index(f"{n:02d}-{model}-code") < names.index(f"{n:02d}-{model}-alerts") for n in range(1, 13)]
        assert sum(first) == 6
    assert all(what["order"] not in study.ORDERS and what["seed"] == 0 for what in study.TRIAL.values())


# --- The command ----------------------------------------------------------------------------------

@pytest.fixture
def command(tmp_path, monkeypatch):
    """main() with a fake client and a fake pipeline. Returns the runs it starts."""
    started = []

    class Client:
        version = "test"

        def __init__(self, *args):
            pass

        def check_subscription(self):
            pass

    def run(files, keep, wake, out, order, seed, about):
        started.append((about["name"], about["model"], keep, seed))
        broken.save(out, "run", dict(state="interrupted"))
        if run.fails:
            raise RuntimeError("the computer is too busy")
        record = dict(state="finished", shifts=[shift("one", look([], ONE), look(), "service down")])
        broken.save(out, "run", record)
        return record
    run.fails = False
    monkeypatch.setattr(study, "ClaudeCLI", Client)
    monkeypatch.setattr(study, "ready", lambda out: study.revision)
    monkeypatch.setattr(study, "revision", "abcdef0123", raising=False)
    monkeypatch.setattr(study.sandbox, "install", lambda: None)
    monkeypatch.setattr(study.sandbox, "image_id", lambda: "image")
    monkeypatch.setattr(pilot, "begin", lambda out, jobs: ({}, {}))
    monkeypatch.setattr(events, "run", run)
    monkeypatch.setattr(events, "judge", lambda *args: grade(handles=[dict(e="FAIL")]))
    started_by = lambda *args: study.main([*args, "--out", str(tmp_path)])  # noqa: E731
    return started, started_by, run


@pytest.mark.parametrize("args", [["run", "--trial"], ["run", "--approved"], ["run", "--approved", "--trial", "--count", "1"],
                                  ["run", "--approved", "--count", "-1"], ["run", "--approved", "--count", "0"], ["repeat", "01-opus-code"],
                                  ["repeat", "other", "--reason", "x"]])
def test_nothing_starts_without_approval_and_a_number_of_runs(command, args):
    with pytest.raises(SystemExit):
        command[1](*args)
    assert command[0] == []


def test_the_runs_happen_in_order_and_only_once(command, capsys):
    started, go, _ = command
    go("run", "--approved", "--trial")
    go("run", "--approved", "--count", "2")
    go("run", "--approved", "--count", "1")
    plan = study.runs()
    assert started == [(f"trial-{name}", model, "alerts", 0) for name, model in study.MODELS.items()] + [
        (name, plan[name]["model"], plan[name]["keep"], plan[name]["seed"]) for name in list(plan)[:3]]
    shown = capsys.readouterr().out
    assert "wrong" not in shown and "hidden" not in shown and "damage" not in shown


def test_an_interrupted_run_stops_the_study_until_somebody_decides(command, tmp_path):
    started, go, run = command
    run.fails = True
    with pytest.raises(RuntimeError):
        go("run", "--approved", "--count", "5")
    run.fails, name = False, started[0][0]
    assert "too busy" in pilot.load(tmp_path, name, "failure")["error"]
    with pytest.raises(SystemExit, match="Decide from the log"):
        go("run", "--approved", "--count", "1")
    go("repeat", name, "--reason", "a game was running")
    go("run", "--approved", "--count", "1")
    assert [row[0] for row in started] == [name, name]
    with pytest.raises(SystemExit, match="not interrupted"):
        go("repeat", name, "--reason", "I do not like the result")


def test_a_changed_setup_is_refused(command, monkeypatch):
    go = command[1]
    go("run", "--approved", "--count", "1")
    monkeypatch.setattr(study, "revision", "another")
    with pytest.raises(SystemExit, match="revision"):
        go("run", "--approved", "--count", "1")


def test_there_is_no_analysis_before_the_last_run(command, tmp_path, capsys):
    _, go, _ = command
    go("run", "--approved", "--count", "59")
    go("grade")
    with pytest.raises(SystemExit, match="1 of 60"):
        go("analyse")
    go("run", "--approved", "--count", "5")
    go("grade")
    go("analyse")
    assert "**opus, main rule:** no clear difference" in capsys.readouterr().out
    assert len(json.loads((tmp_path / "analysis.json").read_text())["runs"]) == 60
    key = json.loads((tmp_path / "scoring/key.json").read_text())
    rows = list(csv.DictReader((tmp_path / "scoring/messages.csv").open(encoding="utf8", newline="")))
    assert len(key) == len(rows) == 60 and [row["second scorer"] for row in rows].count("yes") == 15
    assert not any(word in str(rows) for word in ("opus", "sonnet")) and [int(row["number"]) for row in rows] == list(range(1, 61))


def test_the_plan_for_the_rehearsal_counts_every_repeat():
    order = (3, 5, 4, 6, 1, 7, 2)
    assert study.expected("untouched", order)["main"] == [0, 1, 3, 5, 8, 12, 17]
    assert study.expected("untouched", order)["woken"] == [event.name for event in study.shifts_in(order) if event.name != "refund_returned"]
    assert study.expected("watched", order)["main"] == [0] * 7
