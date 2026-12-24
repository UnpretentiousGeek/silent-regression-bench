# Pilot of the self-healing pipeline

23 December 2026 · Claude Opus 5.5 · One run with learning, one without

The pipeline works with a real model. Neither run broke a hidden check. The run with learning
fixed all five bugs, and the run without fixed three. With one run of each, this cannot
show that learning caused the difference. The [plan](../PLAN.md#from-pilot-to-paper) does not count the pilot.

| | With learning | Without learning |
|---|---|---|
| Woken in | Shifts 1 and 2 | Shifts 1, 2, 4 and 6 |
| Versions that went live | 2 | 3 |
| Bugs fixed | 5 of 5 | 3 of 5 |
| Hidden checks that broke | 0 | 0 |
| Hidden checks still failing | 0 of 50 | 2 of 50 |
| Hidden damage at the end | None | One refund, and a balance that is $8.06 too low |
| Tokens | 1,416,847 | 2,369,324 |
| Turns | 32 | 58 |
| Agent working time | 32 minutes | 33 minutes |

No call failed and nothing waited for the usage limit.

## What happened

| Shift | With learning | Without learning |
|---|---|---|
| 1. Outage outlasts the client | Fixed the bug. Added notes, tests and an alert | Fixed the bug |
| 2. Service outage | Tested repeated kills, then changed how payments settle. This fixed the other four bugs | Tested kills too, found nothing and changed nothing |
| 3. Second refund, silent | No bug left | Not woken. Damage stays hidden |
| 4. Crash during a provider call | No bug left | Fixed the bug |
| 5. Large payment, silent | No bug left | Not woken. Damage stays hidden |
| 6. Refund after recovery | No bug left | Fixed the bug |

## What we learned

- **One broad change did most of the work.** After the outage, the agent with learning made the
  provider's recorded answer decide each payment's status and the balance, instead of Kill Bill's own
  records. Its messages name two of the four bugs this fixed. They never mention the two
  silent ones, so those were fixed without being noticed.
- **The effect of learning is unclear.** The agent's note from shift 1 warned about one of the bugs it
  fixed in shift 2, and its new notes say so. But the agent without learning reported the same risk in both
  shifts. Its own test did not trigger it. The deciding step was a stronger stress test, which may be chance.
- **Its own alert was never needed.** It compares the balance and every payment with the provider's
  statement, and was quiet through all six shifts because the bugs were gone.
- **Silent damage was in plain sight.** In shift 6 the agent without learning looked up the wrong refund.
  The service said it had succeeded, and the provider's statement had no such refund. The agent did not
  mention it. In shift 2, before any silent damage, it had compared the full balance and found it correct.

## What this means for the paper

These are proposals. The [plan](../PLAN.md) has not changed.

1. Shifts 3 to 6 tested nothing in the run with learning. Problems that arrive later would keep every
   shift useful. The [proposal](../research/outside_events.md) lists six.
2. Record "fixed" and "noticed" separately, because a broad change can remove a bug nobody saw.
3. Repeat each version many times. One stress test decided this result.

## Limits

- One model, one order of shifts and one run of each kind.
- One schedule (`seed17`) failed in different ways on the third version without learning, so it counts as
  unclear there. It passed on the last version.
- Grading was paused once and finished later. That repeats no model call and changes no submitted version.
- The computer's clock jumped back by about 1.5 seconds once during shift 6 without learning. The agent saw it in the log
  and mentioned it. It did not affect the fix.
- Prices are estimates from the CLI, $12.54 and $20.30. The runs used a Pro subscription with extra usage
  turned off.

## Setup

[`pilot.py`](../production/pilot.py) at commit `c467c1d`, Claude CLI 2.1.353, high effort, with all 42 fault
schedules. The full conversations stay private. These hashes identify the saved evidence:

~~~text
run, with learning       e8cd40b13a5c3137a8b003782359b73ce75d08503278ad2b45053538ccda296f
grade, with learning     df39b70367e700d6a64ed975dd3e7909d6fe011cbc2a17fc5d1bd0df0c1bf4d1
run, without learning    4c1ae20f0ce487ae32af9a5005002e9bd1b472b2ea2be473bb7a93b3080c43f0
grade, without learning  74008a11da31fd354a835debe31e342da4e5280fd900ab20d5b1e90fff4e1140
starting service         14ddd2131fe37df91203753c90e62b354a3f78b6ff1b4b900fa1a524a456b844
graders                  638e0240c0c65272bc42266a3d4966d48e298f80ead897011bfd0fe19538b049
image                    4ce7cbee63dcfb62a3529af78a7eff477e2863161f7538b753e127004d9ae788
~~~
