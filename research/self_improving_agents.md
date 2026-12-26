# Do Hone-style engines get better?

First look · 25 December 2026 · An idea, not a plan. Nothing is built and no run is planned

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
   no gap to study. This costs nothing.
3. Only if both look good: write one page with the comparison, its price and what each outcome would mean.

**How we looked.** An AI assistant ran seven searches of papers and the web, read two of Hone's posts and passages of four of the papers
([2609.24130](https://arxiv.org/abs/2609.24130), [2607.25152](https://arxiv.org/abs/2607.25152),
[2610.27610](https://arxiv.org/abs/2610.27610), [2611.29807](https://arxiv.org/abs/2611.29807)), and only the summaries of the rest. This is a first look, not a
full review.
