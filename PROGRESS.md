# Project progress

## Tool-using agents · 20 December 2026

The [Paper 1 plan](PLAN.md#payment-study) makes tool-using agents primary.
The [original freeze](PAYMENT_PROTOCOL.md) remains a separate control.
The new [development runner](agentic/run.py) accepts multi-file snapshots
and runs commands and grading in separate containers. The nine-module
baseline passed 12 visible tests and 34 development schedules. The
[scripted demo](results/agentic_development.md) shows how a missing feature
produces visible failures and a coverage gap.

[Phase 1 checks](results/phase1.md) cover the exploratory Claude CLI,
isolated multi-file editing, failure inheritance and both scripted orders.
The [Phase 2 live exploration](results/phase2.md) observed five visible passes
and no silent regressions in one incremental Opus 5.5 trajectory. All 344
paired checks retained their previous passes. Review task difficulty and
production realism before expanding the [study](PLAN.md#execution-order).
The subscription exploration stays separate from metered API comparisons.

## Kill Bill extraction · 21 December 2026

The [production-derived feasibility check](results/killbill.md) retained all
186 selected upstream payment tests on PostgreSQL in both exports. The
[three-module core](production/killbill/EXTRACTION.md) keeps 676 Java files.
The [hosted recovery check](results/killbill.md#hosted-recovery-check--21-december-2026)
passed two controls and two lost-reply restarts with four matching debits each.
The [settlement controls](results/settlement.md) passed 63 scripted reference
schedules. Five visibly passing regressions were detected three times each.
The changes fit in two reporting files.

The [core engine sequence](results/core-engine.md) passed the baseline,
five cumulative hosted references and a repeat of round five. The final
run reconciled six purchases and three refunds, including two lost replies.
The [hosted submission checks](results/engine-host.md) passed local isolation
tests. The grader accepted 3/3 correct submissions and caught five scripted
defects in 15/15 attempts. Live worker isolation remains unverified.
The [proposal](https://app.notion.com/p/43a4c62bd7fe812b8e1ae7527c88f4fb)
remains open. No production study or paid run has been approved.

## Grading revision 2

- [Two calibration controls](results/calibration_v2.json) passed all 34 charge
  schedules each. The slowest observed settlement was 1.37 seconds against
  the 10-second window. The base service passed 34/34 and the partial refund
  reference passed 42/42. See [schedule changes](PLAN.md#development-boundary-and-grading-revision-2).
- [Targeted validation](results/targeted_v2.md) reproduced each historical
  mutant's expected failure twice from clean state. Nine escaped visible
  tests. The reject-all fixture and equal-amount refund identity checks are
  in [the regression tests](tests_harness/test_revision.py). The original
  [442-case matrix](results/week1_validation.md) is historical v1 evidence.
- [Offline experiments](README.md#five-round-experiment) now compare adjacent
  rounds on unchanged cases and report fixed baseline retention. Scripted
  reference smoke runs passed all 15 submissions for each order (seeds 0 and 1).
  Each matched set allows 25B tokens. The [budget projection](results/budget_v2.md)
  uses seed 0 and assumed rates. No model performance or billing was measured.
- Compilation checks use the submitted bytes and classify syntax, encoding
  and compiler limit errors as failed builds. Lone surrogates remain hashable
  and countable for usage tracking even when the submission fails.
  Visible and end-to-end success use all scheduled submissions, with
  graded rates and unknown counts alongside
  ([tests](tests_harness/test_revision.py)).

## Offline payment freeze 1

- The [lock](scripts/protocol.py) uses forward slashes and LF line endings
  so Windows and Linux verify the same text. The pre-merge lock identity
  changed only for the verifier. Workloads and grading are unchanged.
- [Full development matrix](results/matrix_v2.md) passed. All 442 grades
  were valid. All 181 failing runs reproduced twice with
  matching evidence, including operation IDs. No expected trigger was missed.
  The matrix used trusted local fixtures. This is separate from the Docker checks.
- [Mock adapter and isolation checks](tests_harness/test_offline.py) cover
  the real SDK with intercepted HTTP, isolated service execution, usage
  ceilings and reset prompts. Smoke checks also cover restart and refund
  response loss. No real model or billing data was collected.
- [Synthetic analysis](results/synthetic/summary.json) and
  [plots](results/synthetic/trajectories.pdf) exercise paired resampling.
  The split tests use stubs. No reserved schedules or variants were exercised.

## Offline preparation · 19 December 2026

- [Two additional starting services](baselines/README.md) each passed 12
  visible tests and 34 development schedules on Windows and in Docker.
  The [WSL 2 rehearsal](results/docker_rehearsal.md) reproduced all 362
  matrix replays and passed 30 scripted submissions across both orders.
  A shared WSL host cannot certify a dedicated worker.
- The [reserve commitment](reproduction/inputs.json) covers two locally
  sealed feature variants. Only syntax and integrity were checked.
- [Literature review](research/literature.md), [methods draft](research/manuscript.md),
  [sponsor brief](research/sponsorship.md) and [outreach drafts](research/outreach.md)
  are ready for review. The budget scenarios are projections.

## Before live experiments

Confirm the [freeze](PAYMENT_PROTOCOL.md), model IDs, rates, account spending
limits, credits and explicit approval. Recheck isolation on the intended
live worker. Validate each independent payment baseline. Review the pilot
variance before allocating replication runs. Keep reserved variants
unseen during development.
