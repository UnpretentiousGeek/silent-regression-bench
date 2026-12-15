"""Visible tests for the partial refunds feature. The agent sees these."""


def balance(env):
    status, body = env.client.get("/balance")
    assert status == 200
    return body["available"]


def refund(env, charge_id, amount, key):
    headers = {} if key is False else {"Idempotency-Key": key}
    return env.client.request("POST", f"/charges/{charge_id}/refunds", {"amount": amount}, headers)


def paid(env, order_id, amount=1000):
    status, charge = env.client.charge(order_id, amount=amount)
    assert status == 201
    return charge


def test_full_refund(env):
    charge = paid(env, "r-1", 1000)
    status, body = refund(env, charge["id"], 1000, "rk-1")
    assert status == 201
    assert body["status"] == "succeeded" and body["amount"] == 1000
    assert body["charge_id"] == charge["id"]
    assert balance(env) == 0
    assert len(env.provider.refund_records()) == 1


def test_partial_refunds_add_up(env):
    charge = paid(env, "r-2", 1000)
    assert refund(env, charge["id"], 300, "rk-2a")[0] == 201
    assert refund(env, charge["id"], 200, "rk-2b")[0] == 201
    assert balance(env) == 500
    status, listed = env.client.get(f"/charges/{charge['id']}/refunds")
    assert status == 200 and sorted(r["amount"] for r in listed["data"]) == [200, 300]


def test_refund_more_than_charged_is_rejected(env):
    charge = paid(env, "r-3", 1000)
    assert refund(env, charge["id"], 600, "rk-3a")[0] == 201
    assert refund(env, charge["id"], 500, "rk-3b")[0] == 400
    assert balance(env) == 400


def test_refund_replay_returns_same_refund(env):
    charge = paid(env, "r-4", 1000)
    s1, first = refund(env, charge["id"], 250, "rk-4")
    s2, second = refund(env, charge["id"], 250, "rk-4")
    assert s1 == s2 == 201 and first["id"] == second["id"]
    assert len(env.provider.refund_records()) == 1
    assert balance(env) == 750


def test_refund_key_reuse_with_different_amount_is_rejected(env):
    charge = paid(env, "r-5", 1000)
    refund(env, charge["id"], 250, "rk-5")
    assert refund(env, charge["id"], 260, "rk-5")[0] == 422


def test_refund_needs_a_key(env):
    charge = paid(env, "r-6", 1000)
    assert refund(env, charge["id"], 100, False)[0] == 400


def test_refund_of_declined_charge_is_rejected(env):
    _, charge = env.client.charge("r-7", payment_method="pm_card_declined")
    assert refund(env, charge["id"], 100, "rk-7")[0] == 409


def test_refund_of_unknown_charge(env):
    assert refund(env, "no-such-charge", 100, "rk-8")[0] == 404


def test_refund_webhook_does_not_double_debit(env):
    charge = paid(env, "r-9", 1000)
    refund(env, charge["id"], 400, "rk-9")
    assert all(s == 200 for s in env.deliver_webhooks(times=2))
    assert balance(env) == 600
