# Project progress

Updated 2026-12-18 · **Preparing the pilot**

## Evidence so far

- [Week 1 passed](results/week1_validation.md). All 442 checks were valid.
  Three correct implementations passed. The checker caught all ten broken
  versions, including nine the visible tests missed.
- The [offline runner](README.md#five-round-experiment) supports five upgrades,
  fresh controls, hints and matched budgets. Scripted outcomes validate grading
  only. The [cost forecast](results/budget.md) is an estimate.

## Next session

1. Implement the live adapter with an offline test double. Check prompt isolation,
   fresh-session resets, token accounting and cap enforcement.
2. Verify isolation for submitted code. Rehearse both pilot conditions offline.
3. Confirm the two models, current prices, approved credits and spending limit
   before requesting a paid run. The $1,000 pilot budget is pending.
4. Record the minimum meaningful gap and analysis rule in [the plan](PLAN.md)
   before starting the five-round comparison.

Track papers, outreach and funding in Notion. Keep large run archives in Drive.
