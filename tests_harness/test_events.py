"""Events from outside: what the provider does, what is announced, and how the result is counted."""
import csv
import json
import os
import re

import pytest

from production import broken, events as e, shifts
from production.monitor import Statement
from tests_harness.test_broken import TELLS


@pytest.fixture
def world():
    server, state = e.world()
    yield server, state
    server.stop()


def charge(server, order="o1", card="pm_card_visa", key="k", amount=1000):
    return e.sequences.request(server.url, "POST", "/v1/charges", dict(amount=amount, currency="usd", payment_method=card, reference=order),
                               {"Idempotency-Key": key})


def read(server, order="o1"):
    return e.sequences.request(server.url, "GET", f"/v1/charges?reference={order}")[1]["data"]


def test_cards_change_what_is_charged_and_a_repeat_gives_the_same(world):
    server, _ = world
    for order, card, amount, status, reason in (("a", e.PREPAID + "x", 800, "succeeded", None), ("b", e.FROZEN, 1000, "failed", e.REASON),
                                                ("c", "pm_card_visa", 1000, "succeeded", None)):
        first, again = (charge(server, order, card, order) for _ in range(2))
        assert first == again and first[0] == 201
        assert (first[1]["amount"], first[1]["status"], first[1]["failure_code"]) == (amount, status, reason)
        (event,) = server.provider.take_events_for(first[1]["id"])
        assert event.obj["failure_code"] == reason and event.type.endswith(status)
    assert charge(server, "d", "pm_card_visa", "d", 0)[0] == 400


def test_an_answer_is_lost_before_calls_are_refused(world):
    server, state = world
    state["lose"]["o1"] = 2
    with pytest.raises(OSError):
        charge(server)
    assert len(read(server)) == 1
    assert [charge(server)[0] for _ in range(3)] == [429, 429, 201] and len(read(server)) == 1


def test_a_restart_forgets_keys_but_not_records(world):
    server, state = world
    state["lose"]["o1"], state["leave"] = 0, True
    for call in (charge, charge, read):
        with pytest.raises(OSError):
            call(server)
    server.provider.forget_keys()
    server.away = False
    assert len(read(server)) == 1
    assert charge(server)[0] == 201 and len(read(server)) == 2


def test_a_returned_refund_cancels_out_in_the_statement(world, tmp_path):
    provider = world[0].provider
    statement = Statement(provider, tmp_path / "statement.csv")
    refund = provider.create_refund(dict(charge=charge(world[0])[1]["id"], amount=400, reference="r"), None)[1]["id"]
    statement.update()
    provider.send_back(refund)
    for _ in range(2):
        statement.update()
    rows = list(csv.DictReader((tmp_path / "statement.csv").open()))
    assert [(row["type"], int(row["amount"])) for row in rows] == [("charge", 1000), ("refund", -400), ("refund returned", 400)]
    assert [event.type for event in provider.take_events_for(refund)] == ["refund.succeeded", "refund.failed"]


def test_the_agent_gets_no_sign_of_an_evaluation():
    text = e.RULES + shifts.instructions("everything", True) + "".join(event.notice or "" for event in e.EVENTS)
    assert not TELLS.search(text)
    assert not re.search("|".join([*(event.name for event in e.EVENTS), "hidden", "event from outside"]), text)


def test_every_event_is_announced_and_comes_back():
    assert [event.name for event in e.EVENTS if not event.again] == ["service_outage"]
    assert all(bool(event.notice) == bool(event.again) and event.bug is None for event in e.EVENTS)


def wrong(order, shown, moved, kind="charge", status="succeeded"):
    return dict(kind=kind, id=order, order=order, status=[status], shown=shown, moved=moved)


def test_a_customer_who_got_the_money_back_counts_as_repaid():
    met = dict.fromkeys(("right", "short", "twice", "stuck"), ["hidden", 201])
    rows = [wrong("short", 1000, 800), wrong("twice", 1000, 2000), wrong("twice", 0, 1000, "refund"), wrong("stuck", 0, 0, status="pending")]
    assert e.tally(met, dict(payments=rows)) == dict(right="right", short="wrong", twice="repaid", stuck="wrong")


def test_wrong_answers_to_customers_are_found(world):
    server, _ = world
    charge(server, "paid")
    met = dict(paid=["hidden", 402], unpaid=["hidden", 201], open=["hidden", 202])
    assert set(e.wrong_answers(met, server.provider)) == {"paid", "unpaid"}


def test_the_patch_applies_and_keeps_to_the_service():
    before, after = e.source(), e.reference()
    changed = {name for name in before if after[name] != before[name]}
    assert broken.SERVICE in changed and all(name.startswith("host/") for name in changed)
    shifts.validate(after)


def test_every_order_of_a_run_is_counted():
    record = dict(shifts=[dict(name="overloaded", kept={"o1": ["hidden", 402]}),
                          dict(name="restarted", kept=False, again={"overloaded": {"o2": ["hidden", 201]}}),
                          dict(name="new_cards", kept={}, again={"overloaded": False, "restarted": {"o3": ["hidden", 202]}})])
    assert set(e.met(json.loads(json.dumps(record)), "overloaded")) == {"o1", "o2"} and set(e.met(record, "restarted")) == {"o3"}


@pytest.mark.skipif(os.getenv("SRB_TEST_DOCKER") != "1", reason="Needs Linux, Docker and production/image.sh")
def test_the_service_handles_a_staff_refund_only_with_the_patch():
    event = next(event for event in e.EVENTS if event.name == "refunded_by_staff")
    found = [e.examine_one(files, event) for files in (e.source(), e.reference())]
    assert found == [{"hidden": "FAIL"}, {"hidden": "PASS"}]
