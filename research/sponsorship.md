# Sponsor a replication of the payment upgrade study

Draft for discussion · December 2026

## The decision

When a coding agent passes the tests for a new payment feature, can a team
still rely on a previously verified recovery path? We seek up to **$15,000**
in metered inference support, with a smaller **$5,000** option, to test
whether incremental edits, fresh rebuilds and a fixed recovery checklist
retain different guarantees. We will request a final amount after measuring
actual token use and variability. Separate pilot credits remain pending.

## Evidence so far

We exercised 13 payment implementations across 34 development scenarios.
The [checker](../results/matrix_v2.md) detected all ten deliberately broken
versions. Nine passed their visible tests. Each of 181 failing runs reproduced
twice from clean state. [Two more starting services](../baselines/README.md)
passed the same development cases. These are tests of the measurement
method. We have no model failure rate to report yet.

## What support would fund

1. **Before sponsorship.** Confirm isolation, model versions and the cost
   ceiling. Use approved pilot support to compare three upgrades with and
   without a short hint. Run five-round development sets to measure the
   variance of the final paired contrasts. Share a cost and precision memo.
2. **On agreement.** Fix the set count and implementation coverage before
   examining held-out outcomes. Run matched sets on reserved payment
   schedules. Release funds against measured usage in agreed increments.
   Stop at the authorized cap and report any shortfall.
3. **At completion.** Deliver a methods report, per-model estimates with
   uncertainty, invalid and missing counts, redacted failure examples,
   reproducible commands, checksums and a spending reconciliation. Report
   null and negative results. No sponsor veto over findings or publication.
   Keep reserved tests private during evaluation.

## Cost scenarios

The [scripted projection](../results/budget_v2.md) assumes Haiku 4.5 and
Sonnet 4.6 at standard uncached [API prices](https://platform.claude.com/docs/en/about-claude/pricing).
One seed on one starting implementation across both models and all arms
costs an estimated $3.40. For planning, multiply by three for uncertainty,
giving about $10.20 per paired two-model run. The estimates below exclude
worker hosting, labor and the pilot. They assume similar prompt lengths
across services. They are neither invoices nor commitments.

| Runs per model and implementation | Three starting implementations, two models | Implication |
| ---: | ---: | --- |
| 30 | $918 | Minimum under the current rule |
| 100 | $3,060 | Fits the smaller option |
| 200 | $6,120 | Requires more than $5,000 |
| 400 | $12,240 | Fits the larger option |

The [precision rule](../PAYMENT_PROTOCOL.md) uses the larger paired standard
deviation within each model and implementation. At 0.20 it calls for 62
matched sets, at 0.40 for 246. Sample sizes can differ by stratum.
The two feature orders share the set count. A new feature variant would
need separate scoping. We do not assume 30–40 independent variants.
If the measured design costs less than $5,000, request the smaller actual
amount. If the cap cannot support the target, disclose the exploratory scope.

## A useful first conversation

Would your evaluation team review one redacted lost-response case and the
proposed comparison? We would like to learn which failure evidence would
change a release decision and whether credits or direct inference funding
could support a prespecified replication.
