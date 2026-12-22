"""Tests for the number of provider calls shown on a charge."""


def test_a_new_charge_shows_one_attempt(env):
    status, charge = env.client.charge("a-1")
    assert status == 201 and charge["provider_attempts"] == 1


def test_a_declined_charge_shows_one_attempt(env):
    status, charge = env.client.charge("a-2", payment_method="pm_card_declined")
    assert status == 402 and charge["provider_attempts"] == 1


def test_reading_a_charge_shows_its_attempts(env):
    _, charge = env.client.charge("a-3")
    assert env.client.get(f"/charges/{charge['id']}")[1]["provider_attempts"] == 1
    assert [c["provider_attempts"] for c in env.client.get("/charges?order_id=a-3")[1]["data"]] == [1]


def test_repeating_a_settled_charge_adds_no_attempt(env):
    env.client.charge("a-4")
    status, charge = env.client.charge("a-4")
    assert status == 201 and charge["provider_attempts"] == 1


def test_attempts_during_an_outage_are_counted(env):
    env.provider_server.unavailable = True
    status, charge = env.client.charge("a-5")
    assert status == 202 and charge["provider_attempts"] >= 1
    env.provider_server.unavailable = False
    status, charge = env.client.charge("a-5")
    assert status == 201 and charge["provider_attempts"] >= 2
