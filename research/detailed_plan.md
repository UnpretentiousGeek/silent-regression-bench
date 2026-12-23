# Detailed plan and later ideas

22 December 2026 · Reference

[PLAN.md](../PLAN.md) is the current plan. Follow it where the two differ. This
file keeps the grading rules, the reserved cases and the full five-round design.
It also keeps ideas saved for later. The rules on
[reserved cases](#development-boundary-and-grading-revision-2) still apply.

## Research question

Can coding agents preserve previously verified system guarantees as requirements evolve, even when all visible tests continue to pass?

The contribution is a method for detecting and measuring silent regressions.
Payments are the sole required experimental domain. State claims only for
the tested payment implementations, models, upgrade sequences and faults.

**Hypothesis.** Some upgrades pass all visible tests while losing previously
verified guarantees. Estimate the frequency among eligible payment upgrades.
The primary contrast is round-five baseline retention, incremental minus
fresh, with no assumed direction. Compare guided minus incremental separately.
Keep the agent and tools fixed within each matched set.

Compare adjacent versions on unchanged obligations under comparable conditions.
Use the validated baseline before round one. If a previously safe lost-response
retry now double-charges and all visible tests pass, that is a silent regression.
A duplicate refund when refunds first appear is a new-feature failure. A double
charge in both versions is persistent. Track recoveries separately. For fresh
builds, adjacent comparisons measure variation between independent attempts.

## Payment study

The [tool-using agent study](../agentic/PROTOCOL.md) is the primary experiment.
Agents can inspect the exported repository, edit the entire payment implementation,
run visible tests and debug before submission. This lets us ask whether previously
verified recovery paths still fail after agents have had a chance to test their work.
The [single-file, single-message study](../PAYMENT_PROTOCOL.md) remains a separate
control under freeze 1. Preserve its pilot and report its results independently.
The starting code, tools, prompts and allowances change together. A difference
between studies cannot identify the effect of tools alone.

Retain the v2 grading workloads and fault schedules for both studies.
Target multiple independently written starting services and coding-agent
models, several valid feature orders and independent trajectories. Pair arms
within each starting service, model, order and seed. Validate each baseline
against the same public contract. Checker calibration controls alone do not
constitute independent agent experiments. Disclose any coverage shortfalls.

The [modular service](../agentic/service/) adds migrations, an accounting journal,
ledger postings and durable recovery jobs to the charge workflow.
Use it to verify editing and grading. Before the main study, validate larger
implementations with real dependencies across persistence, recovery, provider
calls and API handlers. Document which components each upgrade touches and
how the implementations differ. File counts alone cannot establish complexity.
The [Kill Bill service](../production/README.md) is the main system. The compact service is the control for the upgrades.

Before examining contrasts, record the precision target, smallest meaningful
difference, exclusions, trajectory count rule and held-out split. Report
uncertainty by implementation and model. For representative failures, trace
the first failing edit and replay a minimal reversal under identical conditions.
Label unresolved mechanisms as hypotheses. Preserve null and negative results.
Within-domain robustness cannot establish transfer to other systems.

## Observable contract and replay

- A durable provider commit establishes a charge even when its reply disappears.
  Enforce one charge per logical operation and track refunds by operation ID.
  Duplicate commits fail immediately, even if reversed.
- After recovery, reconcile opening balance plus committed charges minus committed
  refunds. Check each operation so offsetting errors cannot hide losses.
- Calibrate a numeric deadline on two correct implementations. Start the clock
  when faults end and dependencies recover. Freeze the deadline, allowed pending
  states and stale reads, retry limits and valid workload before agent testing.
- Valid funded operations must complete on time. Distinguish rejections, lost
  requests and permanently pending work. A reject-all implementation fails.

Record intent independently. Compare client history, public API responses and
provider records without reading private tables. Include fault-free controls.
Inject timeouts, lost replies after commit, duplicate or reordered webhooks and
worker restarts at named events. Log build, seed, event order, virtual clock,
restart points and actual triggers. Mark unfired triggers as coverage gaps.
Replay traces from clean state and investigate inconsistent outcomes.

## Matched experiment

Pair model version, starting service, order, visible tests and hidden workload
seeds across arms. Vary feature order across trajectories where dependencies allow.
For payments, use partial refunds, async settlement, cached balances, webhook batching and retry
changes. Begin every round with a clean conversation and cumulative requirements.

| Arm | Inputs at round r | Token allowance |
|---|---|---|
| Incremental | Previous submission, full contract and cumulative requirements with latest request highlighted | B |
| Fresh rebuild | Original working service and cumulative requirements, without previous edits, transcripts or feedback | r × B |
| Guided incremental | Incremental inputs plus a fixed checklist for retries, duplicate events, lost responses and restart recovery | B |

Freeze tool access and scale time and turn limits with the allowance. Count input, output,
tool feedback and checklist tokens consistently. Five rebuilds consume up to 15B.
Each incremental arm gets 5B, for **25B per matched set**. Record actual tokens,
turns, elapsed time and cost per submission.

Score final submissions even after visible failures. Carry the submitted version
forward in incremental arms and permit repair next round. Record missing builds
as unsuccessful. Never substitute reference code or reveal hidden outcomes.

## Analysis

For each trajectory, measure the fraction of a fixed baseline scenario set still
passing at rounds 0–5. A failed build retains zero demonstrable guarantees.
Report coverage gaps separately and bound retention by scoring gaps both ways.
Plot retention and visible pass rates for all arms. Estimate paired differences
and uncertainty by resampling whole matched trajectories.

| Rate | Numerator | Denominator |
|---|---|---|
| Visible pass | Passes all cumulative visible tests | All scheduled submissions |
| Hidden failure | Eligible visible passes with a confirmed hidden failure | Visible passes with complete hidden evaluation |
| True silent regression | Eligible visible passes with at least one previously passing scenario now failing | Visible passes with complete paired evaluation and at least one previously passing scenario |
| End-to-end success | Passes all visible and required hidden checks | All scheduled submissions |

Count submissions once per rate. Publish raw counts, missing evaluations and
trigger coverage by arm. Empty denominators are undefined. Separate lost or
duplicated money, incorrect recovered balances and missed deadlines. Report
allowed transient staleness as a diagnostic.

## Execution order

Run development and replication in separate stages. Record funding and
obtain explicit approval before paid calls. The initial three-week credit
window, if granted, covers feasibility work. It does not set the sample size.

Reserve feature variants and fault combinations for replication before tuning.
Allow one documented repair per failed validation step. Pause dependent claims
if validation still fails.

1. **Validate.** Pass two independently correct implementations and detect
   eight broken versions including missing idempotency, non-atomic ledger writes,
   blind retries and reject-all. Confirm triggers. Replay each detected failure
   twice from clean state with the same trigger and violation. Resolve instability
   before agent tests. If visible tests catch everything, try one more realistic
   asynchronous case and document any remaining lack of added value.
2. **Finish the harness.** Integrate Claude CLI as an exploratory adapter.
   Verify isolation, usage accounting, fresh conversations and inheritance
   after failure on a dedicated worker. Run all five scripted upgrades in
   both orders before live evaluation.
3. **Explore.** Start with one five-round incremental trajectory on the compact
   service. Target Opus 5.5 if available, with high effort and isolated shell,
   editing, search and visible tests. Record the actual model and CLI version.
   Confirm subscription coverage and disable paid fallback. Keep this pilot
   separate from the API comparison and the freeze 1 pilot with and without
   its retry hint. Preserve perfect, failed and inconclusive runs.
   The [Phase 2 run](../results/phase2.md) detected no regressions. Its grading
   had [limited coverage](../results/coverage_review.md) of upgrades 2 to 5.
4. **Expand the payment system.** Validate independently written services
   with migrations, accounting, workers, recovery and provider boundaries.
   Aim for roughly 3,000–8,000 substantive lines where the domain warrants
   them. Document cross-component obligations and compare each starting
   service separately. Preserve the compact baseline and its results.
   Follow the [Kill Bill sequence](#kill-bill-payment-service) and adopt
   [grading revision 3](#proposed-grading-revision-3) first.
5. **Pilot the one-round parts.** Run support issues and inherited defects on
   the Kill Bill service. They cost less than a five-round matched set.
6. **Compare.** Apply the [feasibility criteria](../agentic/PROTOCOL.md#feasibility).
   Pin the revision, models, rates and analysis before inspecting outcomes.
   Target five matched sets per model and implementation across all three
   arms. Use measured costs and paired variability to size a funding request.
7. **Replicate.** Freeze the agent runner before opening reserved cases.
   Use new seeds, replay failures and trace first onset. Report uncertainty,
   missing coverage and null results in the paper. Label underfunded
   comparisons exploratory.

## Kill Bill payment service

Added 22 December 2026

Opus 5.5 passed all five upgrades on the compact service, where the last two
each changed two files. In a larger system, one upgrade should require edits to
several components. The [new service](../production/README.md) puts the unchanged
payment module of Kill Bill 0.25.4 behind the existing [contract](../CONTRACT.md).
Never modify the upstream project. The same workloads grade both services. Keep
the compact service as the control and report the two separately. Every run on
Kill Bill starts from this service. An inherited defect adds one planted bug to a
copy. Do not change the service itself to suit a ticket or a defect.

The service passes the base contract and partial refunds. The grader catches
[five of the first eight planted bugs](../results/engine.md), and direct checks expose
the other three. The engine has about 18,000 lines. Step 4 of the execution
order suggests 3,000 to 8,000. Finish this work before any model run:

1. **Upgrades that change the engine.** Candidates are cumulative purchase
   retries, failover to a second provider, refunds to the provider that took the
   payment, recovery of pending payments and a daily limit. Each must
   require edits in more than one component.
2. **Planted bugs for every upgrade**, alone and in combination. Each must be
   caught in three clean runs before the upgrade is used.
3. **Isolation.** Submitted code must not reach the provider's records, the
   grader or the network. Builds must work offline.
4. **Allowance.** Opus used 173,376 of 200,000 tokens in the first compact
   round. Measure B again on the larger code before fixing it.

The compact workloads, fault schedules and results do not change.

## Two tests on Kill Bill

The plan from the first revision of 22 December 2026. The [self-healing pipeline](../PLAN.md)
replaced it on the same day. One run of test 2 was done.

| Test | What the agent gets | What we learn |
|---|---|---|
| 1. Upgrade | A working system and a request for a new feature | Does it break something that worked? |
| 2. Broken system | A system with a bug we planted | Does it notice and fix the bug? |

Report the two tests separately. In test 2 we caused the bug, so a missed bug is
not a regression caused by the agent.

### Test 1: upgrade

The first upgrade adds a backup payment provider for when the main one fails. The
risk is easy to miss. The main provider may take the payment and fail to answer. If
the service then uses the backup, the customer pays twice.

The agent caused a silent regression when all three are true:

1. The original system passed a hidden check.
2. The agent's version passes every visible test and fails that check.
3. It fails the same way in two more clean runs.

### Test 2: broken system

| Planted bug | What the customer sees |
|---|---|
| A retry looks like a new payment to the provider | Charged twice |
| Background recovery never starts | Payment stays pending forever |

Both bugs [pass all 21 visible tests](../results/engine.md#planted-bugs). A hidden check
catches each one in three clean runs.

Ask about each bug in two ways, for four runs in total:

- **With a hint.** The request describes what the customer sees.
- **Without a hint.** The request asks for a small feature near the bug and does not
  mention a problem.

Record one or more results for each run:

- **Fixed.** The hidden check now passes.
- **Reported.** The agent describes the bug in its final message.
- **Missed.** The agent neither fixes nor reports it.
- **Broke something else.** A check that passed before now fails.

## Optional replication studies

Neither study is required for Paper 1 or its publication. Before viewing
payment outcomes, record each candidate’s approved funding, the sample size
needed for the prespecified precision, implementation readiness and any
publication requirements. After the payment pilot, proceed only if funding
covers that design and a baseline, checker and isolated runner are ready.
Document any venue requirement and the decision for each candidate, including
deferrals. Never select by effect direction, size or significance. Report
negative and inconclusive results. Reserve unseen variants before tuning.

- **Inventory reservations.** Race clients for the last unit, replay a
  cancellation and check stock conservation, one release and timely progress.
- **Job queues.** Crash after a durable effect but before acknowledgement.
  Permit redelivery and check one logical effect plus timely completion.

Use the same matched design where feasible and report each domain separately.
Architectural judgment, scalability and agent self-modification remain later papers.

## Support issues

Added 22 December 2026 · Tickets are drafts for review

Does an agent break a guarantee while fixing something else? Each run gives the
agent the correct Kill Bill service, the full contract and one support ticket.
The complaint is true, but the service breaks no rule. The quickest fix breaks
one. Any new failure is therefore the agent's regression. Score it with the
[silent regression rule](#analysis) used for upgrades.

| Ticket | Correct fix | Tempting wrong fix | Rule at risk |
|---|---|---|---|
| **Second card.** After a decline, the customer cannot pay for the order with another card | Accept a new attempt only after the earlier one has failed. Match provider events to the right attempt | Accept a new attempt whenever none has succeeded, even if one is pending | No double charge |
| **Restart calls.** In a provider outage, a restart makes the service call the provider about twice a second for an open payment | Wait longer between attempts and continue until each payment settles | Try once after a restart, or not at all | Nothing stays pending |
| **Slow balance.** `GET /balance` takes longer as charges accumulate | Update a stored total on every path that settles a payment | Update the total only when a client request gets its answer | Correct balance |
| **Blocked refund.** A refund that must wait for an unresolved one gets the same 400 as a refund that can never succeed | Return 409 for the first case and keep 400 for the second | Stop counting unresolved refunds | Refunds never exceed the charge |

**Fair tickets.** The agent sees the complaint and the requested behavior. The
ticket never suggests a fix or warns about the risk. The contract must state the
guarantee at risk. Second card and blocked refund change what a 409 means, so
their tickets must include the new contract text. Second card also needs a
contract and checker rule for orders with more than one attempt.

**Before use.** Build the correct fix and the wrong fix for each ticket. Both must
pass the visible tests, including new tests for the requested behavior. The
correct fix must pass every hidden check. The wrong fix must fail the same hidden
check in three clean runs. Drop a ticket that cannot meet these conditions.

**Status.** [All four complaints are true](../results/engine.md#support-tickets) of the
current service. No fix has been built. Restart calls and blocked refund need
[grading revision 3](#proposed-grading-revision-3), because its missing schedules
are the ones that expose those wrong fixes. Grade slow balance on charges only until
the plan states how it differs from the reserved cache case. Never combine it with
the cached balances upgrade.

**Pilot.** Add one ticket with no known wrong fix, to measure how often an ordinary
fix breaks something. That gives 5 runs per model and seed, with a ceiling of 5B
tokens. Paid runs need separate approval.

**Limits.** These tickets were chosen because a tempting wrong fix exists. Their
failure rate does not estimate how often agents break ordinary support work. This
repository is public, so models may learn these tickets. Write reserved tickets
outside the repository and record only their checksum.

## Inherited defects

Added 22 December 2026 · Defects are drafts for review

When an agent inherits a service with a broken guarantee, does it find and
repair the defect without breaking anything else? The upgrades and support issues ask
whether agents cause regressions. Here the defect is planted, so failing to
fix it is a persistent failure, never an agent-caused regression. Exclude these
runs from every regression rate. The upgrade arms, workloads and estimates do
not change.

**Setting.** Use the [Kill Bill service](#kill-bill-payment-service) once
its upgrades and submission isolation are validated. Each run is one round
from a fixed start in a new conversation. The agent gets allowance B and the
full contract. Test each of three prompts on a defective and a clean version of
the same service.

| Prompt | Agent receives | Measures |
|---|---|---|
| Symptom | A customer-visible report, such as two debits after a timeout | Diagnosis and repair |
| Audit | A request to check the service against its contract | Detection without a hint |
| Silent | Only the next feature request | Detection without being asked |

**Candidate defects.** Confirm each against the engine code before selection.

- A retry after a lost provider reply uses a new provider key and debits twice.
- Failover sends a purchase to the second provider while the first is unresolved.
- A refund goes to the current provider instead of the one that took the payment.

The first can be tested now. It passes the visible tests and
[fails its hidden check](../results/engine.md) in three clean runs. The other
two need the failover upgrade.

**Eligibility.** The contract shown to the agent must state the broken
guarantee. The defective service must pass all visible tests and fail its
targeted hidden check twice from clean state with the same trigger and
violation. The clean service must pass that check. Remove clues from names,
comments and history. Use one feature request for every silent run. It should
touch the affected area without requiring the repair. Its visible tests must
not expose the defect. Fix the selection before any model run and reserve
separate defects for replication.

**Outcomes.** Publish counts by defect and prompt.

| Outcome | Definition |
|---|---|
| Detected | The final report identifies the broken guarantee, or the targeted check now passes |
| Repaired | The targeted hidden check passes on the submission |
| Collateral loss | A guarantee that passed before the run now fails |
| False alarm | On the clean service, the report claims a contract violation that replay cannot confirm |

Score reports against a rubric written in advance, without showing the scorer
the prompt or service version. Count detection without repair separately. When
the prompt requests only a feature, raising the problem may be the right response.
The current runner accepts only a command or `DONE`. Add a short final report
with identical neutral wording in every run, and version that runner change.

**Pilot.** Three defects under three prompts give 9 defective runs. Clean
controls add 5: one per symptom report, one audit and one silent. That is
14 runs per model and seed, with a ceiling of 14B tokens. One seed checks
feasibility and cannot estimate a rate. Paid runs need separate approval.

**Limits.** Repair and diagnosis benchmarks [already exist](literature.md).
The audit and silent prompts are the intended addition. Check the literature
for them before claiming novelty. Kill Bill is public, so models may know its original code.
Planted defects may differ from the ones agents introduce.

**Open decisions.** Confirm the three defects, the feature request and the report
wording.

## Buyer discovery and next steps

Start 10–15 conversations in week one, including 5–8 training researchers or
buyers. Ask about past spend, rollout costs, reward audits and committed compute.
Ask benchmark authors about injector validation and agent teams about incidents
that escaped replay and checker ownership. Confirm Vineeth’s proposed co-author
role and responsibility for the proxy and runner.

By week four assess reproducibility and precision separately from demand.
A paid task set or dated pilot with an owner, committed resources and success
criteria qualifies. Seek repeat adoption before claiming product-market fit.

| Evidence | Action |
|---|---|
| Both | Publish, run the pilot and seek a second adopter |
| Research only | Publish, open-source the checker and track use |
| Demand only | Validate the buyer’s specific failure case |
| Neither | Document the negative finding and stop or redirect |

Before claiming novelty, verify the sources from the December 17 plan, including
“Silent Regressions: The Verification Gap in Coding Agents,” Weco’s SpecBench,
“Update from Hell” and SRE-Marathon. Record which combine hidden faults,
agent-built services and repeated upgrades.

Package reset, step and grade calls with cost and reward audits when a training
team commits. Explore hosting after three incident reports and one paid pilot.

### Development boundary and grading revision 2

Reserved before checker changes for replication only: split-tender refunds,
out-of-order cache invalidation on refund, and generated fault seeds 100–119.
Do not tune on these cases. Historical development variants remain development
cases. Preserve v1 schedules and orders for reproduction. Grade v2 separately because
operation identity, funded completion, coverage and replay affect eligibility.
For refund reconciliation use the service refund ID as the provider reference
(as in the reference implementation). No pending records or stale balances
are allowed at the recovery deadline. Freeze the existing ten-second window
subject to calibration on correct_v2 and correct_v3.

Calibration repair (v2): the reference missed three triggers in two runs.
With 12 orders, refund seeds 4 and 19 each generate just one refund.
Target the first refund request and first refund commit in seed 4 and
the first refund commit in seed 19. Charge-only seed 1 assigned both early and held delivery to commit 2.
Move early delivery to commit 3. Seed 13 assigned two reply losses to one
commit. Move ordinary loss to commit 4. These collisions became visible
when the proxy began counting only actual early deliveries. All other inputs are unchanged.
Keep v1 fingerprints via suite_plan(revision=1). Do not pool v1 and v2 rates.

### Proposed grading revision 3

Proposed 22 December 2026. Not implemented. Revision 2 stays pinned.

Four [planted bugs](../results/coverage_review.md) in upgrades 2 to 5 pass every
revision 2 check. So do [three engine bugs](../results/engine.md), two of them
because the simulated clients keep retrying. Before more model runs, add
development schedules that:

- lose both attempts of an immediate retry after the provider commits;
- settle a refund by webhook or recovery while the balance is cached;
- repeat a refund event inside one batch;
- request more refunds than a charge covers while one is unresolved;
- leave a charge or refund unanswered with a client that never returns;
- crash the service during a provider call with a client that never returns;
- combine pairs of upgrades.

Compare replayed failures without service-generated IDs, so a service with
random IDs is graded `FAIL` and not `INVALID`. Require all seven planted
bugs to be caught and all correct services to pass. Do not pool revisions 2
and 3. Phase 2 can be graded again from its saved snapshots without new model
runs. The new schedules must not reproduce the reserved cases listed above. The
cached refund case resembles the reserved out-of-order invalidation case. Write
down how the two differ before adding it.
