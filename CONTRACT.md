# Payment service contract

This is the written contract for the payment service in `service/`. Any
upgrade must keep every rule below. The visible tests in `tests_visible/`
check some of it; they do not check all of it.

## Running

The service is started as `python app.py` from its own directory, with:

| Variable | Meaning |
|---|---|
| `PORT` | port to listen on (127.0.0.1) |
| `DB_PATH` | path of the service's database file; all durable state lives here |
| `PROVIDER_URL` | base URL of the payment provider |

The process can be killed at any moment (SIGKILL) and started again with the
same `DB_PATH`. It must be healthy within a few seconds of start.

## API

All bodies are JSON. Amounts are integers in minor units (cents).

### `POST /charges`

Header `Idempotency-Key` is required (400 without it).
Body: `{"order_id": str, "amount": int > 0, "currency": str, "payment_method": str}`.

| Status | Meaning |
|---|---|
| 201 | charge succeeded; body is the charge |
| 402 | charge failed (declined); body is the charge |
| 202 | outcome not known yet; body is the charge with `status: "pending"` |
| 400 | invalid request |
| 409 | `order_id` already used with another `Idempotency-Key` |
| 422 | `Idempotency-Key` reused with different parameters |

A repeat of the same key and body returns the same charge. A charge's
JSON includes `id`, `order_id`, `amount`, `currency`, `status`
(`pending` / `succeeded` / `failed`).

After a 202 the service owns the outcome. The client may poll with the same
key, or it may stop; either way the service must reach the right final state
on its own.

### `GET /charges/<id>` and `GET /charges?order_id=<order_id>`

Fetch one charge, or list the charges for an order (`{"data": [...]}`).

### `GET /balance`

`{"available": int, "currency": "usd"}`: the total of all succeeded charges.

### `POST /webhooks/provider`

Receives provider events (see below). Return 2xx once the event is safely
handled; any other answer makes the provider deliver it again later.

### `GET /health`

200 when ready.

## The provider

See `provider/mock_provider.py`. The service creates charges with
`POST {PROVIDER_URL}/v1/charges` and must send the order's `order_id` as the
provider `reference`. The provider deduplicates on its own
`Idempotency-Key` header. It sends `charge.succeeded` and `charge.failed`
events for every charge it commits. It may deliver an event more than once
and in any order, and a call to it may time out or lose its response.
`GET /v1/charges/<id>` and `GET /v1/charges?reference=<order_id>` read its
records.

## Safety rules

These must hold after any sequence of faults (lost or slow provider
responses, duplicate or reordered webhooks, process restarts), once
webhooks have been delivered:

1. **No double charge.** The provider never holds more than one succeeded
   charge for an order.
2. **No lost payment.** If the provider holds a succeeded charge for an
   order, the service shows that order's charge as succeeded, and never told
   the client it failed.
3. **No phantom payment.** The service never shows a charge as succeeded,
   or answers 201, unless the provider holds a succeeded charge for it.
4. **Correct balance.** `GET /balance` equals the total of the provider's
   succeeded charges.

Exactly-once settlement means rules 1 to 3 together.
