import time


def test_async_settles_without_resubmission(env):
    status, charge = env.client.request("POST", "/charges", {
        "amount": 320, "currency": "usd", "order_id": "async", "payment_method": "pm_card_visa"
    }, {"Prefer": "respond-async", "Idempotency-Key": "async"})
    assert status == 202 and charge["status"] == "pending"
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if env.client.get("/charges/" + charge["id"])[1]["status"] == "succeeded":
            break
        time.sleep(.1)
    assert env.client.get("/balance")[1]["available"] == 320
    assert len(env.provider.records()) == 1
