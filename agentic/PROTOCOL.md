# Payment upgrades with tool-using agents

Paper 1 · Review draft · 20 December 2026 · Development only

This protocol changes how agents work and what they submit. Keep the
[freeze 1 control](../PAYMENT_PROTOCOL.md) intact. Report each study separately.
The [plan](../PLAN.md) defines the contrasts, outcomes and reserved cases.

## One round

Start a new conversation and a disposable editing container without network
access. Export the contract, cumulative task, provider, requirements, visible
tests and starting service. Give the model only the request prompt. Keep
credentials, the benchmark repository and grading results outside the container.

Each response contains one shell command or `DONE`. Agents can inspect files,
edit several modules, add tests and run `python -m pytest tests_visible -q`.
Each command starts in `/work` with up to 60 seconds. Return up to 8,192 bytes
of output in the next prompt. Keep feedback within the round.
Only UTF-8 files under `service/` persist. Supported extensions are `.py`,
`.json`, `.sql`, `.toml`, `.txt` and `.md`. The snapshot can contain up to
512 files and 2,000,000 serialized bytes. It must support `python app.py`.
Discard edits elsewhere. Grade the snapshot independently in a clean sandbox
with trusted cumulative tests, even when the agent reports failure.

Use the original tree for every fresh attempt. Each incremental arm inherits
its own last submission, including a failed build. Highlight the latest task
for incremental arms. Give only the guided arm the fixed recovery checklist.
Alternate cache and batching by seed parity. Keep the other upgrades in order.

## Allowances and evidence

The provisional development unit B allows 200,000 combined tokens, 600 seconds
and 20 model turns. Each incremental round receives B. Fresh round r receives
rB. A matched set allows 25B across 15 submissions. Repeated context, command
feedback in prompts, instructions, checklists and model output consume tokens.
The final fresh attempt receives 5B at once. Incremental agents spend up to
5B across five linked rounds. Earlier fresh attempts add 10B to experimental
cost and provide no code or feedback to the final attempt. This contrast
estimates strategy performance at equal cumulative opportunity. It cannot
separate inheritance from how agents allocate work over time.

These limits need calibration. They are neither observed usage nor a cost estimate.

Record the code revision, image, model version, agent configuration, service
digest, order, seed, limits, actual input and output tokens, turns, elapsed
time, stopping reason and metered cost. Keep scripted estimates separate.
Stop for reconciliation on uncertain billing, transport failure or overrun.
Preserve incomplete rows. Separate invalid grades from failed builds.

## Feasibility

Before viewing model outcomes, record the following checks for each revision.

1. Verify that an agent can change multiple files and run tests. Show that
   edits to visible tests cannot change trusted grades. Verify isolation,
   clean restarts, conversation resets, inheritance after failure and budget
   enforcement on a dedicated worker.
2. Require each starting service to pass all visible tests and 34 development
   charge schedules. Validate full scripted trajectories in both orders.
   Confirm expected triggers and reproduce failures twice from clean state.
   A smoke run cannot establish full coverage.
3. Before spending, pin the models, rates, allowances, stopping rules,
   implementation hashes and maximum charge. Obtain explicit approval.
   Target five development sets per approved model and implementation,
   using seeds 0 through 4 across all arms. Retain uniform success and
   failure. Report missing sets and investigate invalid grades. Version any
   development changes and keep earlier outcomes separate.
4. Proceed to replication only after validating the worker and estimating
   cost and paired variability from full agent sets. Freeze the agent
   protocol separately before held-out work. Keep reserved inputs sealed
   throughout development.

## Analysis

Use the v2 workloads, replay criteria, trigger accounting and held-out split
in [freeze 1](../PAYMENT_PROTOCOL.md). Compare unchanged obligations across
adjacent rounds. A silent regression requires a visible pass, prior pass and
confirmed failure. Report incomplete pairs and missing triggers separately.

Use the [four rates](../research/detailed_plan.md#analysis) and the
[prespecified estimator](../PAYMENT_PROTOCOL.md#analysis-before-outcomes)
within each model and implementation. Resample whole matched sets. Size
replication from the larger standard deviation of the two paired round-five
contrasts, with a five-percentage-point target half-width and a minimum of
30 sets balanced across orders. Use measured cost per set for funding.
Report null and inconclusive results. Keep the control out of agent estimates.
