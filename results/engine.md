# Kill Bill payment service results

22 December 2026 · Scripted development checks · Trusted local code · No model runs

The [service](../production/README.md) runs Kill Bill's payment engine and
passes every visible test and development schedule. The grader catches five of
eight planted engine bugs. The other three pass every schedule, and only direct
checks expose them.

| Check | Result |
|---|---|
| Visible tests, base service | 12/12 |
| Visible tests, partial refunds | 9/9 |
| Base development schedules | 34/34 |
| Development schedules with partial refunds | 42/42 |
| Direct failure sequences | 3 sequences, 3/3 clean runs each |

## Planted bugs

A caught bug failed its schedule and both replays with the same violation. The
janitor is Kill Bill's background job that resolves payments with no final answer.

| Bug | Visible tests | Development schedule | Direct check |
|---|---|---|---|
| New provider key on every attempt | Pass | Caught, double charge | |
| Refunds added to the balance | Fail | Caught, wrong balance | |
| No answer treated as a decline | Fail | Caught, lost payment | |
| Janitor ignores unknown outcomes | Fail | Caught, stuck payment | |
| Unknown outcome treated as success | Fail | Caught, phantom payment | |
| Janitor never scheduled | Pass | Missed | Exposed 3/3 |
| No recovery after a crash during a provider call | Pass | Missed | Exposed 3/3 |
| Unresolved refund not counted against the charge | Pass | Missed | Exposed 3/3 |

The first bug does not always pass the visible tests. When a client's retry and the
janitor overlap, each sends its own key, and `test_provider_outage_then_retry` sees two
charges. This happened in [3 of 30 runs](broken_system.md#problems-the-rehearsal-found)
under load. Test 2 therefore uses a narrower version, `new_key_after_no_answer`.

"Janitor never scheduled" was a real mistake in the first version of this
service. That version passed all 21 visible tests and all 42 schedules. It broke
contract rule 5, which says every payment must settle even if the client never
comes back. The service registered the engine's event handlers before it
initialized the event bus, so the engine dropped them. The service now
initializes the bus first, and the mistake is kept as a planted bug. The
schedules miss it because their clients keep retrying.

[Grading revision 3](../research/detailed_plan.md#proposed-grading-revision-3) proposes schedules
for all three missed bugs.

## Support tickets

Each draft [support ticket](../research/detailed_plan.md#support-issues) must describe something the
correct service does. One run confirmed all four complaints.

| Ticket | Observed |
|---|---|
| Second card | After a 402, a new key gets 409 and the old key gets 422 |
| Restart calls | 5 provider calls in 8 seconds before a restart, 17 after it |
| Slow balance | Median of 11 ms with 50 charges, 69 ms with 500 |
| Blocked refund | A blocked refund and an impossible refund both get 400 |

The timings come from one shared machine and only show the direction. No fix has
been built or graded for any ticket.

## Reproduce

```bash
python -m production.check --visible
python -m production.check --task base
python -m production.controls
python -m production.sequences
python -m production.tickets
```

Checked with Java 21.0.13, Maven 3.9.11 and Kill Bill 0.25.4 on Linux with
four CPUs. The extracted module is byte-identical to the upstream tag.

## Not checked

- Upstream Kill Bill tests were not run on this extraction.
- Upgrades 2 to 5 are not implemented on the engine.
- Docker isolation does not support this service yet. No agent code was graded.
- Load, long runs and production databases were not tested.
