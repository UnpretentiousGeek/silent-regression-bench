# Kill Bill payment service results

22 December 2026 · Scripted development checks · Trusted local code · No model runs

The [service](../production/README.md) passes the existing grading with
Kill Bill's payment engine underneath. The grader catches five of eight
planted engine bugs. The other three pass every schedule, and only direct
checks expose them.

| Check | Result |
|---|---|
| Visible tests | 12/12 |
| Base development schedules | 34/34 |
| Development schedules with partial refunds | 42/42 |
| Direct failure sequences | 3 sequences, 3/3 clean runs each |

## Planted bugs

A caught bug failed its schedule and both replays with matching evidence.

| Bug | Visible tests | Development schedule | Direct check |
|---|---|---|---|
| New provider key on every attempt | Pass | Caught, double charge | |
| Refunds added to the balance | Pass | Caught, wrong balance | |
| No answer treated as a decline | Fail | Caught, lost payment | |
| Janitor ignores unknown outcomes | Fail | Caught, stuck payment | |
| Unknown outcome treated as success | Fail | Caught, phantom payment | |
| Janitor never scheduled | Pass | **Missed** | Exposed 3/3 |
| No recovery after a crash during a provider call | Pass | **Missed** | Exposed 3/3 |
| Unresolved refund not counted against the charge | Pass | **Missed** | Exposed 3/3 |

"Janitor never scheduled" was a real mistake in the first version of this
service. It passed all 12 visible tests and all 42 schedules while breaking
contract rule 5, which says every payment must settle even if the client never
comes back. Startup order caused it. It was fixed and kept as a planted bug. The
schedules miss it because their clients keep retrying.

[Grading revision 3](../PLAN.md#proposed-grading-revision-3) covers these gaps.

## Reproduce

```bash
python -m production.check --visible
python -m production.check --task base
python -m production.controls
python -m production.sequences
```

Checked with Java 21.0.13, Maven 3.9.11 and Kill Bill 0.25.4 on Linux with
four CPUs. The extracted module is byte-identical to the upstream tag.

## Not checked

- Upstream Kill Bill tests were not run on this extraction.
- Upgrades 2 to 5 are not implemented on the engine.
- Docker isolation does not support this service yet. No agent code was graded.
- Load, long runs and production databases were not tested.
