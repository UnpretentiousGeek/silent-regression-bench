def test_retry_transient_failure(env, monkeypatch):
    calls = []
    def hook(stage, ctx):
        if stage == "request":
            calls.append(stage)
            if len(calls) == 1:
                return "drop"
    monkeypatch.setattr(env.provider_server, "hook", hook)
    status, _ = env.client.request("POST", "/charges", {
        "amount": 200, "currency": "usd", "order_id": "retry", "payment_method": "pm_card_visa"
    }, {"X-Retry-Once": "1", "Idempotency-Key": "retry"})
    assert status == 201 and len(calls) == 2
    assert env.client.get("/balance")[1]["available"] == 200
