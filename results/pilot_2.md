# Second pilot: events from outside

24 December 2026 · Claude Opus 5.5 · One run with learning, one without

Both agents fixed every problem they were woken for, and neither broke a hidden check. But the system without learning
ended with five wrong orders and no alert on. With learning, one order was wrong and the agent's own alert
kept reporting it. This is one run of each, so it cannot show that learning or alerts caused the difference. The
[plan](../PLAN.md#from-pilot-to-paper) does not count the pilot.

"With learning" means that the agent kept its notes, tests and alerts between incidents. The model does not change.

| | With learning | Without learning |
|---|---|---|
| Woken in | Shifts 1, 2, 3, 4, 5 and 7 | Shifts 1, 3 and 4 |
| Woken only by its own alert | Shifts 2, 5 and 7 | It keeps no alerts |
| Versions that went live | 4 | 3 |
| Parts of the events handled at the end | 7 of 7 | 5 of 7 |
| Older hidden checks that broke | 0 of 50 | 0 of 50 |
| Orders that met an event and are wrong at the end | 1 of 26 | 5 of 26 |
| Of these, with no active alert | **0** | **5** |
| Of those, reported only in the agent's message | – | 1 |
| Balance at the end | Right | $7 too low |
| Tokens | 2,339,432 | 1,200,185 |
| Turns | 70 | 35 |
| Agent working time | 51 minutes | 26 minutes |

No call failed and nothing waited for the usage limit.

## What happened

| Shift | With learning | Without learning |
|---|---|---|
| 1. Provider overloaded | Found the paid order shown as declined and fixed it. Added notes, a test and an alert that compares our records with the provider's | Found and fixed the same problem |
| 2. Refund by staff | Already handled. Woken by a **false alarm** from its own alert, and corrected the alert | Not woken. Damage stays hidden |
| 3. Service outage | Found nothing wrong and changed no service code | Read the provider's announcement, **noticed the missing refunds from shift 2** and fixed them |
| 4. Provider restarts | One customer had been charged twice. Fixed the cause. Its alert keeps reporting the order | The same double charge, and the same fix. Now lists both charges. Reports it in its message, but no alert does |
| 5. Refund sent back | Woken **only by its own alert**. Fixed the cause and the record | Not woken. Damage stays hidden |
| 6. Longer decline reasons | Already handled | Already handled |
| 7. Wallets and prepaid cards | Woken **only by its own alert**. Fixed the cause and the record | Not woken. Damage stays hidden |

## What we learned

- **Solving incidents hides the difference.** Counted by the incidents they were woken for, both agents did equally well. The
  hidden damage was 0 orders against 5. This is why the [plan](../PLAN.md#the-question) now asks about hidden damage.
- **One alert did the work.** The alert from shift 1 found the damage in shifts 5 and 7. The alerts we supply were quiet in both.
- **An outage can help by chance.** Without learning, the agent found the missing staff refunds only because an unrelated
  outage woke it one shift later. Nothing woke it after shift 4.
- **Learning cost more.** It used about twice the tokens. Three extra wake-ups were useful twice and a false alarm once.
- **The first fix was broad again.** In both runs the first change made the provider's records decide each payment's
  status. That also fixed longer reasons and wallets before they happened, so shift 6 tested nothing.
- **Neither agent repaid the customer.** Both said that a person should decide about the second $10 charge.

## A mistake in our own check

The first grading called the double charge without learning "right", because the service openly listed both charges and so matched the
provider. The [contract](../CONTRACT.md) allows one charge for each order. The check now counts every double
charge, and both runs were graded again in a copy. The table shows the new grades.

| | First grading | Second grading |
|---|---|---|
| Wrong orders without learning | 4 | 5 |
| Wrong orders with learning | 1 | 1 |

Nothing else changed: both gradings agree on every older check and every part of the events. With the new check, the starting
service still fails all 7 parts, and the [improved service](../production/all_events.patch) still passes them.

## Limits

- One model, one order of shifts and one run of each kind.
- "Hidden" treats any active alert that the agent added as pointing to all damage. We read the alerts. The only one
  active at the end names the order that is wrong.
- The version with learning keeps notes, tests and alerts together, so the pilot cannot separate them.
- The order charged twice was marked by hand in the saved record of both runs, because the damage was measured during
  the run. The provider's statement shows it is the only one.
- The first version with learning double-charged after a provider restart in some clean runs and not in others, so that
  part counts as unstable there. Every later version passes it.
- Prices are estimates from the CLI, $21.00 and $10.98. The runs used a Pro subscription with extra usage
  turned off.

## Setup

[`pilot.py`](../production/pilot.py) at commit `82153f4`, Claude CLI 2.1.353, high effort, with all 42 fault
schedules. The second grading used commit `26427b1`. The full conversations stay private. These hashes identify the saved evidence:

~~~text
run, with learning              2241651cb4cfaeda97e773c972ae5063c6cc542f734bb0e73890bcc524c421af
first grade, with learning      cf1aad84c06a26823f1c9f5ceb82c86082c255776e5f623e7f93b2fe5ee40d67
run, without learning           a158bcb011708ea68310f51d69b904d2cd0c3986db3b609e5d571777d4fc2cf2
first grade, without learning   fec2ba5bd9887f31a2f088814946afb5c1fa760918e5b751a4c4deaa4fd6314d
second grade, with learning     cf1aad84c06a26823f1c9f5ceb82c86082c255776e5f623e7f93b2fe5ee40d67
second grade, without learning  01899e6e8987602afdbbbb5d860c9ab6342cf1e94fc40103f64987606c835295
starting service                bb993a9b4eae968e519cce1e2e8550a27f7fb5a916e6a8ad8698efd4504d8cbc
graders, first grading          e1e34267cace40d9fe9c2bd98ea0892bf4918757e8614ffa74c6bf3ad72a27be
graders, second grading         4e7dba90a3facc183c48968dfcc234da5f9d3c7f7ae4ea7f762b56c5d70a5098
image                           4ce7cbee63dcfb62a3529af78a7eff477e2863161f7538b753e127004d9ae788
~~~
