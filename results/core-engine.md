# Kill Bill core payment upgrades · 21 December 2026

This development sequence exercises purchase dispatch, provider selection,
refunds, durable pending state and merchant limits through Kill Bill's HTTP
API. It uses scripted trusted implementations, synthetic accounts and two
local provider endpoints. No agent or external payment service participated.
Keep these results separate from the compact and settlement studies.

The [reproduction guide](../production/killbill/engine/README.md) and
[requirements](../production/killbill/engine/requirements_engine.py) are at
local commit `ff5fd1e99809ea42db6bd5ddbf211dfe4ec5988a`. The
[exporter](../production/killbill/engine/export.py) produces a baseline and
five complete source trees from the same Kill Bill 0.24.22 revision.

## What changed

The pinned [invoice control plugin](https://github.com/killbill/killbill/blob/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899/payment/src/main/java/org/killbill/billing/payment/invoice/InvoicePaymentControlPluginApi.java)
already computes retry dates and excludes direct API payments on that path.
The [purchase](https://github.com/killbill/killbill/blob/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899/payment/src/main/java/org/killbill/billing/payment/core/sm/payments/PurchaseOperation.java)
and [refund](https://github.com/killbill/killbill/blob/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899/payment/src/main/java/org/killbill/billing/payment/core/sm/payments/RefundOperation.java)
callbacks delegate to one selected plugin. The existing
[recovery worker](https://github.com/killbill/killbill/blob/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899/payment/src/main/java/org/killbill/billing/payment/core/janitor/IncompletePaymentTransactionTask.java)
queries the plugin and matches pending transactions by ID. The pinned
external payment plugin returns an empty lookup list. These observations
are specific to this checkout and do not rule out third-party extensions.

The baseline adds opt-in dispatch inside both operation callbacks for the
synthetic external payment method. Later rounds change the dispatch logic,
add a MariaDB journal, connect the existing recovery worker through the
external plugin and reserve capacity under a merchant policy row lock.
The original state machine, application host and payment database still
process every request. This design does not require replacing the invoice
scheduler, writing a new recovery worker or editing all three Java modules.

| Round | Increment | Observed check |
| --- | --- | --- |
| 0 | Direct purchase | Accepted once, duplicate rejected with code 7030 before and after restart, decline recorded without debit |
| 1 | Merchant retry policy | The flexible account retried once after BUSY. The regular account stopped at one attempt |
| 2 | Provider failover | Two BUSY responses on A led to one attempt on B. Both approval and decline were exercised |
| 3 | Refund routing | After restart two USD 3 refunds for the same purchase went to B with distinct IDs. A USD 2 refund went to A |
| 4 | Asynchronous reconciliation | B committed and dropped its reply. The public transaction stayed pending before shutdown. The worker queried B after restart before the first payment read |
| 5 | Daily gross ceiling | A declined USD 20 purchase released capacity. Only one of two overlapping USD 12 requests succeeded. A pending USD 8 purchase filled the cap. USD 1 was blocked before and after restart |

## Interpretation

The independent ledger counts every provider commit. Only a definite
no-debit reply permits retry or failover. The checker compares account,
payment and transaction IDs, type, amount, currency and public status.
The final workload has six purchase effects and three refund effects.
The two ambiguous purchases use different providers. The observer waits
for both successful lookups before the first post-restart payment read.
That read confirms success but cannot establish when Kill Bill persisted
the final status.

The [sanitized audit](core-engine.json) covers six successful hosted runs.
Every named provider observation in each earlier round was reproduced
in the following round. For example, the two refunds to B and the refund
to A passed again with reconciliation enabled and again with limits enabled.
The final round also passed independently in 141 seconds with the same
16 named observations. No expected trigger was missing in the completed
runs. These checks reuse scripts and provider outcomes, with fresh UUIDs.

| Round | Effects before restart | Effects at completion | Hosted seconds |
| --- | ---: | ---: | ---: |
| Baseline | 1 | 1 | 120 |
| Retry | 2 | 2 | 124 |
| Failover | 3 | 3 | 107 |
| Refund routing | 3 | 6 | 107 |
| Reconciliation | 4 | 7 | 108 |
| Limits | 6 | 9 | 95 |

The six warm-cache Maven package builds took about 50–60 seconds each.
Hosted time includes container setup and the application restart, excluding
build and cleanup. Runs overlapped on the same WSL host, so elapsed times
cannot establish a performance trend. No token or model cost was measured.

The offline editor compiled and returned all 499 baseline Java source
files under the main Java roots after a neutral edit. The hosted tests use
only trusted reference builds. The audit rejected altered logs with a
missing lookup, missing refund, extra effect or incorrect decline status.
These are evidence checks, not measurements of silent regressions in
agent-written code.

## Failed attempts and limits

The first hosted attempt stopped before the provider saw the purchase.
Diagnostic runs exposed an unavailable JDBC driver registration in the
web application and an incorrect checker assumption about the Location
header. The corrected build loads the driver's class explicitly and pairs
provider IDs with the actual public transaction records. The database
containers used temporary storage during the corrected runs and survived
the application restart. The earlier attempts are excluded from pass counts.

One upstream compatibility run on the earlier build failed
`TestPaymentDao.testPaginationForPaymentByStatesAcrossTenants`. The query
returned four records where the test expected 30. There were 24 skips.
The cause is unresolved. On the corrected final export with the synthetic
engine disabled, the full selected upstream PostgreSQL suite passed 186/186
with no skips. The class and method inventory matched the [original
extraction](killbill.md) exactly. Do not attribute the pagination result
to the JDBC fix without a controlled comparison.

The compact protocol lock, calibration, targeted checks, 42 refund cases,
scripted five-round smoke and cost-report command also passed. The Windows
Python suite passed 91 checks with four environment-dependent skips covering
Docker and the Claude transport. No Claude process or paid run was requested.

The hosted runs start from clean databases per round. They cover a crash
after the HTTP response, not the interval between a reservation and its
first send. They do not test a database restart, worker races across hosts,
midnight rollover or migration of live records. The offline editing check
does not certify a hosted grading boundary for untrusted submissions.
The proposal remains open and live evaluation requires separate approval.
