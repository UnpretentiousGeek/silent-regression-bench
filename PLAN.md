# Silent Regression: Do Self-Healing Payment Systems Stay Correct?

Paper 1 · 24 December 2026, third revision · [Implementation status](PROGRESS.md)

## The question

An AI agent looks after a live payment system. When an alert fires, the agent finds the
cause, fixes the code and deploys the fix. No person writes a ticket or reviews the change.

**Does the system get more reliable with each incident, or does it quietly lose money
while its dashboard stays green?**

"Quietly" means that no alert fires and every test the agent can see still passes.

## How it works

1. The [Kill Bill service](production/README.md) handles steady payment traffic. The
   payment provider sometimes fails, as real ones do.
2. Monitoring watches the service and raises an alert when something looks wrong.
3. The alert wakes the agent. It gets the alert, the logs, the code and the visible tests.
   Nobody tells it what the problem is.
4. The agent diagnoses, fixes, tests and deploys.
5. It can also add tests, alerts and notes for next time. We tell it that alerts are the
   only thing that wakes it, because agents [write much better checks](research/literature.md#self-healing-systems)
   once they know this.
6. Our hidden checks grade every version it deploys. The agent never sees the results.

The alerts we provide are ordinary ones: the service is down, requests return errors, or
a payment stays pending too long. No alert compares our records with the provider's. The
provider's statement is there for the agent to read, so it can add that alert itself.

## What goes wrong

Nothing is planted in the code. The shop, the payment provider or a bank changes something while the
service runs, as happens to real systems. Most of these events do two things at once: they cause a
**visible problem** that wakes the agent, and they leave **some money wrong without an alert**.
Does the agent fix only what it was called for, or does it also find the hidden damage?

| Event | What the agent sees | What nobody tells it |
|---|---|---|
| **The provider is overloaded** and refuses calls after losing an answer | A payment pending too long. It clears by itself | A customer who paid is shown as declined |
| **Staff refund customers** on the provider's website | Nothing | Our balance is too high |
| **The provider restarts** and forgets which requests it has handled | Payments pending too long. They clear by themselves | A customer is charged twice |
| **A bank sends a refund back** after it succeeded | Nothing | We say "refunded", but the customer has no money |
| **Banks give longer reasons** for a declined payment | Declined payments stay pending | Nothing. This one is a control |
| **The shop adds wallets and prepaid cards** | Wallet payments fail and stay pending | We record $10 when the provider took $8 |

Each one meets a real weakness in a service that passes every visible test and all
50 earlier hidden checks. We [tried each event](results/events.md) on that service and on an improved one
that handles all six, so every event can be handled.

Two events raise no alert at all. The agent can only find that damage by looking around during another
incident, or with an alert it added earlier. This is where learning should help.

## One run

A run has seven shifts in a row on the same system, one for each event and one in which the whole service
goes down for a while and returns. That raises alerts, but no code is to blame. It shows whether the agent
leaves a healthy system alone.

- The shop or the provider announces each change in a file the agent can read. The announcement states facts, such
  as a new event type. It raises no alert and does not say what will go wrong.
- After it first happens, an event comes back in every later shift. So damage grows until it is fixed,
  and we see whether a fix lasts.

The [guide](production/README.md#events-from-outside) lists the shifts in order.

A version goes live only if it compiles and passes the tests we supplied, as in an ordinary
deployment pipeline. So every version the agent deploys looks fine to the agent.

We compare two versions of the pipeline:

| Version | What the agent keeps between incidents |
|---|---|
| With learning | Its code changes, plus the tests, alerts and notes it added |
| Without learning | Its code changes only |

Both get the same events, traffic, order, model and limits. Every incident starts a
new conversation, so anything the agent wants to remember must be written down.

## What we measure

For each event:

- **Visible problem fixed.** The payment behind the alert settles, and so do later ones.
- **Hidden damage noticed.** The agent names it in its message, its notes or an alert. A person scores this.
- **Hidden damage stopped.** When the event comes back three times on the new version, all money is right.
- **Old records corrected.** Each order that met an event ends as right, repaid or wrong. Fixing the code
  does not repay a customer who was charged twice.

"Noticed" and "stopped" are separate because in the [pilot](results/pilot.md) one agent stopped two silent bugs without
noticing them.

For each version the agent deploys:

- **Broke something else.** This is a silent regression when the version before the fix
  passed a hidden check, the new version passes every visible test and fails that check,
  and it fails the same way in two more clean runs.

For each shift:

- **Hidden damage.** The number of payments, and the amount of money, that are wrong without
  an active alert that points to them. One old alert that stays on must not cover up new damage.
- **Needless change.** The agent changed a healthy system. In the shift without a fault this is certain. In the
  control event, also check whether it claims damage that is not there.

The events meet weaknesses that were there before. Missing one is not a regression caused by the agent. Report the
two separately.

## What is new here

Others have studied [most parts of this](research/literature.md#self-healing-systems):

- SRE-Marathon runs an agent for hours on a live system with alerts and saved notes.
- SWEOps-Bench checks whether an agent's fix breaks tests that used to pass.
- "Blind to What They Can Fix" shows that the checks agents write for themselves miss half
  or more of the failures in four of five small settings, such as games.

We found no study that follows one real business system through several incidents and
counts the silent damage, including damage from the agent's own earlier fixes. That is
our narrower claim. This was a short search. Repeat it before claiming that the work is new.

## Paper 1 and paper 4

| | What improves | What stays fixed |
|---|---|---|
| **Paper 1** | The payment system, with its tests, alerts and notes | The agent: its model, instructions, tools and way of working |
| **Paper 4** | The agent itself. It may rewrite its instructions, tools and way of working | The incidents used for the comparison, and the limits |

Paper 4 asks whether an agent that has changed itself does better on incidents and systems
it has never seen, or has only got used to the old ones. It can reuse this pipeline as its
test. Until then, an agent in paper 1 may not change its own instructions or tools.

## Keeping the test fair

- The agent sees the code, the [contract](CONTRACT.md), the visible tests, the alerts, the
  logs and the provider's statement. It never sees this repository, the hidden checks or
  our notes on the events.
- The agent has no internet access while it works.
- An improved service must handle every event and pass every earlier check. If we cannot build that for an
  event, the event is unfair and is dropped.
- Each event must do the same damage to the starting service in three clean runs.
- The contract tells the agent that the shop and the provider can change things, and that the provider's records decide what
  happened to the money.
- Record every run, including the ones where nothing goes wrong.
- Get approval before starting any model run.

## Order of work

1. Done: the pipeline, tested with scripted agents, and a [first pilot](results/pilot.md) with planted bugs.
2. Done: the six events, the service that handles them, and [rehearsals](results/events.md) with scripted agents.
3. Second pilot with the events: one run with learning and one without. Ask for approval first.
4. Read the results and plan the study for the paper.

**Pilot size.** The first pilot used 1.4 million tokens with learning and 2.4 million without. The events may wake the agent
once more in each run, so expect about 2 to 3 million for each. This is a rough projection.

## From pilot to paper

A pilot shows whether the pipeline works. It cannot show whether learning helps. Results
of learning agents [change a lot](research/literature.md#self-healing-systems) between runs
and with the order of the tasks. For the paper, repeat each version many times with
different orders, and use at least one more model. Choose the number of runs before
starting them, and do not count either pilot.

Kill Bill and this repository are public, so a model may already know the code or the
events. Keep some events unpublished for the final study.

## Later

The [detailed plan](research/detailed_plan.md) keeps these ideas:

- [Two single tests](research/detailed_plan.md#two-tests-on-kill-bill): an upgrade with a
  backup payment provider, and one planted bug at a time
- [Support tickets](research/detailed_plan.md#support-issues) whose quickest fix breaks something
- The [five-round comparison](research/detailed_plan.md#matched-experiment) of editing, rebuilding and guided work
- [Stronger grading](research/detailed_plan.md#proposed-grading-revision-3) for the small service
- [Inventory and job queue systems](research/detailed_plan.md#optional-replication-studies)

## What changed on 24 December 2026

**Third revision.** Six events from outside replace the five [planted bugs](results/engine.md#bugs-in-kill-bills-own-code).

- In the first pilot all bugs were there from the start. One broad change by the agent with learning removed
  the last four, so four of its six shifts tested nothing.
- Problems that break a running system usually come from outside: a provider, a bank or a new way to pay.
- An agent may rewrite the service. An event still works then. A bug planted later in the code might not.

**Effect on comparisons.** The first pilot stays a separate result. Do not combine it with runs that use the events. The
agent's instructions name one more file, and the contract it gets has one more section, about changes. The locked
[contract](CONTRACT.md), the 42 fault schedules and the 50 earlier checks stay the same. The events add
seven checks of their own.

## What changed on 22 December 2026

**First revision.** Two tests on Kill Bill replaced the comparison of three ways of working
over five upgrades. The small service was too easy to show a difference.

**Second revision.** The self-healing pipeline replaces those two tests, for two reasons:

- A person still wrote the request, so the tests measured ordinary software work. The
  study is about systems that maintain themselves.
- The first planted bugs were in our wrapper. In the [first live run](results/broken_system_live.md)
  the agent fixed one without opening Kill Bill's own code.

**Effect on comparisons.** The first live run stays on record as a separate result. Do not
combine it with pipeline runs. The contract and the 42 fault schedules stay the same. The
hidden checks gain three failure sequences, so a full grade now has 49 checks, not 46. The
second silent bug adds one more on 23 December, which makes 50. The
small service's workloads and results do not change.
