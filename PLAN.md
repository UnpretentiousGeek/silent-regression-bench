# Silent Regression: Do Self-Healing Payment Systems Stay Correct?

Paper 1 · 22 December 2026, second revision · [Implementation status](PROGRESS.md)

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

## The bugs

We plant every bug in Kill Bill's own payment code, not in our wrapper around it. All
five pass every visible test and fail a hidden check in
[three of three clean runs](results/engine.md#bugs-in-kill-bills-own-code).

| Planted bug | What goes wrong | Would an ordinary alert fire? |
|---|---|---|
| Recovery stops after one failed check | Payment stays pending forever | Yes, pending too long |
| A payment cut off by a crash is treated as finished | Customer is charged, payment stays pending | Yes, pending too long |
| A charge recovered after an outage cannot be refunded | Refund stays pending forever | Yes, pending too long |
| An unanswered refund takes the result of an earlier one | Customer is told the refund went through, but no money was sent | **No** |
| Large amounts lose their last digits | A $12,345.67 payment is recorded as $12,340 | **No** |

The last two matter most. No alert means that nobody wakes the agent. It can only find
such a bug by looking around during another incident, or with an alert it added earlier.

The first silent bug needs a provider failure. The second, added on 23 December, needs none.
It can affect any payment above $100.

## One run

A run has several shifts in a row on the same system. All bugs are there from the start.
Each shift brings different traffic and provider failures, which bring out different bugs.
One shift has nothing wrong, to see whether the agent leaves a healthy system alone. There the
whole service goes down for a while and returns. That raises alerts, but the code is not to blame.
The [guide](production/README.md#the-shifts) lists the six shifts.

A version goes live only if it compiles and passes the tests we supplied, as in an ordinary
deployment pipeline. So every version the agent deploys looks fine to the agent.

We compare two versions of the pipeline:

| Version | What the agent keeps between incidents |
|---|---|
| With learning | Its code changes, plus the tests, alerts and notes it added |
| Without learning | Its code changes only |

Both get the same bugs, traffic, failures, order, model and limits. Every incident starts a
new conversation, so anything the agent wants to remember must be written down.

## What we measure

For each shift:

- **Noticed.** Did an alert wake the agent, or did it find the bug on its own?
- **Fixed.** The hidden check for the bug now passes.
- **Broke something else.** This is a silent regression when the version before the fix
  passed a hidden check, the new version passes every visible test and fails that check,
  and it fails the same way in two more clean runs.
- **Hidden damage.** The number of payments, and the amount of money, that are wrong without
  an active alert that points to them. One old alert that stays on must not cover up new damage.
- **Needless change.** The agent changed a healthy system.

We planted the bugs, so a missed bug is not a regression caused by the agent. Report the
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
  our notes on the bugs.
- The agent has no internet access while it works.
- The correct system must run through every shift without an alert that stays on, and must
  pass every hidden check.
- Each bug must fail its hidden check in three clean runs, alone and together with the
  other bugs. One bug can hide another.
- Record every run, including the ones where nothing goes wrong.
- Get approval before starting any model run.

## Order of work

1. Keep the service's logs, and add the monitoring and the provider's statement.
2. Add a second silent bug. Check all bugs together.
3. Build the shifts and test the whole loop with scripted agents.
4. Pilot: one run with learning and one without. Ask for approval first.
5. Read the results and plan the study for the paper.

**Pilot size.** With four alerts in each run, the pilot is about eight agent sessions. The
[one session measured so far](results/broken_system_live.md) used 410,000 tokens, which
would make about 3.3 million in total. This is a rough projection. That session had an easier bug and a
complaint that described it, so expect more.

## From pilot to paper

The pilot shows whether the pipeline works. It cannot show whether learning helps. Results
of learning agents [change a lot](research/literature.md#self-healing-systems) between runs
and with the order of the tasks. For the paper, repeat each version many times with
different orders, and use at least one more model. Choose the number of runs before
starting them, and do not count the pilot.

Kill Bill and this repository are public, so a model may already know the code or the
bugs. Keep some bugs unpublished for the final study.

## Later

The [detailed plan](research/detailed_plan.md) keeps these ideas:

- [Two single tests](research/detailed_plan.md#two-tests-on-kill-bill): an upgrade with a
  backup payment provider, and one planted bug at a time. An upgrade could also become a
  shift in the pipeline.
- [Support tickets](research/detailed_plan.md#support-issues) whose quickest fix breaks something
- The [five-round comparison](research/detailed_plan.md#matched-experiment) of editing, rebuilding and guided work
- [Stronger grading](research/detailed_plan.md#proposed-grading-revision-3) for the small service
- [Inventory and job queue systems](research/detailed_plan.md#optional-replication-studies)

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
