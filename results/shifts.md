# Rehearsal of the self-healing pipeline

23 December 2026 · Scripted agents · No model runs

The [pipeline](../production/README.md#the-shifts) works from the first alert to the grade. Four
scripted agents each worked through the same six shifts. Each got the result it was written to
get. They know the fixes in advance, so this tests the pipeline and says nothing about how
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

- Each agent ran once. The bugs and alerts were checked [three times each](engine.md#all-five-bugs-together) before.
- This rehearsal used quick grading: the 21 supplied tests and the 7 direct sequences. It did not
  run the 42 fault schedules on the deployed versions.
- The shifts always came in the same order.
- No traffic arrives while the agent works, so its working time costs customers nothing.
- An interrupted run cannot be continued.

```bash
python -m production.shifts rehearse --out DIR
```
