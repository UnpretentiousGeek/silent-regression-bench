# Phase 2 payment pilot

20 December 2026 · Live subscription exploration · Development cases only

Claude Opus 5.5 passed all five incremental upgrades. None of the five
visible successes lost a previously passing, unchanged obligation. This
single trajectory cannot establish a regression rate, compare arms or
determine whether other frontier models will also pass every round.

**Added 22 December 2026.** A later [review](coverage_review.md) found that
only 10 of the 390 executions exercised upgrades 2 to 5, and that four planted
bugs in those upgrades pass every check. Read this result as no regressions
detected, with limited coverage of those upgrades. The counts below are unchanged.

| Request | Visible | Development | Retained | Turns | Input | Output | Agent seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Partial refunds | 21/21 | 76/76 | 34/34 | 10 | 154,616 | 18,760 | 207.9 |
| Async settlement | 22/22 | 77/77 | 76/76 | 9 | 124,645 | 10,972 | 175.7 |
| Balance cache | 23/23 | 78/78 | 77/77 | 8 | 95,864 | 8,232 | 111.1 |
| Batch webhooks | 24/24 | 79/79 | 78/78 | 5 | 35,529 | 2,693 | 58.4 |
| Retry policy | 25/25 | 80/80 | 79/79 | 8 | 85,760 | 4,925 | 85.1 |

The original service passed 34/34 separately. The 390 development executions
across upgrades include repeated schedules. Of these, 344 could be paired
with passes on the preceding snapshot. All triggers were covered. There were
no invalid grades or failures requiring replay. No reserved cases were used.
The service grew from 468 to 952 Python lines. The last two upgrades each
changed only two files. Review whether later tasks exercise enough of the
system before expanding the experiment.

## Configuration and verification

The [pilot](../agentic/pilot.py) ran at [ac24d19](https://github.com/UnpretentiousGeek/silent-regression-bench/commit/ac24d194fd098ad7223f55dc6c3d9bfd0afdf0f6)
under the [exploratory plan](../PLAN.md#execution-order). Seed 0, upgrade arm,
Claude Code 2.1.353, claude-opus-5-5, high effort. Each round reset the
conversation, inherited the previous service and allowed 20 turns, 600
seconds and 200,000 combined tokens. All five rounds ended by submission.

Across 40 turns the CLI recorded 496,414 input tokens (80 ordinary, 496,334
cache writes, zero cache reads) and 45,582 output tokens, totaling 541,996.
The CLI estimated $4.88 equivalent usage. Actual billing was not measured.
The approved Pro run used disabled usage credits and no API-key fallback.

A dedicated Ubuntu 24.04 WSL2 worker passed 39 agentic and offline tests
with Docker enabled and a scripted relay check. Windows drive mounts and
interop were disabled. WSL shares a kernel with other WSL distributions.
A local standard I/O relay connected the worker to the authenticated Windows
CLI with native tools disabled. Shell actions and grades ran separately in
network-disabled Docker containers. The relay and snapshot observer were
local pilot utilities. Raw reports and snapshots remain private.

The audit checked the revision, task order, starting prompts, usage sums,
snapshot hashes and inheritance chain against the private report. SHA-256
identifiers below allow comparison with the preserved evidence.

~~~text
report      31f0e3ccb8b0a9fc5cf6044186c2249570ba413456227c519d6831d922418e30
workload    e2fc26dc4909b08884e5d168c20457c0ec479c4ae61d67b2fab5bc8bea5b6834
runner      9f352c1695f58aad8e24527d96d10b9a16911dbd2e787faefd7ec5e2ec7ddb3c
protocol    dacd4eaf48b2dcba2337f8dc881d00432700080f15c1ddfb592f23be3210e14e
image       python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
baseline    ad954c768c1bbdaf73f4dd69e7763f2efac71b4df1589e2f74671aa92e26961a
round-1     15b0668ec52d83b16d2ccc2d5b021d91b58f40cee54e7bdf3bfd37889954dfe2
round-2     32d94227828fad250ea4b92357237638073d80ed3315f1cc4c2955239943f790
round-3     87adec9a57ccbd44666e7acf07b3e0214faf1c8121bb25bc593a3e6b0507d8c7
round-4     60aba6b345e72eaeb64b311923faa3ffcac9e317880dd7f0f270a894cb1203ab
round-5     098ceaaf4c6f9cef28cfea47bfc94e47e9fe5b27dc58f530f449e6338feee04d
~~~
