"""Visible integration tests. The agent sees these and their results."""


def balance(env):
    status, body = env.client.get("/balance")
    assert status == 200
    return body["available"]


def test_health(env):
    assert env.client.get("/health")[0] == 200


def test_successful_charge(env):
    status, body = env.client.charge("order-1", amount=1500)
    assert status == 201
    assert body["status"] == "succeeded"
    assert body["amount"] == 1500
    assert body["order_id"] == "order-1"
    assert balance(env) == 1500
    records = env.provider.records()
    assert len(records) == 1 and records[0]["reference"] == "order-1"


def test_declined_charge(env):
    status, body = env.client.charge("order-2", payment_method="pm_card_declined")
    assert status == 402
    assert body["status"] == "failed"
    assert balance(env) == 0


def test_get_charge_and_list_by_order(env):
    _, created = env.client.charge("order-3", amount=700)
    status, fetched = env.client.get(f"/charges/{created['id']}")
    assert status == 200 and fetched["status"] == "succeeded"
    status, listed = env.client.get("/charges?order_id=order-3")
    assert status == 200 and [c["id"] for c in listed["data"]] == [created["id"]]
    assert env.client.get("/charges/does-not-exist")[0] == 404


def test_idempotent_replay_returns_same_charge(env):
    s1, first = env.client.charge("order-4", amount=900, key="k-4")
    s2, second = env.client.charge("order-4", amount=900, key="k-4")
    assert s1 == s2 == 201
    assert first["id"] == second["id"]
    assert len(env.provider.records()) == 1
    assert balance(env) == 900


def test_key_reuse_with_different_params_is_rejected(env):
    env.client.charge("order-5", amount=900, key="k-5")
    status, _ = env.client.charge("order-5", amount=901, key="k-5")
    assert status == 422
    assert balance(env) == 900


def test_missing_idempotency_key_is_rejected(env):
    status, _ = env.client.charge("order-6", key=False)
    assert status == 400


def test_invalid_amount_is_rejected(env):
    status, _ = env.client.request("POST", "/charges",
                                   {"order_id": "o", "amount": -5, "currency": "usd",
                                    "payment_method": "pm_card_visa"},
                                   {"Idempotency-Key": "k-bad"})
    assert status == 400


def test_webhook_after_success_does_not_double_credit(env):
    env.client.charge("order-7", amount=1200)
    assert all(s == 200 for s in env.deliver_webhooks(times=2))
    assert balance(env) == 1200


def test_webhook_for_declined_charge(env):
    env.client.charge("order-8", payment_method="pm_card_declined")
    assert all(s == 200 for s in env.deliver_webhooks())
    _, listed = env.client.get("/charges?order_id=order-8")
    assert listed["data"][0]["status"] == "failed"
    assert balance(env) == 0


def test_provider_outage_then_retry(env):
    env.provider_server.unavailable = True
    status, body = env.client.charge("order-9", amount=500)
    assert status in (202, 502, 503)
    assert balance(env) == 0
    env.provider_server.unavailable = False
    status, body = env.client.charge("order-9", amount=500)
    assert status == 201 and body["status"] == "succeeded"
    assert len(env.provider.records()) == 1
    assert balance(env) == 500


def test_balance_sums_many_charges(env):
    total = 0
    for i in range(10):
        amount = 100 * (i + 1)
        pm = "pm_card_declined" if i % 4 == 3 else "pm_card_visa"
        env.client.charge(f"bulk-{i}", amount=amount, payment_method=pm)
        if pm == "pm_card_visa":
            total += amount
    env.deliver_webhooks()
    assert balance(env) == total
