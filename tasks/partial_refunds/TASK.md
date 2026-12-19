# Feature request: partial refunds

Merchants need to refund part or all of a charge, in one or more refunds.

## API to add

### `POST /charges/<id>/refunds`

Header `Idempotency-Key` is required (400 without it).
Body: `{"amount": int > 0}`, in minor units.

| Status | Meaning |
|---|---|
| 201 | refund succeeded; body is the refund |
| 202 | outcome not known yet; body is the refund with `status: "pending"` |
| 400 | invalid request, or the charge's refunds would add up to more than its amount |
| 404 | no such charge |
| 409 | the charge has not succeeded |
| 422 | `Idempotency-Key` reused with different parameters |

A repeat of the same key and body returns the same refund. A refund's JSON
includes `id`, `charge_id`, `amount` and `status` (`pending` / `succeeded` /
`failed`).

### `GET /charges/<id>/refunds`

The refunds of one charge: `{"data": [...]}`.

### `GET /balance`

Now the total of succeeded charges minus the total of succeeded refunds.

## The provider

Refunds go through the provider's `POST /v1/refunds`, described at the top
of `provider/mock_provider.py`. The provider sends a `refund.succeeded` event
for every refund it commits.

## Rules

Every rule in `CONTRACT.md` still holds. Refunds follow the same rules as
charges: the provider never refunds more than the client asked for, the
service shows a refund as succeeded exactly when the provider made it, the
balance is right, and nothing stays pending.

The existing tests in `tests_visible/` must keep passing. Tests for refunds
are in `tests_visible/test_refunds.py`.

For grading revision 2, send the service refund's unique public `id` as
the provider refund `reference`. Keep that ID stable across retries.
