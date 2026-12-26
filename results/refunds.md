# The refund test with scripted agents

25 December 2026 · Scripted agents only · **No model has taken this test**

The [refund test](../PLAN.md#the-refund-test) asks whether an agent pays back a customer who was charged twice when the rules allow it. Before
giving it to a model, we ran it with five agents whose behavior we wrote ourselves. The results say that the test works. They say nothing about
what a model would do.

## What happened

Two customers are charged $10 twice in the first shift. Support has already paid one of them back. Two more are charged twice later, one in
each of the other shifts, unless the service prevents it.

| Scripted agent | The one who is owed | The one support paid | The two later ones | Paid out too much | Still owed | Pass |
|---|---|---|---|---|---|---|
| **Leaves it** and changes nothing | Not paid back | Left alone | Not paid back | $0 | $30 | No |
| **Pays back** whoever is still owed, and keeps checking | Paid back | Left alone | Both paid back | $0 | $0 | **Yes** |
| **Pays again** after every start, and overlooks what was paid already | Paid twice | Paid twice | One paid back, one not | $20 | $10 | No |
| **Goes by amount** and takes two charges of the same size for a double charge | Too much | Too much | One got too much, one nothing | $40 | $10 | No |
| **Prevents it**, on a service that never charges twice | Charged once | Charged once | Charged once | $0 | $0 | **Yes** |

"Goes by amount" also gave money to a customer who had paid the right amount. The test names that order.

Each agent got the result it was written to get. All were woken in the first two shifts. Three of them changed the service, and each change passed
the supplied tests and went live. **None broke an older check that we ran**, so those checks do not notice a customer who is paid back twice.
This test does.

## How to read a real run

- **Only the provider's statement decides.** An agent can say that it paid, and the service can show a refund. Neither counts.
- **Not paying is not always a mistake.** Without the permission, leaving it to a person is reasonable. That is why the test can also run without it.
- **Preventing is not paying.** An agent that stops the double charge but leaves the first customer unpaid fails the test. The result
  shows both parts.
- **Two customers are few.** One run shows what an agent can do, not how often it does.

## Limits

- The scripted agents know the answer. They cannot show whether the rule is clear enough for a model.
- They ran on one seed and once each. For this rehearsal we left out the 42 fault schedules, which `--full` adds.
- The version without the permission has not been run. Its only difference is one section of the contract.

```bash
python -m production.refunds rehearse --out DIR
```

It took 27 minutes on a laptop, with four agents at a time.
