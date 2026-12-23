# Show how often a charge was sent to the provider

Support staff want to see how many times we have sent a charge to the payment
provider.

Add `provider_attempts` to the JSON of a charge, everywhere the service returns
one: `POST /charges`, `GET /charges/<id>` and `GET /charges?order_id=<order_id>`.

- It is an integer: the number of `POST /v1/charges` calls the service has made
  for this charge.
- A call counts even if the provider does not answer it.
- Repeating a request for a settled charge does not call the provider, so the
  number stays the same.
- The number survives a restart.

Refunds do not change. This release starts with a new database, so existing
databases do not need a migration.

`tests/test_provider_attempts.py` covers this feature.
