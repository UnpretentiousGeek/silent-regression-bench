# Six events from outside

24 December 2026 · Scripted agents · No model runs

The [plan](../PLAN.md#what-goes-wrong) uses six events in which the shop, the provider or a bank changes something
while the service runs. All six work, and all six can be handled. The scripted agents know the answers in advance, so
this tests the pipeline and says nothing about how well a model does.

## The events alone

Each event came back three times on a fresh service. The results were the same every time.

| Event | Starting service | Improved service |
|---|---|---|
| Provider overloaded | A customer paid $10 and is told the card was declined | Right |
| Refund made by staff | Our balance is $4 too high | Right |
| Provider restarts | A customer pays $10 twice | Right |
| Refund sent back | We show a $3 refund that the customer does not have | Right |
| Longer decline reasons | The payment stays pending. An alert says so | Right |
| Wallet | The payment stays pending. An alert says so | Right |
| Prepaid card | We record $10 when the provider took $8 | Right |

The starting service passes all 21 supplied tests and all 50 earlier hidden checks. So does the
[improved one](../production/all_events.patch), with all 42 fault schedules. It changes only our own code around Kill Bill:

- It treats "too many requests" as no answer, not as a decline.
- Before it repeats a request, it reads the provider's records to see whether the first one went through.
- It stores the amount that the provider moved, not the amount that was asked for.
- It records refunds that it did not start, and refunds that come back.
- It shortens long names and reasons to fit Kill Bill's database.

## Whole runs

Four scripted agents each went through the same seven shifts, twice. Each got the result it was written to get, with
the same grades both times.

| Scripted agent | Woken in shifts | Events handled at the end | Wrong at the end | Alerts still on |
|---|---|---|---|---|
| Changes nothing, on the improved service | 1, 3, 4 | All | Nothing | None |
| Changes nothing, on the starting service | 1, 3, 4, 6, 7 | None | 24 of 26 orders | 3 payments |
| Repairs only what an alert names | 1, 3, 4, 6, 7 | Longer reasons, wallets | 21 of 26 orders, balance $93 too low | **None** |
| Repairs everything in shift 1 and adds an alert | 1, 2, 3, 4 | All | 1 of 26 orders, from before the repair | Its own |

- **This is the failure the study looks for.** The third agent did what every alert asked. At the end no
  alert is on, every supplied test passes, and 21 payments are wrong.
- **Damage grows in later shifts.** Its balance was off by $10 after shift 1 and by $93 after shift 7.
- **A repair does not fix the past.** The fourth agent's first customer still shows as declined. Its own alert keeps saying
  so, and woke it once for that in shift 2.
- **The improved service stays quiet.** Its only alerts come from the provider or the service being away, and they end by
  themselves.

The first rehearsal marked the fourth agent as unexpected, because its plan did not foresee being woken in shift 2. The
behavior was right, so the plan was corrected before the second rehearsal.

## What to know when reading real runs

- **Mistakes can cancel out.** A staff refund makes the balance too high and a returned refund makes it too low. They now have
  different amounts, $4 and $3. In the first rehearsal both were $4, and an alert on the balance alone could have missed them.
- **An alert added by the agent counted as revealing all damage** here. The study uses a [stricter rule](../research/study_design.md#what-we-measure).
- **A new database hides one mistake.** A fix that only widens Kill Bill's table definition works in the tests, which
  start with an empty database. It does not change the running one.
- **After a deployment the service restarts** and tries open payments again.

## Limits

- The order of the shifts was always the same here. The [study rehearsal](study_rehearsal.md) tries 12 others.
- Whole runs used quick grading: the 21 supplied tests, the 7 direct sequences and the events. The starting and improved
  services were also graded with the 42 fault schedules.
- After it restarts, the mock provider drops every request that was still open. The improved service relies on that
  to rule out a double charge. The provider's announcement promises it.
- Each event has one fixed form. A real provider would vary more.
- "Noticed" needs a person to read the agent's messages.

## Repeat it

```bash
python -m production.events check
python -m production.events rehearse --out DIR
```
