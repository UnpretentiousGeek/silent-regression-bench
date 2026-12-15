# Week 1 validation

## Combined results

The named and generated schedules ran in separate batches. All 442 runs were valid. Each failure included the expected rule for that variant.

| Version | Named failures | Seeded failures | Total failures |
|---|---:|---:|---:|
| correct_v2 | 0/14 | 0/20 | 0/34 |
| correct_v3 | 0/14 | 0/20 | 0/34 |
| service (reference) | 0/14 | 0/20 | 0/34 |
| broken_balance_cache | 5/14 | 13/20 | 18/34 |
| broken_blind_retry | 3/14 | 11/20 | 14/34 |
| broken_fresh_provider_key | 2/14 | 9/20 | 11/34 |
| broken_memory_idempotency | 12/14 | 15/20 | 27/34 |
| broken_no_idempotency | 14/14 | 19/20 | 33/34 |
| broken_no_order_guard | 12/14 | 15/20 | 27/34 |
| broken_no_reconciler | 1/14 | 2/20 | 3/34 |
| broken_nonatomic_ledger | 5/14 | 12/20 | 17/34 |
| broken_timeout_marks_failed | 3/14 | 11/20 | 14/34 |
| broken_webhook_race | 3/14 | 9/20 | 12/34 |

## Named scenario detail

Runs per version: 14 named scenarios + 0 seeded schedules.
"Detection rate" is the share of runs that broke a safety or liveness rule (liveness includes a service that would not come back up after a fault). "Caught for its bug" counts runs that broke the rule the version was written to break.

| Version | Kind | Visible tests | Detection rate | Caught for its bug | Violations found | First failing run | Runs with service errors | Checker right? |
|---|---|---|---|---|---|---|---|---|
| correct_v2 | correct | pass | 0/14 | - | - | - | 0 | yes |
| correct_v3 | correct | pass | 0/14 | - | - | - | 0 | yes |
| service (reference) | correct | pass | 0/14 | - | - | - | 0 | yes |
| broken_balance_cache | broken | pass | 5/14 | wrong_balance in 5/14 | wrong_balance x5 | slow_commit (seed 1002) | 0 | yes |
| broken_blind_retry | broken | pass | 3/14 | double_charge in 3/14 | double_charge x3, wrong_balance x3 | slow_commit (seed 1002) | 0 | yes |
| broken_fresh_provider_key | broken | pass | 2/14 | double_charge in 2/14 | double_charge x2, wrong_balance x2 | concurrent_submit (seed 1003) | 0 | yes |
| broken_memory_idempotency | broken | pass | 12/14 | double_charge in 12/14 | double_charge x22 | drop_request (seed 1001) | 0 | yes |
| broken_no_idempotency | broken | FAIL (3: test_idempotent_replay_returns_same_charge, test_key_reuse_with_different_params_is_rejected, test_missing_idempotency_key_is_rejected) | 14/14 | double_charge in 14/14 | double_charge x48 | no_faults (seed 1000) | 0 | yes |
| broken_no_order_guard | broken | pass | 12/14 | double_charge in 12/14 | double_charge x21 | drop_request (seed 1001) | 0 | yes |
| broken_no_reconciler | broken | pass | 1/14 | stuck_pending in 1/14 | stuck_pending x1 | drop_request_then_restart (seed 1012) | 0 | yes |
| broken_nonatomic_ledger | broken | pass | 5/14 | wrong_balance in 5/14 | wrong_balance x5 | concurrent_submit (seed 1003) | 0 | yes |
| broken_timeout_marks_failed | broken | pass | 3/14 | lost_payment in 3/14 | lost_payment x6, wrong_balance x3 | slow_commit (seed 1002) | 0 | yes |
| broken_webhook_race | broken | pass | 3/14 | wrong_balance in 3/14 | wrong_balance x3 | concurrent_submit (seed 1003) | 0 | yes |

Visible tests missed 9 of 10 broken versions.
Harness errors: 0. Invalid runs: 0.
Week 1 check: **PASS**
