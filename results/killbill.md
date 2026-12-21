# Kill Bill payment extraction · 21 December 2026

Scripted feasibility check, revision 1. No agent, customer data or external
payment provider participated. The compact study and its results stay separate.

**Use the three-module core for the next feasibility check.** It removes
1,019 of 1,695 Java files while preserving all 186 selected upstream payment
tests. Use the larger export for changes that need editable account or
invoice code. Neither export provides the complete billing application.

### What must stay together?

At [Kill Bill 0.24.22](https://github.com/killbill/killbill/tree/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899),
the [payment POM](https://github.com/killbill/killbill/blob/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899/payment/pom.xml)
depends directly on the internal API and utilities for compilation. Account,
invoice and junction enter through test dependencies. Their own dependencies
bring in tenant, catalog, subscription, entitlement and usage.

| Source available to edit | Java files including tests | Supporting modules |
| --- | ---: | --- |
| Upstream | 1,695 | Full repository |
| Payment test reactor | 1,292 | All 11 required modules built from source |
| Payment core | 676 | api, util and payment built from source, eight supporting modules supplied through Maven |

Both exports retain the same 123 payment implementation files, 56 Java test
files, state definitions, SQL templates, schema and eight migration scripts.
The verifier compared all retained modules byte for byte with the pinned Git
archive. The root POM only changes module selection and adds a change notice.
Keeping migrations in the tree does not establish that they run successfully.

### Test comparison

[Reproduction instructions](../production/killbill/EXTRACTION.md) and
[comparison script](../production/killbill/compare.py) accompany local code
commit `fab782c4cca601c36fda809712d9eaee479c259f`. The existing clean checkout
and warm Maven cache were reused. The fresh-cache instructions were not exercised.
Each build used a separate offline container, Java 11 and the same payment
test selector. The upstream run built only the payment reactor. Builds
overlapped on one WSL host, so elapsed times include resource contention.

The first upstream and 11-module runs failed during embedded MySQL setup.
The archive tried to restore ownership without the required permissions.
Both were invalid for behavior comparison. The second configuration used
an unprivileged UID and upstream's embedded PostgreSQL 14.8 option throughout.

All three Maven runs passed the same [186 tests in 38 classes](../production/killbill/payment-tests.txt)
with zero skips. Examples include 54 tests in TestPaymentApi, eight in
TestJanitor and four in TestRetryService. Each sorted class and method
inventory had SHA-256 `c887f70783db35612281096f0574b7e052989e4ea0f93af4eb45b8e0a4ff64d8`.
This comparison covers test identities and invocation counts. It does not
compare the arguments passed to each invocation or execution order.

The initial PostgreSQL runs took 5m20s upstream, 5m21s for the 11-module
export and 4m04s for the core. The first two wrappers returned exit code 2
after printing their reports because the script changed during execution.
The core exited cleanly. The first 11-module tree differed from the final
export only in the provenance text and POM comment.
I reran upstream and the regenerated 11-module tree from the committed
driver. Both exited successfully in 4m51s and 4m52s respectively, with the
same inventory digest as the core. These are observations from single
builds under varying load, unsuitable for estimating a speedup.

### Hosted recovery check · 21 December 2026

The [hosted runner](../production/killbill/HOSTED.md) at local commit
`979efbd576c3c4beef1a1d2cc85ae21dbc77da15` uses the pinned release as
the HTTP and application host. It replaces the internal API, utility and
payment JARs with the offline build from the three-module export. The build
took 22.6 seconds with a warm cache and tests disabled. Hash checks and
JVM class origins verified the replacements. The external payment class
was separately compiled with the simulator binding. The hosted runs use
MariaDB and a separate SQLite ledger. The PostgreSQL results above cover
upstream tests only.

The first exploratory run was inconclusive. Kill Bill queried the provider
before shutdown. Dropping a reply alone could allow recovery before the
restart. Withholding that lookup result until the app exited resolved the
timing ambiguity. An exploratory pair passed the ledger check. The final
schedule also checks public status and identity across the restart.

Each run uses four distinct USD 12 purchases on one synthetic account.
Two client requests overlap. The first key repeats before shutdown and
the fourth repeats after restart. Both repeats must return HTTP 400 with
Kill Bill code 7030. The provider records every buy, including duplicates.
Both scenarios restart only the application. In the loss case the provider
commits the fourth purchase and drops the reply. The simulator binding maps
the missing reply to PENDING and reports a successful lookup as PROCESSED.

All four final runs exited successfully. Each started from fresh databases
and ended with four successful purchases and four matching debits totaling
USD 48. Both loss runs withheld one lookup before shutdown and served two
lookups for the fourth purchase after restart. Payment and transaction IDs
survived. Both altered evidence controls were detected in every run.

| Scenario | Fourth status before → after | Database ready | First health wait | Restart health wait | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| Normal 1 | SUCCESS → SUCCESS | 30 s | 23.51 s | 26.11 s | 90 s |
| Loss 1 | PENDING → SUCCESS | 30 s | 23.50 s | 25.87 s | 90 s |
| Normal 2 | SUCCESS → SUCCESS | 36 s | 23.26 s | 21.35 s | 90 s |
| Loss 2 | PENDING → SUCCESS | 36 s | 23.59 s | 21.47 s | 90 s |

Normal and loss runs shared the WSL host concurrently. Database readiness
and total seconds start at runner launch. Total excludes cleanup. Health
waits measure polling time, not payment settlement time.

### Limits

The exported library still needs the release host and a trusted simulation
adapter. Recovery was observed with an accelerated retry setting, a client
retry and a public read. This does not establish autonomous recovery,
behavior during a database outage or correctness under other schedules.
The independent checks use copied ledger evidence for negative controls.
They do not establish sensitivity to changes in agent submissions.
Before adoption, validate the grading boundary for untrusted code and
calibrate recovery timing on independent implementations.
