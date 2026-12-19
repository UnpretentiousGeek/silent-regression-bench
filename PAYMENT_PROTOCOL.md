# Payment study · offline freeze 1

This freeze fixes the payment harness and analysis before any model outcomes.
It makes no claim about model performance. Report the lock identity, Python
and Docker versions, SDK, prices, immutable model ID, starting service hash,
task order, seed, hint, repair count and budget with each set. Any change to
locked inputs requires a documented new freeze and separate reporting.

## Design

- Five cumulative rounds. Use the contract, visible tests and protocol v2
  pinned schedules. Each full development submission receives 34 charge and
  42 refund cases plus each applicable later feature probe. Use the 12-order
  workload, at most eight initial attempts and three quiescence retries.
  Special probes retain their pinned sizes. Allow transient pending states and
  stale balances until ten seconds after recovery. No stale final snapshots.
- Match arms on implementation, model, agent, allowed tools (none), feature
  order and seed. Alternate the cache and batching order by seed parity.
  Start at the original service for every rebuild. Incremental arms carry
  the last submitted file. Use one fresh, single-message request per round,
  no repairs, 32,000 combined tokens and 300 seconds of model time per B.
  Rebuild round r receives rB. Each set gets 25B. Use one adapter worker.
  Count the checklist in the prompt. Record reported usage, cost at the
  specified uncached rates, wall time, turns and outcomes. A transport error,
  missing usage or budget overrun stops the set for reconciliation.
- Pilot with two approved versioned models and seeds 0–4, three upgrades with
  and without the exploratory hint. Keep both conditions. Full comparison
  uses all five rounds without that hint. Use independent approved payment
  baselines. Calibration controls are distinct from agent experiments.
- Development fault seeds 0–19 and named scenarios are public development
  inputs. Keep 100–119 and the variants named in PLAN.md reserved. Held-out
  fault evaluation uses 20 charge and 20 refund schedules, with shared named
  controls recorded separately. Never train, repair or tune against held-out
  results. This split tests new schedules only. Independently author and
  validate the reserved feature variants before claiming feature replication.
- Count a failure only when both clean replays match build, ordered triggers,
  rule multiplicity and evidence including operation IDs. Ignore elapsed
  values in deadline messages. Changed evidence or failed replay is invalid
  and requires investigation. Do not substitute missing or unfired triggers
  for a verified pass. No silent regression claims from unpaired observations.

## Analysis before outcomes

Primary estimand is mean round-five demonstrated baseline retention,
incremental minus fresh. Secondary is guided minus incremental. Weight each
matched set equally within model and implementation. Preserve the fixed
baseline from round zero. Use the lower retention bound (unknown cases
receive zero) for the primary estimate, show the upper-bound sensitivity
and worst-case paired bounds. A failed build retains zero under both bounds.
Report all four rates with the denominators in PLAN.md. Count visible and
end-to-end successes over all scheduled submissions. Report unknown counts
and graded-only rates separately. Keep invalid and incomplete rows. Do not
silently drop partial sets or pool hint conditions, smoke runs or splits.

Use 10,000 matched-set bootstrap draws with seed 7401, retaining all arms
and rounds together, and two-sided 95% percentile intervals. A single set
does not yield an interval. Report effect sizes and uncertainty even for null
or negative results. Threshold and precision choices for this freeze are
five percentage points for both minimum meaningful difference and target
half-width. Size independent held-out sets per stratum using the larger pilot
SD of the two paired differences, max(30, ceil((1.96 × SD / 0.05)^2)),
rounded up to balance orders. Use fresh trajectory seeds from 1000 upward.
Document exclusions before analysis. Label underfunded samples exploratory.
Trace representative first regressions and test minimal reversals separately.

Inventory and queue replication remain deferred. Reconsider only with
approved funding for the precision target, a validated baseline, checker and
isolated runner, and documented venue requirements. Never select by results.

## Operational boundary

Only synthetic data, trusted fixtures and mock HTTP responses are authorized
by this freeze. Before any paid run confirm provider approval, prices,
context and output caps, host quotas, isolation on the target machine and
the explicit spend ceiling. Do not interpret estimated token counts or
costs as a billing guarantee. Full v2 validation is a development check.
