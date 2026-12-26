# Phase 1 payment harness verification

20 December 2026 · Offline development controls · No live inference

## What the checks establish

The [final rehearsal](https://github.com/UnpretentiousGeek/silent-regression-bench/actions/runs/50717149850)
at [bbff4e1](https://github.com/UnpretentiousGeek/silent-regression-bench/commit/bbff4e18d83e2150754aa807e1087cf745a37bc9)
ran both feature orders and all three arms on fresh GitHub-hosted Ubuntu
24.04 workers. Each worker used Python 3.12, the pinned Docker image and
the same nine-module payment baseline. A worker made edits in order and
graded up to three independent scripted snapshots concurrently. No worker
received subscription credentials, API keys or reserved inputs.

| Round | Cases per worker | Across six workers |
| --- | ---: | ---: |
| Baseline | 34 | 204 |
| Partial refunds | 76 | 456 |
| Async settlement | 77 | 462 |
| Cache or batching | 78 | 468 |
| Batching or cache | 79 | 474 |
| Retry policy | 80 | 480 |
| Total | 424 | 2,544 |

All 30 submissions passed their cumulative visible tests and 2,340 development
cases. The 204 baseline checks repeat the same 34 cases six times. These
checks verify harness operation. They do not measure agent performance.
Seed 0 introduces caching first. Seed 1 introduces batching first.

The [scripted control](../agentic/rehearse.py) replaces the implementation
with the cumulative reference and a separate entry point every round.
Before replacement the editor checks the prior module's SHA-256 on disk
for incremental arms and its absence for fresh starts. It also checks for
loopback-only networking and the absence of the Docker socket and harness.
These checks extend the [first rehearsal](https://github.com/UnpretentiousGeek/silent-regression-bench/actions/runs/50701443533).
The counts above cover the final run alone.

The editor runs a visible health test before it submits. A fresh conversation
starts each round. The independent grader checks all expected cases and
rejects missing triggers, duplicate case names and invalid grades. This
control does not show that a model can extend the original architecture.

## CLI boundary

[Claude Code 2.1.353 integration](https://github.com/UnpretentiousGeek/silent-regression-bench/actions/runs/50716997625)
passed the executable test and 94 other tests at
[revision dfcc145](https://github.com/UnpretentiousGeek/silent-regression-bench/commit/dfcc145119ae6800e86c20755c0bbef336e9cd24).
The executable contacted a loopback responder with fake credentials.
A scripted response passed through the CLI, wrote a file in the isolated
editor and returned command output to the next request. Native tools were
absent, and the first prompt did not carry into the next independent request.

A [separate five-round check](../tests_harness/test_agentic_cli.py) used
scripted CLI replies, real editing containers and a deliberately invalid
first build. Round two found the broken file, repaired it and passed the
result to the next round. Grades besides the failed build were stubbed in
this test. The full workloads above used the independent grader.

A synthetic 21-token response exceeded a 20-token allowance. The runner
saved the known usage and stopped before executing the command. The 19
input tokens included 11 ordinary, three cache writes and five cache reads.
No CLI price estimate was treated as an invoice.

## Before live exploration

Follow the [operator instructions](../research/earlier_experiments.md#exploratory-cli-adapter).
The offline checks do not establish model access, current quota, disabled
extra usage, real billing or a model failure rate. The compact baseline is
still the exploratory subject. Keep the held-out split sealed.
