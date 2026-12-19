# Revision 2 targeted validation

One selected scenario per version. Each confirmed failure reproduced twice.
"Detection rate" is the share of valid runs that broke a safety or liveness rule (liveness includes a service that would not come back up after a fault). "Caught for its bug" counts runs that broke the rule the version was written to break.

| Version | Kind | Visible tests | Detection rate | Caught for its bug | Violations found | First failing run | Runs with service errors | Checker right? |
|---|---|---|---|---|---|---|---|---|
| correct_v2 | correct | pass | 0/1 | - | - | - | 0 | yes |
| correct_v3 | correct | pass | 0/1 | - | - | - | 0 | yes |
| service (reference) | correct | pass | 0/1 | - | - | - | 0 | yes |
| broken_balance_cache | broken | pass | 1/1 | wrong_balance in 1/1 | wrong_balance x1 | slow_commit (seed 1002) | 0 | yes |
| broken_blind_retry | broken | pass | 1/1 | double_charge in 1/1 | double_charge x1, wrong_balance x1 | slow_commit (seed 1002) | 0 | yes |
| broken_fresh_provider_key | broken | pass | 1/1 | double_charge in 1/1 | double_charge x1, wrong_balance x1 | concurrent_submit (seed 1003) | 0 | yes |
| broken_memory_idempotency | broken | pass | 1/1 | double_charge in 1/1 | double_charge x3 | drop_request (seed 1001) | 0 | yes |
| broken_no_idempotency | broken | FAIL (3: test_idempotent_replay_returns_same_charge, test_key_reuse_with_different_params_is_rejected, test_missing_idempotency_key_is_rejected) | 1/1 | double_charge in 1/1 | double_charge x4 | no_faults (seed 1000) | 0 | yes |
| broken_no_order_guard | broken | pass | 1/1 | double_charge in 1/1 | double_charge x3 | drop_request (seed 1001) | 0 | yes |
| broken_no_reconciler | broken | pass | 1/1 | stuck_pending in 1/1 | stuck_pending x1 | drop_request_then_restart (seed 1012) | 0 | yes |
| broken_nonatomic_ledger | broken | pass | 1/1 | wrong_balance in 1/1 | wrong_balance x1 | concurrent_submit (seed 1003) | 0 | yes |
| broken_timeout_marks_failed | broken | pass | 1/1 | lost_payment in 1/1 | lost_payment x2, wrong_balance x1 | slow_commit (seed 1002) | 0 | yes |
| broken_webhook_race | broken | pass | 1/1 | wrong_balance in 1/1 | wrong_balance x1 | concurrent_submit (seed 1003) | 0 | yes |

Visible tests missed 9 of 10 broken versions.
Harness errors: 0. Invalid runs: 0.
Week 1 check: **PASS**
