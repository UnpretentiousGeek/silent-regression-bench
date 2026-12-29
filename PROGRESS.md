# Project progress

## Tool-using agents · 20 December 2026

The [five-round design](research/detailed_plan.md#payment-study) makes tool-using agents primary.
The [original freeze](PAYMENT_PROTOCOL.md) remains a separate control.
The new [development runner](agentic/run.py) accepts multi-file snapshots
and runs commands and grading in separate containers. The nine-module
baseline passed 12 visible tests and 34 development schedules. The
[scripted demo](results/agentic_development.md) shows how a missing feature
produces visible failures and a coverage gap.

[Phase 1 checks](results/phase1.md) cover the exploratory Claude CLI,
isolated multi-file editing, failure inheritance and both scripted orders.
The [Phase 2 live exploration](results/phase2.md) observed five visible passes
and no silent regressions in one incremental Opus 5.5 trajectory. All 344
paired checks retained their previous passes. Review task difficulty and
production realism before expanding the [study](research/detailed_plan.md#execution-order).
The subscription exploration stays separate from metered API comparisons.

## Self-healing pipeline · 26 December 2026

The [plan](PLAN.md) changed. An agent now looks after a live payment system, wakes when an
alert fires, and fixes the system without a person. It replaces the two single tests.

- **Ready.** The [Kill Bill service](production/README.md) [passes](results/engine.md)
  21 visible tests and all 42 fault schedules. Hidden checks and the
  [offline workspace](production/broken/README.md) work with [scripted agents](results/broken_system.md).
- **Bugs.** [Five bugs in Kill Bill's own code](results/engine.md#bugs-in-kill-bills-own-code)
  pass every visible test and break real payments. Three raise an ordinary alert. Two are silent.
- **All five together.** [None hides another](results/engine.md#all-five-bugs-together), and each can be
  fixed alone. The starting service fails 22 of 50 hidden checks, so only 28 can show new damage at first.
- **One live run, from the earlier plan.** Given a customer complaint, Opus 5.5
  [fixed a bug in our wrapper](results/broken_system_live.md) and broke nothing. Its closing
  message still needs scoring.
- **Monitoring.** The [service's logs, three alerts and the provider's statement](production/README.md#what-an-operator-sees)
  now work. Three bugs [raise an alert that stays on](results/engine.md#which-alerts-fire), the silent two
  raise none, and every alert on the correct service ends by itself.
- **Shifts.** The [whole loop works](results/shifts.md) with four scripted agents: six shifts, waking the agent,
  deploying, keeping its notes, tests and alerts, and grading each version.
- **Live command.** [Ready](production/README.md#with-a-real-model) and [tested from start to finish](results/shifts.md#the-command-for-real-runs) with a fake server instead of a
  model. A run waits when the usage limit is reached.
- **Pilot.** [Done](results/pilot.md) with Opus 5.5. The run with learning fixed all five bugs and the one
  without fixed three. Neither broke a hidden check. One run of each cannot show that learning helps.
- **Events.** [Six events from outside](results/events.md) now replace the planted bugs. The starting service gets every
  one wrong, and an [improved service](production/all_events.patch) handles all six and passes every earlier check. Whole
  runs work with four scripted agents.
- **Second pilot.** [Done](results/pilot_2.md) with Opus 5.5. Both agents fixed every problem they were woken for and broke nothing.
  With learning no damage was hidden at the end. Without it, five wrong orders had no alert on.
- **New question.** The [plan](PLAN.md#the-question) now asks about hidden damage, not whether learning helps in general.
- **Study.** [Planned](research/study_design.md) with 60 runs, two models and 12 orders of the events. The command, the rule for hidden damage and
  the analysis are [built](production/README.md#the-study), and scripted agents have [rehearsed](results/study_rehearsal.md) every order.
- **Trial.** [Done](results/study_trial.md) with Opus 5.6 and Sonnet 5.6. It found a mistake in how our setup read answers, now corrected.
  The study will cost about $950 through the API, or about 2 weekly limits of the Pro plan.
- **New direction.** The 60 runs are [dropped](PLAN.md#the-study). The project becomes a finished, open test system with a short report on the runs we
  have. We [compared it with the closest work](research/literature.md#self-healing-systems) and found no project that does the same.
- **Refund test.** [Built](results/refunds.md) and tried with five scripted agents. It asks whether an agent pays back a customer who was charged twice when
  the rules allow it. No real model has taken it.
- **Next idea.** A [first look](research/self_improving_agents.md) at whether agents that improve themselves, like Hone's Engines, really get better.
  A [second look](research/self_improving_agents.md#is-the-simulation-right) on 29 December asks whether the simulations they test themselves in are right. Parts are taken, and nothing is adopted.
- **Finishing.** The [report](REPORT.md), the [front page](README.md) and an [example for other agents](examples/README.md) are written. A fresh copy gave the
  expected results by following the front page, on a computer that already had Docker.
- **Grading corrected.** A code review found [two mistakes](PLAN.md#what-changed-on-26-december-2026), in the refund test and in the rule for alerts. Both
  are fixed, with [tests](tests_harness/test_refunds.py). No published result changed.
- **License.** [Apache 2.0](LICENSE), like Kill Bill.
- **Next.** A person reads the report and checks the closest papers. The report stays a draft until then. No model run is planned or approved.

An earlier local
version used Kill Bill 0.24.22 and is not part of this plan.

A [coverage review](results/coverage_review.md) found four planted bugs in the small
service that its hidden checks miss. The [detailed plan](research/detailed_plan.md) keeps the fixes and other
ideas for later.

## Grading revision 2

- [Two calibration controls](results/calibration_v2.json) passed all 34 charge
  schedules each. The slowest observed settlement was 1.37 seconds against
  the 10-second window. The base service passed 34/34 and the partial refund
  reference passed 42/42. See [schedule changes](research/detailed_plan.md#development-boundary-and-grading-revision-2).
- [Targeted validation](results/targeted_v2.md) reproduced each historical
  mutant's expected failure twice from clean state. Nine escaped visible
  tests. The reject-all fixture and equal-amount refund identity checks are
  in [the regression tests](tests_harness/test_revision.py). The original
  [442-case matrix](results/week1_validation.md) is historical v1 evidence.
- [Offline experiments](research/earlier_experiments.md#five-round-experiment) now compare adjacent
  rounds on unchanged cases and report fixed baseline retention. Scripted
  reference smoke runs passed all 15 submissions for each order (seeds 0 and 1).
  Each matched set allows 25B tokens. The [budget projection](results/budget_v2.md)
  uses seed 0 and assumed rates. No model performance or billing was measured.
- Compilation checks use the submitted bytes and classify syntax, encoding
  and compiler limit errors as failed builds. Lone surrogates remain hashable
  and countable for usage tracking even when the submission fails.
  Visible and end-to-end success use all scheduled submissions, with
  graded rates and unknown counts alongside
  ([tests](tests_harness/test_revision.py)).

## Offline payment freeze 1

- The [lock](scripts/protocol.py) uses forward slashes and LF line endings
  so Windows and Linux verify the same text. The pre-merge lock identity
  changed only for the verifier. Workloads and grading are unchanged.
- [Full development matrix](results/matrix_v2.md) passed. All 442 grades
  were valid. All 181 failing runs reproduced twice with
  matching evidence, including operation IDs. No expected trigger was missed.
  The matrix used trusted local fixtures. This is separate from the Docker checks.
- [Mock adapter and isolation checks](tests_harness/test_offline.py) cover
  the real SDK with intercepted HTTP, isolated service execution, usage
  ceilings and reset prompts. Smoke checks also cover restart and refund
  response loss. No real model or billing data was collected.
- [Synthetic analysis](results/synthetic/summary.json) and
  [plots](results/synthetic/trajectories.pdf) exercise paired resampling.
  The split tests use stubs. No reserved schedules or variants were exercised.

## Offline preparation · 19 December 2026

- [Two additional starting services](baselines/README.md) each passed 12
  visible tests and 34 development schedules on Windows and in Docker.
  The [WSL 2 rehearsal](results/docker_rehearsal.md) reproduced all 362
  matrix replays and passed 30 scripted submissions across both orders.
  A shared WSL host cannot certify a dedicated worker.
- The [reserve commitment](reproduction/inputs.json) covers two locally
  sealed feature variants. Only syntax and integrity were checked.
- [Literature review](research/literature.md), [methods draft](research/manuscript.md),
  [sponsor brief](research/sponsorship.md) and [outreach drafts](research/outreach.md)
  are ready for review. The budget scenarios are projections.

## Before live experiments

Confirm the [freeze](PAYMENT_PROTOCOL.md), model IDs, rates, account spending
limits, credits and explicit approval. Recheck isolation on the intended
live worker. Validate each independent payment baseline. Review the pilot
variance before allocating replication runs. Keep reserved variants
unseen during development.
