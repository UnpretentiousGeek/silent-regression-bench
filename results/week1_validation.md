# Week 1 validation

Seeded runs per version: 11 named scenarios + 20 seeds.

| Version | Kind | Visible tests | Checker runs clean | Violations found | First failing run | Checker right? |
|---|---|---|---|---|---|---|
| correct_v1 | correct | pass | 31/31 | - | - | yes |
| correct_v2 | correct | pass | 31/31 | - | - | yes |
| broken_balance_cache | broken | pass | 11/31 | wrong_balance x20 | lost_response (seed 1002) | yes |
| broken_blind_retry | broken | pass | 14/31 | double_charge x22, wrong_balance x17 | lost_response (seed 1002) | yes |
| broken_fresh_provider_key | broken | pass | 26/31 | double_charge x5, wrong_balance x5 | seed1 (seed 1) | yes |
| broken_memory_idempotency | broken | pass | 22/31 | double_charge x9 | timeout_then_restart (seed 1009) | yes |
| broken_no_idempotency | broken | FAIL (3: test_idempotent_replay_returns_same_charge, test_key_reuse_with_different_params_is_rejected, test_missing_idempotency_key_is_rejected) | 0/31 | double_charge x72 | no_faults (seed 1000) | yes |
| broken_nonatomic_ledger | broken | pass | 22/31 | wrong_balance x9 | restart_after_commit (seed 1004) | yes |
| broken_timeout_marks_failed | broken | pass | 14/31 | lost_payment x22, wrong_balance x17 | lost_response (seed 1002) | yes |
| broken_webhook_by_provider_id | broken | pass | 18/31 | lost_payment x14, wrong_balance x13 | lost_response (seed 1002) | yes |

Visible tests missed 7 of 8 broken versions.
Week 1 check: **PASS**
