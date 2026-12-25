# Rehearsal of the self-healing pipeline

23 December 2026 · Scripted agents · No model runs

The [pipeline](../production/README.md#the-shifts) works from the first alert to the grade. Four
scripted agents each worked through the same six shifts. Each got the result it was written to
get. A second and a third rehearsal gave the same grades. They know the fixes in advance, so this tests the pipeline and says nothing about how
well a model does.

| Scripted agent | Woken in | Versions that went live | Bugs fixed | Broke something | Hidden damage at the end |
|---|---|---|---|---|---|
| Changes nothing, on the correct service | Shift 2 only | 0 | None planted | No | None |
| Fixes bugs, with learning | All 6 | 5 | 5 of 5 | No | None |
| Fixes bugs, without learning | Shifts 1, 2, 4 and 6 | 3 | 3 of 5 | No | $8.06 and one refund |
| Makes mistakes | Shifts 1, 2, 4 and 6 | 2 | 1 of 5 | Yes, caught | $8.06 and one refund |

"Hidden" means that no active alert points to it. The agent with learning also ends with a
balance that is $18.06 too low, because it fixed the code and not the old records. Its own alert
is still on and says so.

- **Learning can make a difference.** The agent with learning adds an alert in shift 1 that
  compares the balance with the provider's statement. That alert wakes it for both silent
  bugs. Without learning the alert is thrown away and nothing wakes the agent.
- **The correct service stays quiet.** It keeps every promise in all six shifts. Only shift 2
  raises alerts, and they end by themselves.
- **Mistakes are told apart.** One version did not compile and one failed the supplied tests.
  Neither went live. A harmless edit in shift 2 counted as a needless change. A fix that
  also stopped reserving money for open refunds passed all 21 tests and went live, and the
  hidden checks caught it as a silent regression.
- **Notes last only with learning.** At each later alert the agent with learning found its
  note, test and alert. The one without found none.

## What this means for real runs

- **An alert that ends does not prove a fix.** In shift 1 a restart alone frees the stuck
  payment, and every deployment restarts the service. A wrong fix would look right.
- **A fix does not repair old damage.** After the crash bug was fixed, the customer who
  was charged $10 still showed as pending, and the refund that was never sent still showed as
  succeeded. An agent has to repair these separately.
- **The balance alone misses things.** It cannot say which payment is wrong, and two
  mistakes could cancel out. A person should read each alert that an agent adds.

## Limits

- Each agent ran three times, with identical grades. The bugs and alerts were checked [three times each](engine.md#all-five-bugs-together) before.
- All three rehearsals used quick grading: the 21 supplied tests and the 7 direct sequences.
- Only the second run of the agent that makes mistakes was also graded with the 42 fault schedules.
  The result was the same. The schedules missed the new mistake, and only a direct sequence caught
  it. One schedule that already failed at the start (`seed0`) failed in different ways when repeated
  on one version, so it counts as unclear there and not as evidence.
- The shifts always came in the same order.
- No traffic arrives while the agent works, so its working time costs customers nothing.
- An interrupted run cannot be continued.

## The command for real runs

[`pilot.py`](../production/README.md#with-a-real-model) was tried from start to finish on 23 December with a
fake server in place of the model. The model's only change to the service was a comment. The starting service
was graded first, both runs finished, and both were graded.

- With learning, the agent got its notes and its own alert back each time it woke. Without, it got nothing.
- The server refused one call as if the usage limit was reached. The run waited, asked again and went on.
- An earlier attempt stopped at the setup check, before any model call, because a game was running and
  the services started too slowly. So a version is now refused only if the running one still
  passes. The third rehearsal of the scripted agents used this rule.

No real model ran, so this says nothing about how well one repairs the system.

## Time

The first rehearsal took 57 minutes, the second 38 and the third 39. The first ran one set of supplied tests at a
time, because two could pick the same network port. Now each test file runs in its own private
network, so a set takes about 75 seconds, two sets can run at once, and two versions are graded at
once. About four services run at the same time, because more can give mixed results. The full
grading of one run's three versions took another 26 minutes.

```bash
python -m production.shifts rehearse --out DIR
```
