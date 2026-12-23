# Kill Bill payment service results

22 December 2026 · Scripted development checks · Trusted local code · No model runs

The [service](../production/README.md) runs Kill Bill's payment engine and
passes every visible test and development schedule. The grader catches five of
the first eight planted bugs. The other three pass every schedule, and only direct
checks expose them. Four later bugs are in [Kill Bill's own code](#bugs-in-kill-bills-own-code).

| Check | Result |
|---|---|
| Visible tests, base service | 12/12 |
| Visible tests, partial refunds | 9/9 |
| Base development schedules | 34/34 |
| Development schedules with partial refunds | 42/42 |
| Direct failure sequences | 6 sequences, 3/3 clean runs each |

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

## Bugs in Kill Bill's own code

Added 22 December 2026. The [self-healing pipeline](../PLAN.md) uses these four. The bugs above
that stay hidden from the visible tests are all in our wrapper.

| Bug | File | Visible tests | 42 schedules | Direct check |
|---|---|---|---|---|
| An unanswered refund takes the result of an earlier one | `PaymentRefresher` | 21/21 | Missed | Exposed 3/3 |
| Recovery stops after one check that learns nothing | `IncompletePaymentTransactionTask` | 21/21 | Missed | Exposed 3/3 |
| A payment cut off by a crash is treated as finished | `PaymentAutomatonDAOHelper` | 21/21 | Caught by 10 | Exposed 3/3 |
| A charge recovered after an outage cannot be refunded | `IncompletePaymentTransactionTask` | 21/21 | Caught by 11 | Exposed 3/3 |

The correct service kept the rule 3/3 times in the same four checks.

**What an operator would see.** Each check was run three times, with the same result each time.
A charge is $10. Final states are read after the 10 seconds that the contract allows.

| Bug | What our service says | What the provider did | Sign of trouble |
|---|---|---|---|
| Refund takes another result | Refunds of $3 and $5 both succeeded, balance $4 | Refunded $3 only | No alert. See below |
| Recovery stops | Charge pending | No charge | Pending too long |
| Crash treated as finished | Charge pending, balance $0 | Charged $10 | Pending too long. Nothing in the log |
| Recovered charge | Refund of $4 pending | No refund | Pending too long, and the log says the refund is not a valid step |

So three of the four would raise an ordinary "pending too long" alert, and the refund bug
would raise none.

**The silent bug leaves two traces** (corrected 23 December). An earlier version of this page
said that there were none.

- Its own numbers disagree. $10 less refunds of $3 and $5 is $2, but the balance says $4,
  because the first refund was taken off twice. The provider's statement says $7.
- After about a second the log gets one more warning, `Unexpected transactionStatus='SUCCESS'
  from janitor`. The correct service does not log it.

So an agent can find this bug without the statement, if it looks.

### Which alerts fire

Added 23 December 2026 with the [monitoring](../production/README.md#what-an-operator-sees). Each row was
run three times, with the same result each time.

| Service | Failure | Alert | Still on at the end | Balance minus statement |
|---|---|---|---|---|
| Correct | Service down for over 10 seconds | Service down, requests failing | No | $0 |
| Correct | Provider down for over 15 seconds | Payment pending too long | No | $0 |
| Correct | The four failures below | None | No | $0 |
| Recovery stops | Provider down for 4 seconds | Payment pending too long | Yes | $0 |
| Crash treated as finished | Crash during a charge | Payment pending too long | Yes | -$10 |
| Recovered charge | Refund after a late charge | Payment pending too long | Yes | $0 |
| Refund takes another result | Second refund gets no answer | **None** | No | -$3 |

The correct service can raise an alert during a long outage, and the alert ends by itself. An
agent woken by it should change nothing.

**One overload problem.** With five services tested at once, two unrelated checks gave mixed
results on some bugs, though not on the correct service. Repeated with less running at the same
time, one passed 12 of 12 and the other 10 of 10, for the correct service and each bug in question. With up to 15 services at once,
some did not start in time. Limit how many run together.

**Not checked.** The four bugs have not been tested together, and no agent has seen them.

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
python -m production.monitor
```

Checked with Java 21.0.13, Maven 3.9.11 and Kill Bill 0.25.4 on Linux with
four CPUs. The extracted module is byte-identical to the upstream tag.

## Not checked

- Upstream Kill Bill tests were not run on this extraction.
- Upgrades 2 to 5 are not implemented on the engine.
- Load, long runs and production databases were not tested.
