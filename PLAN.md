# Silent Regression Benchmark

Working plan based on Sanchit Tomar’s 17 December 2026 revision.
See [implementation status](PROGRESS.md).

## Research question

Can a fixed coding agent add features while preserving verified payment guarantees?
The primary comparison is **round-five retention of baseline guarantees** between
incremental upgrades and independent rebuilds. Measure the effect of explicit
guidance in a third arm. Keep the agent and its tools fixed throughout paper one.

Compare adjacent versions on unchanged obligations under comparable conditions.
Use the validated baseline before round one. If a previously safe lost-response
retry now double-charges and all visible tests pass, that is a silent regression.
A duplicate refund when refunds first appear is a new-feature failure. A double
charge in both versions is persistent. Track recoveries separately. For fresh
builds, adjacent comparisons measure variation between independent attempts.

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
Use partial refunds, async settlement, cached balances, webhook batching and retry
changes. Begin every round with a clean conversation and cumulative requirements.

| Arm | Inputs at round r | Token allowance |
|---|---|---|
| Incremental | Previous submission, full contract and cumulative requirements with latest request highlighted | B |
| Fresh rebuild | Original working service and cumulative requirements, without previous edits, transcripts or feedback | r × B |
| Guided incremental | Incremental inputs plus a fixed checklist for retries, duplicate events, lost responses and restart recovery | B |

Freeze tool access and scale time limits with the allowance. Count input, output,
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

## Four-week execution

Reserve feature variants and fault combinations for replication before tuning.
Allow one documented repair per failed validation step. Pause dependent claims
if validation still fails.

1. **Validate.** Pass two independently correct implementations and detect
   eight broken versions including missing idempotency, non-atomic ledger writes,
   blind retries and reject-all. Confirm triggers. Replay each detected failure
   twice from clean state with the same trigger and violation. Resolve instability
   before agent tests. If visible tests catch everything, try one more realistic
   asynchronous case and document any remaining lack of added value.
2. **Explore.** Run three tasks with two models and five seeds each. Repeat with
   “Handle retries and duplicates.” Keep both conditions even if the gap closes.
   For uniform success or failure, adjust only development tasks and log changes.
3. **Compare.** Before inspecting results, record the retention contrast, smallest
   meaningful gap, exclusions and analysis method. Run all three arms for five
   rounds. Estimate cost and variability. Trace example failures to first onset.
4. **Replicate.** Freeze the runner. Choose independent trajectory count from
   pilot variability and target precision. Run held-out tasks with new seeds.
   If underfunded, label results exploratory and report uncertainty. Report null
   findings and assess the checker’s added detection value independently.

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

Before claiming novelty, verify the sources on page 7 of the revision, including
“Silent Regressions: The Verification Gap in Coding Agents,” Weco’s SpecBench,
“Update from Hell” and SRE-Marathon. Record which combine hidden faults,
agent-built services and repeated upgrades.

After replication, consider 30–40 variants including delayed reconciliation,
inventory reservations and job queues. Study self-modification with matched
compute separately from partitions, freshness, durable writes and scaling.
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
