# The study for paper 1

**Not going ahead.** The [plan](../PLAN.md#the-study) dropped this study on 25 December 2026, before its first run, and gives the reasons. The design stays
here for anyone who wants to run it. It was agreed on 24 December 2026 and [built](../production/README.md#the-study).

## In short

- **Question.** Does a self-healing payment system lose money without anyone noticing, and do the agent's own alerts
  prevent it?
- **Runs.** 60 runs: 12 orders of the events, two models, and three versions of the agent with Opus or two with Sonnet.
- **Main result.** Hidden damage with alerts kept, against hidden damage with only the code kept.
- **Cost.** About four weeks on the Pro plan if the study uses half of it, or about $950 through the API. These are estimates, and we
  choose between the two after the trial runs.

## The versions we compare

| Version | What the agent keeps between incidents | Runs |
|---|---|---|
| Code only | Its code changes | 12 with each model |
| Code and alerts | Its code changes and its own alerts | 12 with each model |
| Everything | Its code changes, alerts, notes and tests | 12 with the first model |

**The first two answer the question,** because the alerts are the only difference between them. The pilots compared the first
with the last, so they could not separate the alerts from the notes and tests. The third version shows whether notes and tests add
anything.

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

The pilots used one order. The study uses 12, chosen by a [script](../production/study.py) and now locked.

- The first shift raises one of our alerts, so the agent wakes at least once before a silent event.
- Each event appears early, in the middle and late about equally often. The two silent events are never first.
- All versions and both models get the same 12 orders, with the same traffic. Of the two versions we compare,
  each goes first in half of the orders.

The events, limits and instructions stay as in the [second pilot](../results/pilot_2.md), except for the line that says what is
kept. Scripted agents have [gone through every order](../results/study_rehearsal.md). The improved service ended with all money right, and the
starting service showed exactly the expected damage.

## What we measure

**Main measure.** After each shift, count the orders and refunds that are wrong while no active alert shows them. A run's result is the
average of its seven counts. In the second pilot this was 1.7 without learning and 0 with it.

**When an alert shows an order.** In the pilots any active alert that the agent wrote counted as showing all damage. That is too
generous. The study uses this [rule](../production/analysis.py), which gives the same numbers for the second pilot:

- An alert that names an order, charge or refund shows only that one.
- An alert without a name, such as "the balance is off by $3", shows only damage that was there when the alert started.
  An old alert cannot cover new damage.
- An alert that is not about money, such as "the disk is almost full" or "provider latency high", shows nothing. An alert without a name must speak of
  a balance, a refund, a charge or an amount. Until 26 December 2026 the words "provider", "payment" and "statement" were enough.
  [That was too generous](../PLAN.md#what-changed-on-26-december-2026).

We save the text of every alert the agents write and publish the list, so readers can judge the rule.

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

From the [trial runs](../results/study_trial.md): "code and alerts" used 2.6 million tokens with Opus and 3.1 million with Sonnet. We assume that
"everything" costs the same and that "code only" costs about half as much, as in the second pilot. Neither has been measured with these models.

| | Runs | Tokens | API price |
|---|---|---|---|
| Opus, three versions | 36 | About 79 million | About $690 |
| Sonnet, two versions | 24 | About 56 million | About $260 |
| **Together** | **60** | **About 135 million** | **About $950** |

- **On the Pro plan** there is no extra bill. The Opus trial used about 70% of a 5-hour limit and 5% of a weekly limit, including a little
  other work. The study would need about 2 weekly limits if usage follows the price.
- **With API credits** the study would go faster and leave the Pro plan free. $1,000 in Anthropic credits is pending. That is
  too tight: if "code only" costs as much as the others, the study costs about $1,160. It would also need a connection to the API with a spending limit.
- **All 60 runs go the same way,** through Pro or through the API. We choose before the first run.
- **The computer** would be busy for roughly 100 hours, including grading. It cannot run a game at the same time, and its lid must stay open.

## Before the study starts

1. Done: the "code and alerts" version, the rule for alerts, the 12 orders, the command for all runs and the analysis.
2. Done: a [rehearsal](../results/study_rehearsal.md) of every order with scripted agents.
3. Done: the Claude CLI is updated.
4. Done: [two trial runs](../results/study_trial.md), "code and alerts" once with each model. They do not count. They found a mistake in our setup.
5. Choose between Pro and API credits, repeat the literature search, and lock everything in one commit.
6. **The study, after a separate approval.**

## Limits

- **The scorer may guess the version.** The messages have no names on them, but an agent may mention its alerts.
- **An agent can hide notes in its code or alerts,** as comments. All versions can do this, so none is completely without memory.
- **Sonnet sometimes makes up outputs** after its command. Our setup [cuts them off](../results/study_trial.md#a-mistake-in-our-setup), and we report how often.
- **The Claude CLI updates itself.** We record its version for every run. It gives the model no tools and uses our own instructions.

## Later

A later check could use two new events that no pilot has seen. It would show whether the result holds beyond these six. It is not part of
the 60 runs.
