# Project progress

## Paper 1 scope · 18 December 2026

Only the [payment study](PLAN.md#payment-study) is required. The evidence below
comes from harness validation and scripted controls. Complete v2 replay, freeze
the analysis plan, validate the live adapter and run the approved payment pilot
before allocating engineering resources to [optional replication studies](PLAN.md#optional-replication-studies).
Record feasibility criteria before viewing outcomes. Report null results.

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
  Visible and end-to-end success
  use all scheduled submissions, with graded rates and unknown counts alongside
  ([tests](tests_harness/test_revision.py)).

## Before live experiments

Run the full validation matrix and full trajectories on isolated infrastructure.
Test a live adapter offline for conversation resets, tool boundaries, billed
usage and time limits. Confirm prices and spending approval. Record the minimum
meaningful difference, exclusions and analysis method before comparisons.
Keep the [replication cases](PLAN.md#development-boundary-and-grading-revision-2)
held out and use pilot variance to size the study.
