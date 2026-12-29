# Do Hone-style engines get better?

First look · 25 December 2026 · [The simulation question](#is-the-simulation-right) added 29 December · An idea, not a plan. Nothing is built and no run is planned

[Hone](https://hone.com/) sells "Engines": agents that get a goal, stay on the job, write their own routines, tools and memory, and
"get better the longer they work". This page asks whether that has been shown, and what we could add.

**Short answer.** Self-improving agents often get better, but not by themselves. Changes that fix one thing regularly break
another, and the agent often does not notice. Testing each change on past work first helps a lot. We found nobody outside Hone who has
tested Hone's own product.

## What Hone says

From its post [Simulations For Self-Improving Agents](https://hone.com/blog/closing-the-gap/) of 8 October 2026:

- An engine finds a problem in its past work, proposes a change to itself, and replays past work with the change. It keeps the
  change only if nothing got worse.
- In 125 scenarios this cut the changes that fix one thing and break another from 33% to 5%.
- Other systems and people are played by AI models during a replay. For four tools, these answers got 90% of the recorded facts right.
- When nothing was recorded, the model fills in a believable answer. In Hone's own example an order status is marked "filled in: nothing recorded it".
- Hone simulates because a company's systems have no "restorable snapshots" to go back to.

These are the company's own numbers. The post does not say how the scenarios were chosen, which model was used or how a break was
counted. "Gets better over time" is shown as a drawing, not as measured data.

## What others have measured

| Study | Finding |
|---|---|
| [Self-Healing Harness](https://arxiv.org/abs/2609.24130) | Almost the same idea as Hone's. Of 383 changes rejected after a replay, 211 fixed their problem and broke something that worked. It replays at most five past cases, so it cannot say what slipped through |
| [Self-Regression-Test](https://arxiv.org/abs/2611.36802) | Each skill keeps its own tests. Old abilities hold up 8 to 11 points better |
| [Beneath the Surface](https://arxiv.org/abs/2611.07624) | All 16 improved agents gained some tasks and lost others they could do before |
| [Do Agent Optimizers Compound?](https://arxiv.org/abs/2607.14004) | With new tasks, one of three methods kept improving: the authors' own, which checks for regressions |
| [When Do Agent Loops Mistake Stagnation for Progress?](https://arxiv.org/abs/2607.25152) | The agent called all 54 of its changes an improvement. 56% were not. A stronger model as judge still accepted many that made things worse. Only a check against the outside result worked. A pilot with a simulated sign-up page |
| [Blind to What They Can Fix](https://arxiv.org/abs/2611.29807) | Programs that agents improve to high scores still miss half or more of their failures in four of five settings |
| [Auditing the Product, Not the Recursion](https://arxiv.org/abs/2610.27610) | Of 90 studies on self-improvement, 22% repeated the whole process at least twice. Of 26 that claim a better way of improving, 4 compared old and new from the same start with the same budget |

**So the broad question is taken.** "Do self-improving agents get better?" would be one more study among more than a hundred.

## What might be ours

A replay is built from what the agent recorded. Damage that nobody noticed may not show there, so a replay could call a change safe
while money goes wrong. That gives a smaller question:

> When an agent has replayed its past work and says a change to itself is safe, is the money still right?

- **It can go either way.** Replays may catch almost everything, as Hone reports. Or they may miss exactly the damage nobody saw.
- **Our system fits.** It has silent damage, work that continues over several events, and the provider's records as an outside truth that the
  agent's own replays do not decide.
- **It needs a fair comparison:** the same agent without self-changes, with self-changes, and with self-changes after a replay, all with the
  same budget, and new events at the end that none of them has seen.

**Doubts.**

- **Our agent may not be blind.** It can read the provider's statement, so the damage is in its files if it compares them. In our four runs, agents
  woke up to hidden damage six times and cleared it five times. The question only makes sense if replays leave out that comparison.
- The studies on stagnation and on blind checks come close. If the only result is "a check from outside is better", it is not new.
- Our events are few. An agent may have nothing left to improve, because strong models already handle most of them.
- It would test the method Hone describes, not Hone's product, which we cannot see inside.
- It needs paid runs, probably many.

## Is the simulation right?

**Proposal, 29 December 2026. Not adopted.** Hone cannot go back to an earlier state of a real company, so it cannot rerun a change there. We can restart
our payment system from a clean state. So we could test the same change twice, once in a simulation and once for real, and compare:

> When a simulation played by AI models says a change to the agent is safe, how often does the same change lose money in the real system?

| Test | What answers the agent |
|---|---|
| Simulation in Hone's style | AI models that work from what was recorded |
| Real rerun | Kill Bill and our provider program, graded by our hidden checks |

Our provider and customers are simulated too, but by fixed code that keeps exact records. "Real" here means that system, not a real company.

This also changes the first doubt above. An agent that compares its records with the provider's statement is only protected if the statement is right. In
such a simulation an AI model may write the statement too. We have not tested this.

### Has someone done it?

**Partly.** We found no study that makes this comparison for changes an agent makes to itself, with money as the outcome. The parts around it exist:

| Study | What it already shows | What it leaves open |
|---|---|---|
| [SkillTide](https://arxiv.org/abs/2612.04441), Tencent | **The closest.** Changes to an agent's skills are tested before release. Tasks that change something run in a simulation played by an AI model from past records. It agreed with experts in 8 of 9 such cases. Of the released repairs with enough evidence, 97.6% were confirmed in use a week later | Nine cases. They were compared with the judgment of experts, not with a real rerun. No count of harmful changes that the simulation let through |
| [Trace2Env](https://arxiv.org/abs/2610.06100) | An AI model plays the environment from past records. In one text game, simply asking a model gave 97% success in the simulation, but the same actions worked in 3% of the real games. With their method it was 88% and 85% | Tests whether tasks succeed, not whether a change to the agent is safe. The full comparison was made in text games only |
| [Screen Before You Serve](https://arxiv.org/abs/2609.30137), Nubank | A bank tests new versions of its support agent on simulated customers and tools. Versions chosen this way did better with real customers | People make the changes. By its own account, "backend behavior, latency, persistent state, and side effects" stay untested |
| [Predicting LLM Safety Before Release](https://arxiv.org/abs/2607.07184), OpenAI | Replays past conversations with a new model and checks the forecast after release. Realistic tool answers are a main difficulty. With all aids, a model could hardly tell simulated from real ones | A new model, not an agent that changes itself. Looks real is not the same as is right |
| [agent-risk](https://arxiv.org/abs/2610.16280) | Past records alone could not decide whether either of two changes was safe. Rerunning selected cases from saved states gave the same decision as a live test | Changes to a safety gate. Nothing is played by an AI model |
| [SimVerity](https://arxiv.org/abs/2608.25067) | A simulator passed all 240 trials with smart lights. A camera caught 42 failures that lasted less than a second. A second simulator had the same blind spots | Smart homes, with an ordinary simulator |
| [DoppelVet](https://arxiv.org/abs/2611.29306) and [Post-Audit Mirage](https://arxiv.org/abs/2610.31130) | Two changes can look the same to a checker while one is safe and one does harm | The checker sees too little. It is not given made-up answers |

**So this is not new:** that a simulation can pass what fails in reality, that AI models can play tools from past records, and that some harm cannot be
seen in the records.

**This may be ours:** the share of approved self-changes that are harmful, measured by rerunning each change in a system with exact money records, and
whether the simulation misses mainly the silent damage.

### Doubts about this version

- **The answer may be expected.** "Simulations miss things" is known. It is only interesting if we can say how often, which kind of damage, and whether a
  cheap fix helps, such as telling the agent which answers were made up.
- **The simulation may be good enough.** Tencent's result points that way. Then we would need many changes to find a few mistakes.
- **We would build the simulation ourselves.** A weak one proves nothing about Hone. It needs a fair method from others, such as Trace2Env.
- **Our real reruns vary a little too.** Each change needs several runs on both sides.

### A small first test

1. Write about ten changes to the agent's instructions, and rerun each one for real until we know its effect. We need some that are safe and some that do
   silent damage.
2. Let an AI model play the provider, using only what our four runs recorded.
3. Run each change several times on both sides and count where the two disagree.

If they never disagree, stop. This needs paid model calls, so it needs a price and an approval first.

## A harder system

Our payment service may be too easy for this question. An idea, not decided:

- **Connect real open-source systems** instead of small services of our own. Bugs in our own simple code were too easy before. A first pair could be
  Kill Bill for payments and [Medusa](https://medusajs.com/kb/order-management/open-source-oms) for orders and stock, with a simulated delivery company
  whose records show what really shipped.
- **Put the difficulty between them.** A customer cancels while the parcel leaves, or a message arrives twice. Each system can look fine while
  the customer loses money.
- **More services alone are not new.** [Self-Defining Operator](https://arxiv.org/abs/2610.14547) learns from incidents on such applications, and
  [RIO](https://arxiv.org/abs/2612.39831) improves itself inside a real cloud.

We have not tried whether these systems work together or fit on one laptop.

## Before deciding

1. Read the first, fifth and sixth study in the table in full, with this question in mind.
2. Count from the runs we have how often the agent's own tests and alerts would have caught the damage. If they nearly always would, there is
   no gap in the first question. The simulation question could still be open, because there the agent may check against made-up answers. This costs nothing.
3. For the simulation question, read SkillTide and Trace2Env in full.
4. Only if these look good: write one page with the comparison, its price and what each outcome would mean.

**How we looked.** An AI assistant ran seven searches of papers and the web, read two of Hone's posts and passages of four of the papers
([2609.24130](https://arxiv.org/abs/2609.24130), [2607.25152](https://arxiv.org/abs/2607.25152),
[2610.27610](https://arxiv.org/abs/2610.27610), [2611.29807](https://arxiv.org/abs/2611.29807)), and only the summaries of the rest. This is a first look, not a
full review.

For the simulation question, an AI assistant ran eleven searches of papers and two of the web on 29 December, read Hone's post again, and read passages of all eight
papers in that table, none in full. "We found no study" means only that. Company blogs got little attention, and a person should check the closest papers.
