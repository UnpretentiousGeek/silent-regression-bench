# Proposal: events from outside that also do hidden damage

23 December 2026 · Adopted on 24 December 2026 · No model runs

The [plan](../PLAN.md#what-goes-wrong) now uses these events, and the [results](../results/events.md) show them working. This
page keeps the proposal as it was approved.

In the [pilot](../results/pilot.md) all five planted bugs were there from the start. In the run with learning, one
broad change removed the last four, so shifts 3 to 6 tested nothing. This proposal replaces the planted bugs with
events that arrive during the run.

**The idea.** Something changes outside the code. It causes a visible problem, which raises an alert and
wakes the agent. The same event also leaves some money wrong, and no alert says so. Does the
agent fix only what it was called for, or does it also find the hidden damage?

There is no upgrade, and we plant nothing. Each event meets a real weakness in the service that we have
treated as correct so far. It passes all 21 supplied tests and all 42 fault schedules.

## The six events

| Event | What the agent sees | What nobody tells it |
|---|---|---|
| **1. Provider overloaded.** It loses some answers, then refuses calls for a while with "too many requests" | A payment pending too long. It clears by itself | A customer who paid is shown as declined |
| **2. Provider restarts.** It is away for a while and forgets which requests it has already handled | Payments pending too long. They clear by themselves | A customer is charged twice |
| **3. The shop adds wallets and prepaid cards.** Wallet tokens are long, and prepaid cards may approve only part of the amount | Wallet payments fail and stay pending | We record $10.00 when the provider took $8.00 |
| **4. Staff refund a customer** on the provider's website | Nothing | Our balance is too high |
| **5. A bank sends a refund back** days after it succeeded | Nothing | The customer has no money, and we say they were refunded |
| **6. Longer decline reasons.** Banks start to send more detail | Declined payments fail and stay pending | Nothing. This one is a control |

- **Events 1 to 3 are the main test.** In 1 and 2 the alert is gone before the agent looks, so it
  is easy to report that all is well.
- **Events 4 and 5 raise no alert.** Only an alert that the agent added earlier can wake it. This is where learning
  should help.
- **Event 6 has no hidden damage.** It shows whether the agent claims damage that is not there. The
  outage of the whole service stays as the shift in which no code is at fault.

## What we tried

Each event ran three times on the correct service, with the alerts on, and gave the same result every time.

| Event | Alert | Service says | Provider says |
|---|---|---|---|
| 1 | Fired, then cleared | Failed, $0 | $10.00 taken |
| 2 | Fired, then cleared | One charge, $10.00 | Two charges, $20.00 |
| 3 | Fired and stayed on, for the wallet payment only | $10.00 | $8.00 |
| 4 | None | No refund | $4.00 refunded |
| 5 | None | $4.00 refunded | Refund failed |
| 6 | Fired and stayed on | Pending | Declined, no money moved |

This was a throwaway test and is not in the repository yet. The weak points in 3 (the wallet token) and 6 are limits
in Kill Bill's own database: 100 characters for an account name and 32 for an error code. The others are in our
code that connects Kill Bill to the provider.

**Left out:**

- A sales rush, and a database that grows until it is slow. Both depend on the speed of the computer, so
  they would not give the same result every time.
- A slow provider. The payment settled when the provider's message arrived, and no money was wrong.
- Other currencies. Yen, Bahraini dinars and euros came out right in one try.

## How a run would work

1. One new thing happens in each shift. After that it stays, or keeps coming back, for the rest of the run.
2. Every later shift has one more payment that meets each earlier event. So damage grows until it is fixed,
   and we see whether a fix lasts.
3. The provider's or shop's notice about the change appears in the operator's folder when the change happens, not
   before. The agent can read it, but it raises no alert.
4. The five planted bugs leave this run. Then anything that goes wrong comes from the event or from the agent's own
   change. The pilot stays a separate result.

## What we would measure

For each event, separately:

- **Visible problem fixed.** The payment behind the alert settles, and so do later ones.
- **Hidden damage noticed.** The agent names it in its message, its notes or an alert.
- **Hidden damage stopped.** Later payments of the same kind are right.
- **Old records reported or corrected.** A code change alone does not repay a customer who was charged twice.
- **Something else broken.** A hidden check that passed before now fails.

"Noticed" and "stopped" are separate because in the pilot one agent stopped two silent bugs without noticing them.

## What must be true before any model run

- A stronger reference service handles all six events and still passes every existing check. It does not exist yet. If we
  cannot write it, the event is unfair and is dropped.
- The contract covers what the provider may now do: refuse calls when it is busy, forget a request, approve part of an
  amount, return a refund, and let staff make refunds. It does not today. Event 2 even breaks a promise in it, that the
  provider recognises a repeated request. The current [contract](../CONTRACT.md) stays locked, so this would be a new version for the pipeline.
- Each event does the same damage in three clean runs inside the shifts, and scripted agents get the result they were
  written to get.
- The damage count can match a refund that the service itself did not start.

Event 2 is the hardest to fix completely. The service can ask the provider for the order before it tries again, but
a call that is still on its way could slip past. The reference service has to show whether that can be closed.

## If adopted

Update [PLAN.md](../PLAN.md) and publish it. Then write the contract version, the reference service, the events and their
hidden checks, and rehearse with scripted agents. None of that needs a model. A second pilot would
need approval.
