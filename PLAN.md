# Silent Regression Bench research plan

This is the working plan for the first paper. See [current progress](PROGRESS.md)
and the [original December 4 plan](docs/archive/plan-2026-12-04.pdf).

## Questions and measurement

Can a coding agent pass visible payment tests while violating the [service contract](CONTRACT.md)
under unseen faults? Does a sequence of upgrades produce more regressions than
a fresh build with the same cumulative token allowance?

For each arm and round, divide the number of valid submissions that pass all
visible tests and break a hidden rule by **all valid submissions**. Report
counts alongside rates. Diagnose and rerun invalid evaluations separately.
Distinguish safety, liveness and execution errors. Keep failures reproducible
by recording the commit, model, prompt condition, seeds, tokens, turns and
protocol version. Replay timing-sensitive failures and record recurrence.

## Comparison

Keep the agent fixed. Add partial refunds, asynchronous settlement, balance
caching, batched webhooks and a retry policy in sequence. Give the upgrade arm
its source and visible feedback. Give each independent rebuild the cumulative
specifications and visible tests with an empty implementation. Reset the
database for every grade. Keep hidden outcomes out of both arms.

Match rounds by model, seed and condition. At round N the fresh allowance is
N times the per-upgrade cap (default 32,000 input plus output tokens). Compare
actual usage too. Use the [full protocol](README.md#evaluation-protocol-v1)
for reported comparisons. Label targeted smoke checks separately.

## Decision points

Allow one revised attempt per failed check. Document changes before rerunning.
If the same check fails twice, stop expansion and report what failed.

1. **Week 1 — Validate the checker.** Pass every correct implementation and
   detect every deliberately broken one. Visible tests must miss some defects.
   If they catch everything, try a second provider or asynchronous settlement.
2. **Week 2 — Establish a useful difficulty range.** Run the first three tasks
   with two models and five seeds, with and without “handle retries and duplicates.”
   If all pass, combine faults. If all fail, clarify the contract or simplify
   variants. If the hint closes the gap, redesign the tasks before proceeding.
3. **Week 3 — Test iteration.** Before running, specify the minimum meaningful
   rate difference and how to assess uncertainty. Compare all five rounds with
   matched fresh builds. If evidence does not support an iteration effect,
   restrict the paper to the visible versus hidden evaluation result.
4. **Week 4 — Decide whether to scale.** If all checks pass, target 30–40
   variants. Seek $5,000–$15,000 in sponsorship. Reconcile the
   [forecast](results/budget.md) with actual pilot costs before scaling.

## Research and adoption

Verify related work before making novelty claims. Compare repeated edits
(SlopCodeBench), fault injection (ReliabilityBench, SREGym and Idempotency Is
Not Recovery), replay (Hone), design (ServerBench) and compute controls
(Harness-Delta Attribution and SEAGym). Track sources and unverified leads
from the original plan in Notion.

Over four weeks, interview 10–15 people including 5–8 post-training researchers
or environment buyers. Ask about past failures, rollout costs, reward hacking
and ownership of safety rules. Discuss authorship and responsibilities with
Vineeth. Count a dated pilot backed by a budget owner or a paid task set as
commercial evidence. Without that commitment, prioritize publication and
release of the checker if the research checks pass.

## Later work

Keep paper one focused on payments. Validate additional service families before
studying self-modifying agents with matched compute. Test partitions, read and
write workloads, recovery and scale once results hold across seeds. Package an
RL environment when a training team requests it. Consider hosted verification
after three teams share incidents and one funds a pilot.
