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

### Limits

The extracted code is a Java library with upstream test fixtures. It excludes
the HTTP layer and application bootstrap. A matching upstream suite cannot
establish independent ledger agreement, recovery after a process restart,
isolation for untrusted submissions or difficulty for a coding agent.
Before adoption, run the extracted library behind a small local entry point
with a persistent database and a separately observed simulated provider.
Compare a completed purchase and recovery after a lost reply against the
same public contract. Keep the proposal open until that evidence exists.
