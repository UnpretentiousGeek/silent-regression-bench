def test_balance_cache_refresh(env):
    def read():
        return env.client.get("/balance")[1]
    assert read()["cached"] is False
    assert read()["cached"] is True
    _, charge = env.client.charge("cached", 750)
    assert read()["available"] == 750
    assert read()["cached"] is True
    assert env.client.request("POST", "/charges/" + charge["id"] + "/refunds",
                              {"amount": 150}, {"Idempotency-Key": "refund"})[0] == 201
    assert read()["available"] == 600
