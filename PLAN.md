# Silent Regression: Measuring Correctness Retention in Agent-Generated Payment System Upgrades

Paper 1 · 22 December 2026 · [Implementation status](PROGRESS.md)

## The question

When an AI coding agent works on a payment system, does it quietly break something
that used to work? "Quietly" means the tests the agent can see still pass.

We also ask whether the agent notices something that is already broken.

## Why a bigger system

We first tested Claude Opus 5.5 on a small payment service we wrote. It
[passed all five upgrades](results/phase2.md). The service was simple, and our
hidden checks [barely covered the later upgrades](results/coverage_review.md). Only
10 of the 390 grading runs exercised them.

We now use [Kill Bill](production/README.md), an open source billing system used in
production. We copied the payment part of version 0.25.4 without changing it. The
small service stays as the earlier pilot.

## The two tests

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

Both bugs [pass all 21 visible tests](results/engine.md#planted-bugs). A hidden check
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

## Keeping the test fair

- The agent sees the code, the [contract](CONTRACT.md), the visible tests and the
  request. It never sees this repository, the hidden checks or our notes on the bugs.
- The agent has no internet access while it works.
- Every run starts a new conversation with the same limits.
- Before use, the correct system must pass each hidden check. The matching bug must
  fail it in three clean runs.
- Record every run, including the ones where nothing goes wrong.
- Get approval before starting any model run.

## Order of work

1. Write the small feature request and hide the checks from the agent.
2. Run test 2. This is four runs.
3. Write the backup provider upgrade and its hidden checks.
4. Run test 1 once.
5. Read the results and plan the study for the paper.

## From first test to paper

These first runs are a pilot. They show whether the tests work. They cannot show how
often agents break things.

For the paper, repeat the same two tests with more runs, at least one more model, and
more upgrades and bugs. Give the correct system the same test 2 requests, to see how
often an agent reports a bug that is not there. Choose the number of runs before
starting them, and do not count the pilot runs.

Kill Bill and this repository are public, so a model may already know the code or the
bugs. Keep some bugs unpublished for the final study.

## Later

The [detailed plan](research/detailed_plan.md) keeps these ideas. The first tests need
none of them.

- [Support tickets](research/detailed_plan.md#support-issues) whose quickest fix breaks something
- The [five-round comparison](research/detailed_plan.md#matched-experiment) of editing, rebuilding and guided work
- [Stronger grading](research/detailed_plan.md#proposed-grading-revision-3) for the small service
- [Inventory and job queue systems](research/detailed_plan.md#optional-replication-studies)

## What changed on 22 December 2026

The plan of 20 December compared three ways of working over five upgrades. That
comparison moves to Later. The small service was too easy to show a difference, and a
simple test on a real system should come first. The small service's workloads, fault
schedules and results stay the same. Do not combine them with Kill Bill results.
