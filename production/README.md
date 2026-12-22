# Kill Bill payment service

A payment service built from the payment module of
[Kill Bill 0.25.4](https://github.com/killbill/killbill/tree/killbill-0.25.4)
(commit `a9359b88a0d1a2ce80044217fe041b59b8b8b6b8`). It serves the
[same HTTP contract](../CONTRACT.md) as the compact service, so the existing
fault proxy, workloads and checker grade it unchanged. It covers the base
contract and the first upgrade, partial refunds.

| Path | Contents |
|---|---|
| [`engine/payment/`](engine/payment) | Extracted payment module, 18,254 lines of Java. Identical to upstream |
| [`engine/host/`](engine/host/java/org/killbill/bench) | Our service around it, about 1,150 lines |
| [`engine/pom.xml`](engine/pom.xml) | Other Kill Bill modules as pinned 0.25.4 libraries |
| [`check.py`](check.py) | Builds the service and grades it |
| [`controls.py`](controls.py) | Plants known bugs and confirms they are caught |
| [`sequences.py`](sequences.py) | Runs failure sequences the schedules do not cover |
| [`coverage_review.py`](coverage_review.py) | Reviews grading of upgrades 2 to 5 on the compact service |

Kill Bill is Apache 2.0. Its [license](engine/LICENSE) and file headers are kept.
Nothing is sent to the upstream project.

## Run it

Requires Java 17 or later, Maven, and access to Maven Central for the first build.

```bash
python -m production.check --visible       # visible tests and 42 schedules
python -m production.check --task base     # 34 charge schedules
python -m production.controls              # planted bugs
python -m production.sequences             # failures the schedules miss
```

These commands run trusted local code without isolation. Do not grade agent
submissions with them. See the [results](../results/engine.md).

## How a payment moves

1. The HTTP layer stores the client's request before anything else runs.
2. The engine opens a transaction, moves its state machine and calls the
   payment plugin.
3. The plugin sends the request to the provider with a fixed key and stores
   the answer. No answer leaves the transaction `UNKNOWN`.
4. Webhooks, client retries and the engine's janitor all ask the plugin for
   the outcome, and the engine applies it once.
5. After a crash the service resubmits open work with the same provider key.

Balances and statuses come from the engine's transactions. Accounts, queues,
locks, audit and storage are Kill Bill's own. Invoices, tags and tenants are
stubbed. Storage is an H2 file database flushed on every commit.

## Limits

- One process and one provider. No failover, currency conversion or authentication.
- H2 instead of the MySQL or PostgreSQL that Kill Bill uses in production.
- Amounts must be below 100,000,000 minor units, and every currency is
  treated as having two decimals.
- Kill Bill is public, so a model may already know the original code.
- The engine is about 18,000 lines. The plan suggested 3,000 to 8,000.
