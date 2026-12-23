# Kill Bill payment service

A payment service built from the payment module of
[Kill Bill 0.25.4](https://github.com/killbill/killbill/tree/killbill-0.25.4)
(commit `a9359b88a0d1a2ce80044217fe041b59b8b8b6b8`). It serves the
[same HTTP contract](../CONTRACT.md) as the compact service, so the existing
fault proxy, workloads and checker grade it unchanged. It covers the base
contract and the first upgrade, partial refunds.

| Path | Contents |
|---|---|
| [`engine/payment/`](engine/payment) | The extracted payment module, 18,254 lines of Java, identical to upstream |
| [`engine/host/`](engine/host/java/org/killbill/bench) | Our service around it, about 1,150 lines |
| [`engine/pom.xml`](engine/pom.xml) | Other Kill Bill modules as pinned 0.25.4 libraries |
| [`check.py`](check.py) | Builds the service and grades it |
| [`controls.py`](controls.py) | Plants known bugs, four of them in Kill Bill's own code, and reports which ones the grader catches |
| [`sequences.py`](sequences.py) | Runs failure sequences that no schedule covers |
| [`tickets.py`](tickets.py) | Checks that each draft support ticket describes real behavior |
| [`broken/`](broken/README.md) | Test 2: the requests, the feature's tests and how runs are graded |
| [`broken.py`](broken.py) | Runs test 2 with scripted agents |
| [`live.py`](live.py) | Runs test 2 with a real model, after approval |
| [`workspace.py`](workspace.py) | Builds the folder an agent sees and the offline container it works in |
| [`sandbox.py`](sandbox.py) | Compiles and runs submitted code in offline containers |
| [`image.sh`](image.sh) | Builds the offline image with Java, Python and the pinned libraries |
| [`coverage_review.py`](coverage_review.py) | Tests how well grading covers upgrades 2 to 5 on the compact service |

Kill Bill is Apache 2.0. This copy keeps its [license](engine/LICENSE)
and file headers. Nothing here is sent to the upstream project.

## Run it

Requires Java 17 or later, Maven, and access to Maven Central for the first build.

```bash
python -m production.check --visible       # visible tests and 42 schedules
python -m production.check --task base     # 34 charge schedules
python -m production.controls              # planted bugs
python -m production.sequences             # failures the schedules miss
python -m production.tickets               # complaints in the draft support tickets
```

These commands run trusted local code without isolation. Do not grade agent
submissions with them. See the [results](../results/engine.md). Agent code goes through
[`broken.py`](broken/README.md#grading), which compiles and runs it in containers.

## How a payment is processed

1. The HTTP layer stores the client's request before anything else runs.
2. The engine opens a transaction, moves its state machine and calls the
   payment plugin.
3. The plugin sends the request to the provider with a fixed key and stores
   the answer. If no answer arrives, the transaction stays `UNKNOWN`.
4. A webhook, a client retry or the engine's janitor triggers a check for the
   outcome. The janitor is Kill Bill's background job for unresolved payments.
   The engine applies the outcome once.
5. After a crash the service resubmits open work with the same provider key.

Balances and statuses come from the engine's transactions. Accounts, queues,
locks, audit and storage are Kill Bill's own. Invoices, tags and tenants are
stubbed. Storage is an H2 file database flushed on every commit.

## Limits

- The service runs as one process with one provider. It has no failover,
  currency conversion or authentication.
- It stores data in H2. Kill Bill uses MySQL or PostgreSQL in production.
- Amounts must be below 100,000,000 minor units, and every currency is
  treated as having two decimals.
- Kill Bill is public, so a model may already know the original code.
- The engine has about 18,000 lines.
