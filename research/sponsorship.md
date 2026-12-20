# Sponsor a replication of the payment upgrade study

Review draft · 20 December 2026

## The decision

When a coding agent passes the tests for a new payment feature, can a team
still rely on a previously verified recovery path? We plan to compare
incremental edits, fresh rebuilds and a fixed recovery checklist. Agents
can edit multiple modules, run tests and debug before submission. We will
request metered inference support after measuring actual cost and variability.
Separate pilot credits remain pending.

## Evidence so far

We exercised 13 payment implementations across 34 development scenarios.
The [checker](../results/matrix_v2.md) detected all ten deliberately broken
versions. Nine passed their visible tests. Each of 181 failing runs reproduced
twice from clean state. [Two more starting services](../baselines/README.md)
passed the same development cases. These are tests of the measurement
method. We have no model failure rate to report yet.

## What support would fund

1. **Before sponsorship.** Confirm isolation, model versions and the cost
   ceiling. Use approved pilot support to compare three upgrades with and
   without a short hint. Run separate five-round agent sets to measure the
   variance of the final paired contrasts. Share a cost and precision memo.
2. **On agreement.** Fix the set count and implementation coverage before
   examining held-out outcomes. Run matched sets on reserved payment
   schedules. Release funds against measured usage in agreed increments.
   Stop at the authorized cap and report any shortfall.
3. **At completion.** Deliver a methods report, per-model estimates with
   uncertainty, invalid and missing counts, redacted failure examples,
   reproducible commands, checksums and a spending reconciliation. Report
   null and negative results. No sponsor veto over findings or publication.
   Keep reserved tests private during evaluation.

## How we will size the request

The [scripted cost projection](../results/budget_v2.md) covers a single-file
control. It cannot price a tool-using agent that repeatedly reads command
output and edits source. The earlier $5,000 and $15,000 scenarios remain
unverified for this design.

For each model and implementation, [measure](../agentic/cost.py) the billed cost of all 15
submissions in a matched set. Multiply the average cost by the number of
sets required by the [precision rule](../agentic/PROTOCOL.md#analysis).
Sum across approved combinations. Report cost variation and any requested
contingency separately. Exclude pilot usage, hosting and labor. If funding
falls short, disclose the achieved precision and label the study exploratory.

## A useful first conversation

Would your evaluation team review one redacted lost-response case and the
proposed comparison? We would like to learn which failure evidence would
change a release decision and whether credits or direct inference funding
could support a prespecified replication.
