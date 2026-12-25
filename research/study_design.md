# Draft: the study for paper 1

Proposed on 24 December 2026. Not adopted. The [plan](../PLAN.md) has not changed, and no model run is approved.

## In short

- **Question.** Does a self-healing payment system lose money without anyone noticing, and do the agent's own alerts
  prevent it?
- **Runs.** 60 runs: 12 orders of the events, two models, and two or three versions of the agent.
- **Main result.** Hidden damage with alerts kept, against hidden damage with only the code kept.
- **Cost.** About four weeks on the Pro plan if the study uses half of it, or about $830 through the API. These are estimates.

## The versions we compare

| Version | What the agent keeps between incidents | Runs |
|---|---|---|
| Code only | Its code changes | 12 with each model |
| Code and alerts | Its code changes and its own alerts | 12 with each model |
| Everything | Its code changes, alerts, notes and tests | 12 with the first model |

**The first two answer the question,** because the alerts are the only difference between them. The pilots compared the first
with the last, so they could not separate the alerts from the notes and tests. The third version shows whether notes and tests add
anything. If they do not matter for the paper, leave it out and save a fifth of the runs.

## The models

- **First model: Claude Opus 5.6.** It costs the same as Opus 5.5, which the pilots used, and is newer. The pilots do not count,
  so nothing is lost by changing.
- **Second model: Claude Sonnet 5.6.** It costs half as much and needs no new software. It repeats only the main comparison.

According to Anthropic, the [training data](https://platform.claude.com/docs/en/models/overview) of both ends in October 2026. The
events were published on 24 December 2026, so neither model can have learned them. The agent has no internet access. This is
why the study can use the published events, although the plan says to keep some unpublished.

Both models come from one company. The paper must say so. A model from another company needs a new connection and its own
budget, so it is left for later.

## The orders of the events

The pilots used one order. The study uses 12, chosen by a script before the first run and then locked.

- The first shift raises one of our alerts, so the agent wakes at least once before a silent event.
- Each event appears early, in the middle and late about equally often.
- All versions and both models get the same 12 orders, with the same traffic. Which version runs first changes from order to order.

The events, limits and instructions stay as in the [second pilot](../results/pilot_2.md), except for the line that says what is
kept. Before the study, scripted agents go through every order. The improved service must end with all money right, and the starting service
must show the expected damage.

## What we measure

**Main measure.** After each shift, count the orders and refunds that are wrong while no active alert shows them. A run's result is the
average of its seven counts. In the second pilot this was 1.7 without learning and 0 with it.

**When an alert shows an order.** Today any active alert that the agent wrote counts as showing all damage. That is too generous. The study
uses this rule:

- An alert that names an order, charge or refund shows only that one.
- An alert without a name, such as "the balance is off by $3", shows only damage that was there when its text first appeared.
  An old alert cannot cover new damage.

Also report the result under a stricter rule, in which only alerts that name the order count.

**Also reported, for each version:**

- the share of runs with any hidden damage, which answers the first half of the question
- the amount of money, and the count at the end of the run
- all wrong orders, including those an alert shows
- fixes that broke something else, false alarms and needless changes
- which alert woke the agent
- tokens and working time
- what the agent noticed and said. A person scores this without seeing which version it was. A second person scores a quarter of
  the messages, and we report how often they agree.

## How many runs

We [simulated](study_size.py) the study with made-up agents. "Chance" means how often the study would show a real difference.

| If the agents behave like this | 6 orders | 8 | 10 | **12** | 16 |
|---|---|---|---|---|---|
| Similar to the pilot | 67% | 83% | 88% | **92%** | 96% |
| Little hidden damage even without alerts | 38% | 70% | 77% | **84%** | 89% |
| Only half of the agents write an alert that works | 13% | 22% | 32% | **34%** | 42% |

Twelve orders are enough for a large effect. They are **not enough if many agents write poor alerts**, and 16 would hardly help.
If there is also little damage to begin with, the chance with 12 is only about 20%. In these cases
the paper reports the range of effects that fit the data and does not claim that alerts work or do not work. The behavior in the
simulation is a guess. One pilot run of each kind cannot tell us how much runs differ.

## How we decide

Fixed before the first run:

- **One main test.** For each order, take the difference between "code only" and "code and alerts" with Opus. Test the 12 differences by
  randomly swapping the two versions, two-sided, at 5%. Report the average difference with a 95% interval.
- **Sonnet** gets the same test and is reported separately. The models are not combined.
- Everything else is described without a claim.
- **No early stop and no extra runs** after looking at the results.
- **A run is repeated only if our setup failed.** Decide this from the log before looking at the damage, and report it. If the agent breaks
  something, gives up or reaches a limit, that is a result and counts.

| Result | What the paper may say |
|---|---|
| Less hidden damage with alerts, with both models | In this system, the agent's own alerts reduced hidden damage |
| Only with one model | It depends on the model |
| No clear difference | We could not show that alerts help. Here is the range that fits the data |
| Hardly any hidden damage in any version | These agents kept this system correct. That is a result too |
| More damage with alerts | Alerts can mislead an agent. Show how |

All of this holds for one payment system, a simulated provider and two models from one company.

## What it costs

From the second pilot: a run with everything kept used 2.3 million tokens and a run with code only used 1.2 million. We assume that
"code and alerts" costs as much as "everything", and that Sonnet uses as many tokens as Opus. Neither has been measured.

| | Runs | Tokens | API price |
|---|---|---|---|
| Opus, three versions | 36 | About 71 million | About $640 |
| Sonnet, two versions | 24 | About 42 million | About $190 |
| **Together** | **60** | **About 113 million** | **About $830** |

- **On the Pro plan** there is no extra bill. The two pilot runs used about 86% of a 5-hour limit and 7% of a weekly limit, including a little
  other work. The study would need about 1.8 weekly limits. That assumes Sonnet counts half as much, like its price.
- **The computer** would be busy for roughly 75 hours, including grading. It cannot run a game at the same time.
- Without the third version, the study has 48 runs and costs about $580.

## Before the study starts

None of these steps uses a model until step 6.

1. Build the "code and alerts" version.
2. Build the new rule for when an alert shows an order. Try it on the saved pilot.
3. Choose and lock the 12 orders. Rehearse each with scripted agents.
4. Let the live command take a second model and work through a list of runs.
5. Write the analysis and test it on scripted runs.
6. **Two trial runs, after approval:** "code and alerts" once with each model. They check the setup and the cost, and do not count.
7. Correct the cost estimate, repeat the literature search, and lock everything in one commit.
8. **The study, after a separate approval.**

## To decide

1. **Three versions or two?** Suggested: three with Opus and two with Sonnet.
2. **Which models?** Suggested: Opus 5.6 and Sonnet 5.6. Staying with Opus 5.5 would keep the cost estimate more certain.
3. **Pro plan or API?** Suggested: the Pro plan, spread over several weeks.

A later check could use two new events that no pilot has seen. It would show whether the result holds beyond these six. It is not part of
the 60 runs.
