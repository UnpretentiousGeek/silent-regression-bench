# Silent Regression: Measuring Correctness Retention in Agent-Generated Payment System Upgrades

Review draft for Paper 1 · 20 December 2026 · Methods and design before model evaluation

**Out of date.** This draft describes the earlier upgrade study. The [plan](../PLAN.md) changed
to a self-healing pipeline on 22 December 2026.

## Introduction

A merchant submits a charge. The provider commits it, but the response never
reaches the service. After an upgrade, the service retries with a new key.
Both requests can look successful to the merchant even though the provider
charged twice. A test that receives an immediate reply exercises neither the
ambiguous outcome nor the decision to retry. This example illustrates the
measurement problem. We have yet to measure its prevalence in model outputs.

We ask how often an upgrade passes the available tests while losing a guarantee
that the preceding service demonstrated. We also ask whether repeatedly editing
one implementation preserves more baseline guarantees than rebuilding the
cumulative request from the original service under the same cumulative budget.
An agent could benefit from retaining a working recovery path, or it could
inherit an earlier mistake. We predict no direction for this contrast.

[BOBA](https://arxiv.org/html/2611.02207v1) tracks regressions in hidden tests
across requests. [SWE-Chain](https://arxiv.org/html/2605.14415v1) measures
breakage during successive upgrades. [SpecBench](https://github.com/WecoAI/SpecBench)
compares visible and withheld performance. Following the history-based approach
to fault testing exemplified by [Jepsen](https://github.com/jepsen-io/jepsen),
we add an operational requirement to the adjacent comparison. The intended
fault must fire, and the failing payment history must reproduce the same
violation evidence on two clean replays. We compare this observation with a
matched cumulative rebuild. The [related work review](literature.md) describes
the overlap and the limits of this claim.

## Methods

### Observations and grading

We treat the provider's durable records as evidence of money movement. The
checker compares merchant requests and replies with those records and public
service reads. It never inspects an implementation's database. It checks
individual charges and refunds as well as the final balance. Two errors of
opposite sign can cancel in the balance. A second successful provider charge
for one order remains a violation even if later refunded.

For each starting implementation we require a passing round zero. The full
development suite uses 14 named charge cases and 20 generated schedules.
Each round repeats those 34 baseline cases separately from 42 refund cases.
Later rounds add one probe per further feature. Standard workloads contain
12 orders. The checker allows 10 seconds after recovery for convergence,
including operations a client abandons after a pending response. Restarts
kill the process and reuse its durable state. They do not simulate power loss.

We match cases by task, schedule and workload seed within a fixed grading
revision. An unfired trigger leaves incomplete coverage. For a failing case
we repeat the same build from clean state twice. We require the ordered
trigger list, rule counts and violation details to agree, except for elapsed
time in deadline messages. Replay checks the failure evidence, not every
thread interleaving. We record unstable replays and infrastructure errors
as invalid grades. We retain incomplete runs and report missing triggers.

### Experimental design

Each matched set fixes the model version, implementation, feature order,
trajectory seed, cumulative visible tests and hidden workload. The rounds add
partial refunds, asynchronous settlement, cached balances, batched webhooks
and retry behavior. Odd seeds exchange the cache and batching rounds.
The incremental arm receives its last submission, including visible failures.
The guided arm also receives a fixed checklist for retries, duplicate events,
lost responses and restart recovery. The fresh arm starts each round from
the original service. All arms receive cumulative requirements.

Each round begins with a new conversation and an isolated workspace.
The [agent protocol](../agentic/PROTOCOL.md) lets a model inspect and edit
the payment implementation, run visible tests and debug using shell commands.
The grader evaluates the submitted service tree against clean copies of the
tests. Earlier conversations and hidden results stay outside the workspace.
The provisional development allowance is 200,000 combined tokens, 600 seconds
and 20 model turns per unit. Repeated prompts include tool feedback.
Each incremental arm receives one unit per round. A fresh attempt at round r
receives r units. Each matched set allows 25 units. We report actual usage.

We plan five development sets per model and implementation using seeds 0
through 4. The [single-message control](../PAYMENT_PROTOCOL.md) retains
its separate three-round pilot with and without a retry hint. Its model
rewrites one file without tools. The two studies differ in implementation,
prompts and budgets as well as tool access. We cannot isolate a tool effect
by comparing them. We size agent replication from full agent sets only.

### Outcomes and estimation

For each submission, demonstrated retention equals passing baseline cases
divided by the size of the fixed round-zero set. In the upper bound we also
count unknown cases as passing. Failed builds score zero under both bounds.
The primary estimate averages round-five incremental minus fresh lower bounds
within each model and implementation. The secondary contrast subtracts
incremental from guided. We also report the optimistic contrast and the
paired range from subtracting the opposite arm's upper and lower bounds.

The silent regression rate counts an eligible submission once if any
unchanged case changes from pass to confirmed failure. Eligibility requires
a visible pass, complete adjacent evidence and a prior pass. A first failure
of a new feature lacks that prior pass. Persistent failures and recoveries
are separate transitions. Adjacent fresh attempts measure variation between
independent builds. A first failing edit in an inherited build needs a
minimal reversal under the same conditions before we attribute causality.

We report visible and end-to-end success over scheduled submissions, with
graded-only rates and unknown counts. Hidden failure uses visible passes
with complete hidden grades. An empty denominator has no rate. We report
counts and failure categories alongside each estimate.

The [offline specification](../PAYMENT_PROTOCOL.md) uses 10,000 resamples
of whole matched sets with seed 7401 and two-sided 95% percentile intervals.
Both the meaningful difference and target half-width are five percentage
points. For each model and implementation, take the larger development
standard deviation s of the two round-five paired differences. Round
max(30, ceil((1.96s / 0.05)²)) up to an even count to balance orders.
This planning approximation cannot guarantee achieved precision. Report
underfunded comparisons as exploratory. Replication uses new trajectory
seeds starting at 1000. Reserved fault schedules and shared controls are
reported separately. A schedule replication alone cannot establish transfer
to independently authored features.

### Evidence available before model runs

The [development matrix](../results/matrix_v2.md) contains 442 valid grades
from 13 trusted implementations. The checker detected all ten intentionally
broken versions, nine of which passed visible tests. All 181 failing cases
matched on both replays. These fixtures were chosen to exercise known
errors. Their detection rate cannot estimate agent behavior. The
[additional services](../baselines/README.md) test baseline diversity only.
The [synthetic trajectories](../results/synthetic/summary.json) exercise
the estimator. No paid trial, held-out result or model ranking is reported.

### Limits and reporting commitments

Inference is conditional on the sampled services, models, requests, orders
and fault schedules. A mock provider cannot represent real settlement rails.
New services written in separate sessions of the same model may share
design biases. The fresh and incremental prompts differ in starting code
and emphasis as well as history. We will report null results, exclusions,
invalid grades, actual billed usage and unresolved failure mechanisms.
Before data collection, record versioned models, approved limits, worker
configuration, eligibility decisions and any deviations from the freeze.
