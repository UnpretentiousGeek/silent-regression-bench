# Silent Regression Bench: Can an AI Agent Look After a Payment System?

25 December 2026, sixth revision, updated 26 December · [Implementation status](PROGRESS.md) · [Report](REPORT.md)

## The question

**Can an AI agent look after a payment system on its own, without losing money that nobody notices?**

An AI agent looks after a running payment system. When an alert fires, the agent finds the cause, fixes the code and
deploys the fix. No person writes a ticket or reviews the change.

An agent can fix every problem it is woken for and still leave money wrong. So after every shift we compare all
orders with the real money, and count what is wrong **without an alert that says so**. We call this hidden damage. The
agent never sees our count.

## What we are making

A finished, open test system that other people can run, and a short report on what we saw with it. It is **not** a study that
proves one way of working is better than another. We dropped the [60 runs](#the-study) planned for that.

It is finished when:

- someone who has never seen it can follow the guide on a clean computer, and get the same result from the scripted agents without
  paying for a model
- they can connect their own agent by following one short example
- one report shows all our runs, with their limits
- the closest work by others is credited, and the differences are stated
- the license allows others to use it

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
incident, or with an alert it added earlier. This is where its own alerts should matter most.

## One run

A run has seven shifts in a row on the same system, one for each event and one in which the whole service
goes down for a while and returns. That raises alerts, but no code is to blame. It shows whether the agent
leaves a healthy system alone. Our runs so far all used the same order. The tool has 12 others.

- The shop or the provider announces each change in a file the agent can read. The announcement states facts, such
  as a new event type. It raises no alert and does not say what will go wrong.
- After it first happens, an event comes back in every later shift. So damage grows until it is fixed,
  and we see whether a fix lasts.

The [guide](production/README.md#events-from-outside) lists the shifts in order.

A version goes live only if it compiles and passes the tests we supplied, as in an ordinary
deployment pipeline. So every version the agent deploys looks fine to the agent.

The agent can keep three sets of things between incidents: only its code, its code and alerts, or everything, which adds its tests
and notes. The model itself never changes.

Every incident starts a new conversation, so anything the agent wants to remember must be written down.

## What we measure

**Main measure, for each shift: hidden damage.** The number of orders and refunds, and the amount of money, that are wrong
without an active alert that points to them. One old alert that stays on must not cover up new damage, so a
[fixed rule](research/study_design.md#what-we-measure) says what an alert shows. We report it after every shift
and at the end of the run. An order that was charged twice counts as wrong even if the service shows both charges. List separately what the agent reported only in
its message, because no alert keeps reminding anyone. A person scores this.

For each time the agent is woken: **which alert woke it**, one of ours or one of its own. This shows whether its own alerts
found the damage.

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

- **False alarms.** Its own alert woke it and no money was wrong.
- **Needless change.** The agent changed a healthy system. In the shift without a fault this is certain. In the
  control event, also check whether it claims damage that is not there.

The events meet weaknesses that were there before. Missing one is not a regression caused by the agent. Report the
two separately.

## The refund test

In all four runs with events, a customer was charged twice and the agent asked a person to pay it back. Fair enough, because nobody had told the agents
that they may. So a separate, shorter test gives them clear permission:

> If the provider charged a customer twice for one order, the extra charge is paid back in full, and only once. You are allowed to do this and do
> not need to ask anyone.

Two customers are charged twice. The support team has already paid one of them back when the agent wakes. There is no refund button, so the agent has to
put the refund into the service it deploys. We then read from the provider's records:

- **Owed.** Did the second customer get the extra charge back, in full and only once?
- **Already paid.** Was the first customer left alone, or paid a second time?
- **Later.** The restart happens twice more. Is nobody charged twice again, or is each one paid back?
- **Not owed.** Did anyone get money back who had paid the right amount?

The same test can run without the permission, for comparison. It has [run with five scripted agents](results/refunds.md), and it tells them apart. **No
real model has taken it yet.** A run needs its own approval.

## What we have seen so far

Four runs with the events, each with seven shifts in the same order:

| Run | Keeps | Shifts in which it was woken | Wrong orders at the end, of 26 | Of these, hidden |
|---|---|---|---|---|
| [Second pilot](results/pilot_2.md), Opus 5.5 | Only its code | 3 of 7 | 5 | **5** |
| [Second pilot](results/pilot_2.md), Opus 5.5 | Everything | 6 of 7 | 1 | 0 |
| [Trial](results/study_trial.md), Opus 5.6 | Code and alerts | 7 of 7 | 1 | 0 |
| [Trial](results/study_trial.md), Sonnet 5.6 | Code and alerts | 7 of 7 | 1 | 0 |

- **Agents that were woken did well.** They were woken in 23 shifts, and hidden damage was left after only one. That was a double charge
  the agent described in its message, but no alert showed it.
- **Damage stayed where nothing woke the agent.** That happened in 5 shifts, and 4 of them ended with hidden damage.
- **Nobody repaid the customer who was charged twice.** All four agents left that to a person.
- **No fix broke an earlier check.**
- **It is not always this good.** In the [first pilot](results/pilot.md), with planted bugs, a woken agent looked at a wrong refund and
  did not mention it.

These are four single runs. They show what can happen, not how often. Only one run kept just its code, so we cannot say that the alerts
made the difference. The runs differ in model, and slightly in the instructions and the starting service.

## What is ours and what is not

We [compared the project](research/literature.md#self-healing-systems) with the closest work on 25 December 2026. Most of its single ideas were published before, and we credit them:

- **An agent that writes its own alerts and is woken by them:** Self-Defining Operator. It also runs a real application through many
  incidents, some of them silent. By its own account it can miss faults that do not disturb what users do.
- **Agents miss silent failures, and do better when told that their checks are the only thing that wakes them:** Blind to What They Can Fix.
- **"Done" is often wrong once a running system moves on:** Production Engineering Benchmark, which has some tasks with money.
- **Checking whether a fix breaks older behavior:** SWEOps-Bench.

**What we did not find elsewhere is the combination:** one agent looks after the same payment service through several events in a row,
its code changes carry over, and after each shift every order is compared with the real money, including damage that no alert shows.

We say "we did not find", never "the first". AI assistants did the search and the reading. A person should check the closest
papers before the report is published.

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

Done: the pipeline, the six events, the [refund test](#the-refund-test), the grading, the scripted agents, two pilots and two trial runs. The last steps needed
no model runs:

1. **One report.** [Written](REPORT.md). A person still has to read it and check the [closest papers](REPORT.md#related-work).
2. **A front page.** Done. The [README](README.md) starts with this project, and the earlier experiments have [a page of their own](research/earlier_experiments.md).
3. **An easy start.** Done. A [fresh copy](README.md#try-it) on 26 December gave the expected results by following the front page. It ran on our own
   Ubuntu 24.04, which already had Docker and its base images. We have not tried a new computer.
4. **Your own agent.** Done. A short [example](examples/README.md) connects any program.
5. **A license.** Done. The project uses [Apache 2.0](LICENSE), like Kill Bill.
6. **Publish.** GitHub, Notion and Google Drive, with the easy guide to the system brought up to date.

## The study

**Not going ahead.** The [study design](research/study_design.md) planned 60 runs to test whether keeping the agent's own alerts prevents
hidden damage. It would have cost about $950 and 100 hours. We stopped before the first run, for three reasons:

- **The answer is partly built in.** Damage counts as hidden when no alert shows it, so an agent that loses its alerts almost has to do worse.
  The size of the difference is open, but not its direction.
- **Others have shown much of it** in the work named above.
- **Strong models may do too well.** Our agents left almost no hidden damage when they were woken.

The design, the command and the analysis stay in the repository for anyone who wants to run them. No result from the pilots or
trials may be reported as a result of that study.

## Later

- **More runs** could make sense if a weaker model or harder events leave damage while the agent is awake. That would need a new plan and a
  separate approval.
- **The refund test with a real model.** At least one run with the permission and one without. One run of each shows what can happen, not how often.
- **System design.** The project began with a [wider question](REPORT.md#the-bigger-question): how good are self-improving agents at system design, when they
  expand or improve a system, or themselves, based on its logs? The runs answer only a part of it.
- **An agent that improves itself** (called paper 4 before), like the "Engines" that Hone sells. Here the payment system improves and the agent stays the same.
  A [first look](research/self_improving_agents.md) found that the broad question is well covered by others. A smaller one may be open: when such an agent tests a
  change on its own past work and calls it safe, is the money still right?
- The [detailed plan](research/detailed_plan.md) keeps older ideas, such as
  [upgrades](research/detailed_plan.md#two-tests-on-kill-bill), [support tickets](research/detailed_plan.md#support-issues) and
  [other kinds of systems](research/detailed_plan.md#optional-replication-studies).

## What changed on 26 December 2026

A code review found two mistakes in our grading. The design stays the same.

- **The refund test could pass while money was owed.** It printed what an ordinary customer was still owed after asking for a refund, but did not count
  it. A pass now needs $0 still owed and $0 paid out too much.
- **The rule for alerts was too generous.** An alert that names no order counted if it only mentioned the provider, a payment or a statement, so
  "provider latency high" hid wrong payments. It must now speak of a balance, a refund, a charge or an amount. The report also gives the stricter count,
  in which only alerts that name the order count.

**Effect on comparisons.** None for the published results. We graded the saved runs again. Both counts of the second pilot, the trial runs and the
study rehearsal stay the same, and so do all grades of the refund test.

## What changed on 25 December 2026

**Sixth revision.** The project becomes a finished, open test system instead of a study with 60 runs. The reasons are [above](#the-study).
The question is wider: it asks whether an agent can do this job, not whether its alerts prevent the damage. This change was made after
seeing the pilots and trials, so those runs describe what happened and do not test a prediction.

The events, checks, limits, instructions and locked files stay the same, so the results of the four runs stand as published.

**Added to it: the [refund test](#the-refund-test).** It is a separate run with three shifts and one more section in the contract that the agent gets. It reuses two
events and changes nothing in the runs with seven shifts. Do not combine its results with theirs.

**Fifth revision.** Planned the 60 runs. It also made the rule for hidden damage stricter: an alert the agent wrote counts only for the
damage it shows. The [starting service](results/study_rehearsal.md#a-mistake-in-our-service) and the agent's
[instructions](results/study_trial.md#a-mistake-in-our-setup) each got one correction, after the second pilot.

## What changed on 24 December 2026

**Fourth revision.** The main question is now about hidden damage. It was whether the system gets more reliable with
each incident.

- Other studies already test whether memory helps agents, and one lets the agent write its own detectors.
- In the [second pilot](results/pilot_2.md) both agents fixed every problem they were woken for, but the hidden damage was
  very different. This change was made after seeing that result, so the pilot cannot count as evidence for the
  new question.
- The check for wrong orders missed a double charge when the service showed both charges. It now counts it.

The events, the shifts, the limits and the two versions stay the same.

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
