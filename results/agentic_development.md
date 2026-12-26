# Tool-using payment harness checks

20 December 2026 · Scripted development checks on WSL 2

The [modular service](../agentic/service/) has 468 lines across nine Python
files, compared with 386 lines in the original. It stores intents, a journal,
postings and pending reconciliation work in a single SQLite database.
A provider response, webhook or recovery worker can finalize a charge.
A single transaction updates its state, records the winning source, creates
a posting on success and removes the job. The service is derived from the
original. It is still a compact baseline.

## Results

| Check | Evidence |
| --- | --- |
| Isolated modular baseline | Passed all 12 visible tests and 34 development charge schedules |
| [Migration and recovery](../tests_harness/test_agentic_service.py) | Repeated startup, duplicate finalization and transaction rollback passed |
| [Editing container](../tests_harness/test_agentic_workspace.py) | The editor changed a test to fail during collection. The independent grader still ran and passed all 12 original tests |
| [Scripted upgrade](../agentic/run.py) | Created a module, imported it from the entry point, passed the health test and submitted on turn two |
| Trusted evaluation of that upgrade | Eight visible failures. The original no-fault charge check passed. The missing refund never fired the lost-response trigger. The result was a coverage gap with no eligible silent regression |
| [Trajectory tests](../tests_harness/test_agentic_run.py) | Stubbed editing and grading checked all 15 round starts, conversation resets, matched allowances and failure inheritance |
| Original [development matrix](matrix_v2.md) | 442 valid cases and 362 matching replays across the original fixtures |

Reproduce the editor and negative control with the [Docker commands](../research/earlier_experiments.md#tool-using-payment-agents).
For the baseline, run the following from the same environment.

```bash
SRB_ISOLATE=1 python - <<'PY'
from agentic.run import baseline, grade
report = grade(baseline(), (), full=True)
assert report["outcome"] == "PASS"
assert report["visible_passed"] == 12 and len(report["runs"]) == 34
PY
```

The rehearsal used trusted scripts on a shared machine. Full multi-round
agent trajectories, independent larger services, dedicated-worker isolation
and actual model usage remain unverified. The [cost tests](../tests_harness/test_agentic_cost.py)
use synthetic numbers. No reserve or model evaluation was run.
