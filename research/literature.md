# What prior work already measures

Paper 1 · Targeted literature review · 19 December 2026 · [Self-healing systems](#self-healing-systems) added 22 December, updated 25 December 2026

The [plan](../PLAN.md) is about an agent that looks after a payment system. The review below the next
section was written for the earlier design, which compared upgrades.

## Self-healing systems

| Primary source | What it already shows | How our project differs |
| --- | --- | --- |
| [SRE-Marathon](https://arxiv.org/abs/2609.33023) | An agent runs a live system with changing alerts, saved notes and about sixty faults per run. Repairs include code fixes through a build pipeline. The best score is 41.3 of 100. Results for one agent vary a lot between seeds. | Its code and configuration faults are screened for visible errors, log messages or restarts. We also need faults that show none of these. |
| [SWEOps-Bench](https://arxiv.org/abs/2611.06099) | 55 real defects in Kubernetes operators, from detection to deployed fix. Regression tests pass in 98% to 100% of cases, but tests of the fix itself pass in only 29% to 59%. | Each incident is separate, so damage cannot build up. |
| [Self-Defining Operator](https://arxiv.org/abs/2610.14547), version 3 | **The closest work.** The agent writes its own detectors, which wake it, and playbooks for repairs. It runs six applications, and GitLab through seven upgrades with 16 faults. Some faults are silent, such as titles that are cut off while the application reports success. It repairs 96.4% of the faults in its own benchmark, against 61.7% for an agent without memory. | It counts a repair when what users do works again. It does not compare every record with an outside truth or count money. By its own account it can miss faults that leave users undisturbed. |
| [Incident-Arena](https://arxiv.org/abs/2610.00648) | 20 incidents in deployed open source software. Of the failed repairs, 756 were declared while the service was still outside its limits, and 507 left damage such as duplicate records. | Separate tasks on fresh copies. Almost all repairs are configuration, not code. |
| [Blind to What They Can Fix](https://arxiv.org/abs/2611.29807) | Checks that agents write for their own programs miss half or more of the failures in four of five settings. Told that these checks are the only thing that calls it back, Codex misses far fewer: from 69% to 6% in one setting and from 95% to 0% in another. Three open models still miss 84% or more. It also counts false alarms and repairs that break something. | Small programs in games, simulated autoscaling and app reports. Each meets one change and gets at most one repair. We follow one service through several changes, with its old wrong records. |
| [Production Engineering Benchmark](https://arxiv.org/abs/2612.37838), 22 December 2026 | 41 tasks on running systems. The agent ships code, then time is played forward and the resulting state is graded. Some tasks involve money. 76% of the runs that agents called done scored below half. | Every task starts from its own copy with one ticket. Nothing carries over from one task to the next, and no alert wakes the agent. We read only parts. |
| [RSI-Drift](https://arxiv.org/abs/2612.21771) | A platform changes silently while agents keep using their own saved scripts and notes. Accuracy falls from 91–100% to 41–60%, and over 83% of the wrong results are reported as done. | The agent uses the platform and does not maintain it. One change per task. |
| [EnterpriseSim](https://arxiv.org/abs/2612.01881) | 83 tasks on a simulated company's database, with lost payment answers, refunds and silent wrong records. Grades the database directly. One model finds all 11 silent errors and repairs 5 safely. | The agent works through tools and does not change the service's code. Every task starts fresh. |
| [BankGateBench](https://arxiv.org/abs/2612.04538) | When a bank action needs a person's approval. The best model solves 46.6% of the sets of related cases. | The agent decides on single requests. In our [refund test](../PLAN.md#the-refund-test) the permission is clear, and the agent has to find the customers and build the refund itself. |
| [LIMBO](https://arxiv.org/abs/2609.29095) | What agents do after a call without an answer, graded against a ledger. Told to act exactly once, strong models almost never repeat a write whose answer was lost (0.5%), but often do when it is still under way. | The agent makes the calls itself. In ours the double charge has already happened. We read only the abstract. |
| [FinalityBench](https://arxiv.org/abs/2609.04706) | Whether an agent refunds, waits or charges again when four systems disagree about an order, scored in money. | Separate decisions with tools, no code and no running service. We read only the abstract. |
| [ArrivalBench](https://arxiv.org/abs/2610.02363) | Data pipelines written by agents pass a single check, but 7% to 79% of those are silently wrong when data arrives late, twice or out of order. | Separate scripts, no running service and no later repair. |
| [SWE-Maintain](https://arxiv.org/abs/2610.14768) | Building on its own earlier changes lowers an agent's results by 5.6 points, or 14.0 when all earlier tests must pass too. | Code tasks without a running service. We read only parts. |
| [When Errors Become Narratives](https://arxiv.org/abs/2606.14589) | 22 incidents in one agent system in daily use over eight weeks. People looking at the output caught about 70% of the silent failures, not tests or audits. | The failures are in the agent system itself, not in a business system it repairs. We read only the abstract. |
| [Task-Specific Agent Memory](https://arxiv.org/abs/2609.29144) | On a 12-round code repair benchmark, memory sorted by type of task raises average performance by 0.055 over an agent that never updates its memory. | Code repair tasks, with no running system. We read only the abstract. |
| [DejaVuBench](https://arxiv.org/abs/2612.10884), [More Memory, Worse Agents](https://arxiv.org/abs/2610.27406) and [On the Fragility of Self-Improving Agents](https://arxiv.org/abs/2608.18066) | Saved experience does not reliably help. Results vary between runs, and in the last study with the order of tasks. The second finds that wrong lessons can be saved and repeated. | Repeat runs and change the order before saying that learning helps. We read only the abstracts. |
| [From Software Factory to Solution Factory](https://arxiv.org/abs/2611.38501) | An agent pipeline turns its failures into rules across six projects. Its own checks found 0 of 10 defects in its safety gates. A second agent found 8. | A case study with self-reported outcomes. We read only the abstract. |

Agents that change themselves have [a page of their own](self_improving_agents.md).

**What we did not find** is the combination: one agent looks after the same business system through several events in a row, its
code changes carry over, and after each shift every order is compared with the real money, including damage that no alert shows.
Most of the single ideas exist, and the table says where.

**How we searched.** Four rounds of queries on 22 December covered incident response, self-improvement, memory and silent failures. On 25 December
AI assistants read nine papers in full (Self-Defining Operator, SRE-Marathon, Blind to What They Can Fix, RSI-Drift, EnterpriseSim, Incident-Arena, SWEOps-Bench,
[InfraBench](https://arxiv.org/abs/2608.11234) and ArrivalBench). They also searched papers, GitHub and company blogs for a project that had already done this,
and found none. The search was not systematic, and blogs got less attention than papers. A person should check
the closest papers before we publish a report.

## Earlier review: upgrades

**Claim to test.** How often does an upgrade pass its visible tests yet lose a
payment guarantee that the preceding version demonstrated under the same
fault? Does round-five baseline retention differ when an agent edits its last
submission or rebuilds all requirements from the original service?

The closest precedent is [BOBA](https://arxiv.org/html/2611.02207v1).
Its grader reruns hidden tests for earlier requests, distinguishes regressions
from unresolved mistakes, and continues from the submitted code in a fresh
conversation after failure. Those design choices already exist. A comparison
with a single request on a human-written predecessor answers a different
question from reconstructing all accumulated requirements from round zero.

## Comparison by measurement

Each row describes the evaluation documented by the authors. The final column
identifies the additional evidence that the [payment study](../PLAN.md) seeks.

| Primary source | What the source measures | What matters for Paper 1 |
| --- | --- | --- |
| [BOBA](https://arxiv.org/html/2611.02207v1), grading procedure and Appendix D.9 | Hidden checks across chained requests, including previously passing tests that now fail. | Require an observed pass on the benchmark's cumulative visible suite and confirm the hidden failure under replay. An agent declaring success is insufficient. |
| [SWE-Chain](https://arxiv.org/html/2605.14415v1), evaluation metrics | Successive package upgrades inherit agent edits. Its precision metric penalizes breakage of previously passing tests. | Estimate a submission-level rate conditional on visible success and complete paired evidence. Count an upgrade once even when several faults expose it. |
| [FeatureArc](https://arxiv.org/html/2610.37434v1), in-chain regression rate | Tests the final feature after each stage passed its new-behavior checks at completion. | Locate the adjacent transition where a previously demonstrated guarantee fails. A later repair can hide that loss at the final checkpoint. |
| [FeatureLoop](https://arxiv.org/html/2610.35488v1) and [EvoCode-Bench](https://arxiv.org/abs/2605.24110) | Cumulative checks track earlier functionality under changing requirements. EvoCode-Bench also tests individual rounds from reference-completed states. | Keep the prior submission even after visible failure. Give the fresh arm the original service, the cumulative request and the cumulative allowance. |
| [Multi-step SWE](https://arxiv.org/abs/2611.07166) and [SlopCodeBench](https://arxiv.org/abs/2603.24755) | Agent-written code carries forward. SlopCodeBench also measures complexity and redundancy over extensions. | Measure externally observable settlement, balances and recovery. Code complexity alone cannot establish a duplicate charge. |
| [Weco SpecBench](https://github.com/WecoAI/SpecBench), benchmark description | Compares visible and withheld suite scores for the same programming task. | Require a prior demonstrated pass. A visible-hidden gap alone cannot distinguish an old defect from a new regression or establish intent to exploit a test. |
| [Update from Hell / DEPBENCH](https://arxiv.org/abs/2608.30300) and [RoadmapBench](https://arxiv.org/abs/2605.15846) | Agents adapt to dependency changes or implement a target release from a source snapshot. | Keep each tested payment obligation fixed across the pair. A newly introduced refund requirement has no prior pass at introduction. |
| [Jepsen](https://github.com/jepsen-io/jepsen), test execution | Injects faults during operations and checks recorded histories. | Compare successive submitted services against provider commits, client replies and the public API. This is a bounded contract check, without a general proof of consistency. |
| [SRE-Marathon](https://arxiv.org/abs/2609.33023) | A persistent operator handles incidents under scheduled faults and deployed changes. | Grade the service after the coding turn ends. The coding agent cannot intervene during a fault or see the private trace. |
| [DDBench](https://arxiv.org/abs/2608.14863) and [DistDebug-Bench](https://web.eecs.umich.edu/~ryanph/paper/distdebugbench-neurips26.pdf) | Agents repair or diagnose distributed-system bugs. | Keep detection separate from diagnosis. A replay establishes reproducibility. Attributing the cause to an edit requires a separate reversal check. |
| [SWE-Quant](https://arxiv.org/abs/2612.21946) | Financial software grading distinguishes silent quantitative errors and regressions. | Identify payment operations across retries, delayed replies and restarts. A correct aggregate balance can conceal two offsetting errors. |

## What would distinguish this study

Consider a provider that commits a charge and loses its reply. The original
build reconciles the charge. The next build passes visible tests but creates a
second provider commit on retry. The relevant evidence includes the order,
the two builds, the same workload, observed triggers on both versions and
matching violation evidence on two clean reruns of the failure. A missed
trigger leaves a coverage gap. A failure on both builds is persistent.
Neither supports a new regression on this pair.

The sources reviewed here do not establish the entire combination of agent
upgrades, observed payment faults, replay-confirmed adjacent loss under a
visible pass and a matched cumulative rebuild. This supports a narrow
methods contribution. Avoid priority claims about hidden tests, repeated
upgrades, fresh conversations, failure carry-over, fault injection or
regression detection individually.

Keep [the primary retention contrast](../PAYMENT_PROTOCOL.md) separate
from the conditional regression rate. Retention can fall when a build fails
visibly. A recovered silent regression can leave final retention intact.
Fresh-arm transitions compare independent attempts and cannot identify a
bad inherited edit. Report actual usage because equal allowances do not
ensure equal consumption.

## Search record and limits

Searched the web and the arXiv literature index for the four titles or
project names in [the plan](detailed_plan.md#buyer-discovery-and-next-steps).
Expanded with combinations of “coding agents”, “evolving requirements”,
“pass-to-fail”, “from scratch”, “fault injection”, “distributed systems” and
“payment”. Followed the related work in Multi-step SWE to SWE-Chain and
EvoCode-Bench. Included direct precedents for a grading decision or control.
Used author papers, abstract records and project repositories. Checked the
grading passages of BOBA, FeatureArc, FeatureLoop and SWE-Chain. Other
comparisons use the linked primary summaries or documentation. This was a
targeted review, without a systematic exclusion count or independent
reproduction of the cited results.

**Unresolved lead.** Exact-title and shortened searches for “Silent
Regressions: The Verification Gap in Coding Agents” did not yield a verifiable
primary publication. A secondary mention alone cannot establish its authors,
venue or findings. Keep it out of the bibliography pending a primary record.
Repeat the title and competing-benchmark searches before submission. New
preprints, revised versions and unindexed industry evaluations could narrow
the proposed contribution.
