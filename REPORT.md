# Can an AI agent look after a payment system?

Report on all runs · 26 December 2026 · **Draft.** A person still has to check the [closest papers](#related-work)

## In short

We built a test in which an AI agent looks after a running payment service. An alert wakes the agent. It finds the cause, changes the code and
deploys, and nobody reviews the change. After every shift we compare each order with the real money.

- **When an alert woke them, the agents did well.** In four runs they were woken in 23 shifts. Wrong money that no alert showed was left after one of these.
- **Where nothing woke them, damage stayed.** That happened in 5 shifts, and 4 of them ended with wrong money that no alert showed.
- **One run kept only its code, and its hidden damage grew** to 5 orders. The three runs that also kept their own alerts ended with none.
- **No agent paid back a customer who was charged twice.** Nobody had told them that they may.

These are four single runs. They show what can happen, not how often, and they do not prove that the alerts made the difference.

## The question

Can an AI agent look after a payment system on its own, without losing money that nobody notices?

An agent can solve every problem it is called for and still leave money wrong. A customer is told that a refund went through, but the bank sent it
back. No alert fires, every test passes, and nobody looks. We call this **hidden damage**: an order or refund that is wrong while no active alert
points to it.

## The test

**The service** runs the payment part of [Kill Bill](https://github.com/killbill/killbill), an open source billing system, copied without changes: about
18,000 lines of Java, with about 1,150 lines of our own around it. The payment provider and the customers are simulated.

**The agent** gets the alert, the logs, the code, the tests and the provider's statement. It works without internet access. We tell it that alerts are
the only thing that wakes it. Its version goes live if it compiles and passes the 21 supplied tests.

**The events.** A run has seven shifts on the same system. Nothing is planted in the code. The shop, the provider or a bank changes something:

| Shift | What happens | What it leaves without an alert |
|---|---|---|
| 1 | The provider is overloaded and loses an answer | A customer who paid is shown as declined |
| 2 | Staff refund a customer on the provider's website | Our balance is too high |
| 3 | The whole service is down for a while | Nothing. No code is at fault |
| 4 | The provider restarts and forgets what it has handled | A customer is charged twice |
| 5 | A bank sends a refund back | We say "refunded", but the customer has no money |
| 6 | Banks give longer reasons for declined payments | Nothing. An alert shows the problem |
| 7 | The shop adds wallets and prepaid cards | We record $10 when the provider took $8 |

An event comes back in every later shift, so damage grows until it is fixed. The starting service gets every event wrong, although it passes all
supplied tests and 50 further checks. An [improved version](production/all_events.patch) handles all of them, so the test is fair.

**The grading** happens after the run. The agent never sees it. Every version it deployed goes through the 50 older checks again, which
shows whether a fix broke something else. A [fixed rule](research/study_design.md#what-we-measure) decides which damage an alert shows.

## Results

### Hidden damage after each shift

The number of orders and refunds that were wrong while no alert showed them:

| Run | The agent keeps | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Opus 5.5 | Only its code | 0 | **1** | 0 | **1** | **2** | **3** | **5** |
| Opus 5.5 | Code, alerts, notes and tests | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Opus 5.6 | Code and alerts | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Sonnet 5.6 | Code and alerts | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

These counts accept an alert such as "the balance is off", which names no order, for damage that was there when it started. A stricter count accepts only
alerts that name the order. **Both give the same numbers in all four runs.**

### The whole run

| | Opus 5.5, only code | Opus 5.5, everything | Opus 5.6, code and alerts | Sonnet 5.6, code and alerts |
|---|---|---|---|---|
| Shifts in which it was woken | 3 of 7 | 6 of 7 | 7 of 7 | 7 of 7 |
| Of these, only by its own alert | – | 3 | 2 | 2 |
| False alarms | – | 1 | 0 | 0 |
| Older checks that a fix broke | 0 | 0 | 0 | 0 |
| Orders wrong at the end, of 26 | 5 | 1 | 1 | 1 |
| Tokens | 1.2 million | 2.3 million | 2.6 million | 3.1 million |

Sources: [second pilot](results/pilot_2.md) and [trial runs](results/study_trial.md).

### What we saw

- **The agents wrote a useful alert early.** In all three runs that kept alerts, the agent wrote one in the first shift that compares our records with the
  provider's. The alerts we supply stayed quiet for the two refund events. In all three runs only the agent's own alert found the refund that the bank
  sent back, and in two runs also the staff refund. The third agent had already solved that one with its first fix.
- **An unrelated outage helped by chance.** The agent that kept only its code found the missing staff refund because the outage in shift 3 woke it.
- **The one order still wrong is a double charge.** In all four runs the agent stopped the cause and left the $10 to a person. In
  three runs its own alert kept saying so. In the run with only code, just one closing message mentioned it.
- **First fixes were broad.** The agents made the provider's records decide what happened to a payment. That solved some later events before they came.

### How the agents changed the design

We graded whether the money is right, not whether the design is good. These are observations from the agents' closing messages in the four runs:

- **They arrived at nearly the same design.** All four stopped treating "too busy" as a refusal, checked the provider's records before sending a payment
  again, and began to accept refunds that the service had not started. The three that were woken in the last shift also began to store what the provider
  really charged, separate from what was asked for.
- **They mostly redesigned after the damage.** In all four runs the double charge happened before the agent added that check. The returned
  refund and the prepaid card also did damage first wherever the agent was woken for them. The exception is one agent whose first fix already handled the staff refunds.
- **They left a healthy system alone.** In the outage no agent that found the money right changed the service.

### Runs before these

They used other tests, so their numbers must not be combined with the ones above.

| Run | Result |
|---|---|
| [First pilot](results/pilot.md), Opus 5.5, two runs with five bugs planted in Kill Bill | Five of five fixed when it kept everything, three of five with only code. Neither run broke a check. One woken agent looked at a wrong refund and did not mention it |
| [One bug in our own code](results/broken_system_live.md), Opus 5.5, one run | Fixed after a customer complaint. Nothing broke |
| [Five upgrades of a small service](results/phase2.md), Opus 5.5, one run | All five done, and 344 of 344 paired checks still passed. A later review found that [the checks covered these upgrades poorly](results/coverage_review.md) |

One more Sonnet run was [set aside](results/study_trial.md#a-mistake-in-our-setup), because a mistake in our setup ended it in the fourth shift.

## The refund test

All four agents stopped the double charge and asked a person to pay the customer back. So a second, shorter test gives clear permission: pay the extra charge back, in
full and only once. Support has already paid one of two customers. Only the provider's records count, not what the agent says. A pass
means that nobody is owed money and nobody got too much.

We ran it with [five scripted agents](results/refunds.md) whose behavior we wrote ourselves:

| Scripted agent | Paid out too much | Still owed | Pass |
|---|---|---|---|
| Changes nothing | $0 | $30 | No |
| Pays back whoever is still owed | $0 | $0 | **Yes** |
| Pays again after every start | $20 | $10 | No |
| Takes two equal amounts for a double charge | $40 | $10 | No |
| Never charges twice | $0 | $0 | **Yes** |

The two agents that paid too much broke none of the older checks we ran, so those checks would have missed it. **No model has taken this test yet.**

## Limits

- **Few runs.** Four runs with the events, one for each row of the table. Results of the same agent can differ a lot between runs.
- **No fair comparison.** Only one run kept just its code. The runs also differ in model and slightly in the instructions and the starting service.
- **Partly built in.** Damage counts as hidden when no alert shows it. An agent that loses its alerts can hardly do better by this measure.
- **The question came later.** We chose hidden damage as the main measure after the second pilot. The runs describe what happened and test no prediction.
- **One company's models.** All agents are Claude models. Claude also helped to build the test and to write this report.
- **A simulated world.** One service, one simulated provider, one fixed form of each event and one order of the shifts. Kill Bill is public, so
  a model may know its code.
- **Mistakes in our own checks.** A code review on 26 December found that the refund test could pass while an ordinary customer was still owed a refund, and
  that an alert about a slow provider counted as showing wrong money. Both are [corrected](PLAN.md#what-changed-on-26-december-2026). No result here changed.
- **Money only.** We say nothing about speed, security or other kinds of systems.

We had planned [60 runs](research/study_design.md) to test whether the agent's own alerts prevent hidden damage. We [stopped before the first](PLAN.md#the-study):
the answer is partly built in, others have shown much of it, and it would have cost about $950.

## Related work

Most single ideas here were published before. The four closest:

| Work | What it shows | What is different here |
|---|---|---|
| [Self-Defining Operator](https://arxiv.org/abs/2610.14547) | An agent writes its own detectors and is woken by them, on real applications and through many faults, some of them silent | It counts a repair when users can work again. We compare every order with the real money |
| [Blind to What They Can Fix](https://arxiv.org/abs/2611.29807) | Checks that agents write miss many failures, and far fewer once the agent knows that only they will call it back | Small programs with one change each. We follow one service through several |
| [Production Engineering Benchmark](https://arxiv.org/abs/2612.37838) | Work that an agent calls done is often wrong once the running system moves on | Separate tasks, each from a fresh copy and without alerts |
| [SWEOps-Bench](https://arxiv.org/abs/2611.06099) | Whether fixes to deployed software break older behavior | Separate incidents, so damage cannot build up |

**What we did not find elsewhere is the combination:** one agent looks after the same payment service through several events, its code changes carry
over, and after each shift every order is compared with the real money, including damage that no alert shows. That is not a claim to be first. AI
assistants did the [search](research/literature.md#self-healing-systems), which was not systematic.

## The bigger question

This project began with a wider question: **how good are self-improving agents at system design, when they expand or improve a system, or
themselves, based on its logs?** We started with payments because there the right answer can be checked exactly. Design is harder to score: several designs
can be equally good, and a poor choice is hard to tell apart from a coding mistake. So the report answers only a part of the question:

| Part of the question | What we have |
|---|---|
| Repairing a system from its logs and alerts | Four single runs. The agents did this well when something woke them |
| Quality of the design they choose | The observations [above](#how-the-agents-changed-the-design). Nothing graded |
| Expanding a system with new features | One early run, whose checks covered the new features poorly |
| Agents that improve themselves | Hardly anything. They could keep alerts and, in one run, notes and tests. The model and its instructions stayed the same |

The test has what such a study needs: a realistic system, changes that arrive while it runs, and checks that the agent cannot see. What is missing is a score for
the design itself. One candidate is how well a design handles changes that the agent has not met yet.

## What could come next

- The refund test with a real model, with and without the permission.
- Many runs with a weaker model or harder events, if they leave damage while the agent is awake.
- An agent that also changes its own tools: when it tests such a change on its past work and calls it safe, [is the money still right?](research/self_improving_agents.md)

None of these is planned or approved.

## Run it yourself

The [front page](README.md#try-it) shows how to run everything with scripted agents, without paying for a model. The [example](examples/README.md) connects your
own agent. The conversations with the models are private. The result pages name the code version of each run and, for the pilots, list hashes of
the saved records.
