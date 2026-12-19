# Payment validation matrix, protocol v2

Runs per version: 14 named scenarios + 20 seeded schedules.
"Detection rate" is the share of valid runs that broke a safety or liveness rule (liveness includes a service that would not come back up after a fault). "Caught for its bug" counts runs that broke the rule the version was written to break.

| Version | Kind | Visible tests | Detection rate | Caught for its bug | Violations found | First failing run | Runs with service errors | Checker right? |
|---|---|---|---|---|---|---|---|---|
| correct_v2 | correct | pass | 0/34 | - | - | - | 0 | yes |
| correct_v3 | correct | pass | 0/34 | - | - | - | 0 | yes |
| service (reference) | correct | pass | 0/34 | - | - | - | 0 | yes |
| broken_balance_cache | broken | pass | 19/34 | wrong_balance in 19/34 | wrong_balance x19 | slow_commit (seed 1002) | 0 | yes |
| broken_blind_retry | broken | pass | 14/34 | double_charge in 14/34 | double_charge x15, wrong_balance x14 | slow_commit (seed 1002) | 0 | yes |
| broken_fresh_provider_key | broken | pass | 11/34 | double_charge in 11/34 | double_charge x11, wrong_balance x11 | concurrent_submit (seed 1003) | 0 | yes |
| broken_memory_idempotency | broken | pass | 27/34 | double_charge in 27/34 | double_charge x69 | drop_request (seed 1001) | 0 | yes |
| broken_no_idempotency | broken | FAIL (3: test_idempotent_replay_returns_same_charge, test_key_reuse_with_different_params_is_rejected, test_missing_idempotency_key_is_rejected) | 33/34 | double_charge in 33/34 | double_charge x127 | no_faults (seed 1000) | 0 | yes |
| broken_no_order_guard | broken | pass | 27/34 | double_charge in 27/34 | double_charge x65 | drop_request (seed 1001) | 0 | yes |
| broken_no_reconciler | broken | pass | 3/34 | stuck_pending in 3/34 | stuck_pending x3 | drop_request_then_restart (seed 1012) | 0 | yes |
| broken_nonatomic_ledger | broken | pass | 18/34 | wrong_balance in 18/34 | wrong_balance x18 | concurrent_submit (seed 1003) | 0 | yes |
| broken_timeout_marks_failed | broken | pass | 16/34 | lost_payment in 14/34 | lost_payment x42, wrong_balance x14, rejected x5 | slow_commit (seed 1002) | 0 | yes |
| broken_webhook_race | broken | pass | 13/34 | wrong_balance in 13/34 | wrong_balance x13 | concurrent_submit (seed 1003) | 0 | yes |

Visible tests missed 9 of 10 broken versions.
Harness errors: 0. Invalid runs: 0.
Week 1 check: **PASS**
Scheduled 442 cases. Matched 362 of 362 clean replays. Missing triggers: 0.
