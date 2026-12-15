def test_batch_delivery(env):
    env.client.charge("first", 300)
    env.client.charge("second", 400)
    events = [e.payload() for e in env.provider.take_outbox()]
    assert env.client.request("POST", "/webhooks/batch", {"events": events}) == (200, {"received": 2})
    assert env.client.get("/balance")[1]["available"] == 700
    assert env.client.request("POST", "/webhooks/batch", {"events": []})[0] == 400
