# Hosted Kill Bill grader checks · 21 December 2026

We tested the final cumulative [core engine](core-engine.md) with scripted
Java snapshots on local WSL 2 and Docker. Kill Bill 0.24.22 used MariaDB
and a simulated provider. No agent, live gateway or customer data participated.
Keep these results separate from the compact and settlement experiments.

## Isolation

The [submission controller and reproduction steps](../production/killbill/engine/ISOLATION.md)
are at local commit `f3fcb11f021b60b263bcb7ab0f21f2bba497452b`.
The boundary test rejected nine malformed snapshots and classified invalid
Java as a build failure. An additional non-tar CLI input returned invalid
with exit 2. The documented reference tar passed through the final ledger
check with exit 0, independently of the repetitions below.

On both application boots, checks observed loopback only, no Docker socket,
no effective capabilities, active seccomp and no new privileges. A marker
in the simulator was inaccessible from the application. A file written in
the first application was absent from its replacement. Simulated cancellation
removed the containers. An injected configuration rejection stopped the
deployment before the class transfer.

Early setup attempts exposed missing trusted Java templates and a Docker
logging configuration problem. Both were fixed before measurement.
The boundary tests cover the local configuration and handled interruption.
The containers share a kernel and grade-local network. This leaves the live
worker and containment of hostile code unverified.

## Grader controls

Each variant compiled once. Each attempt used a new application, database
and simulator. Checks stopped at the first failure. Two variants could run
in parallel. The [observations](engine-host.jsonl) include elapsed seconds
excluding compilation, source SHA-256, outcome and checkpoint. The initial
exporter also printed the file count. Only those standalone count lines
were removed before sorting the records. The current exporter suppresses them.

| Final-round source | Expected checkpoint | Observed |
|---|---|---|
| Correct reference | After restart, final ledger | 3/3 passed |
| Disable permitted retries | Before restart, retry | 3/3 failed |
| Disable fallback to B | Before restart, fallback | 3/3 failed |
| Reject refunds for B purchases | After restart, first partial refund | 3/3 failed |
| Ignore confirmed lookup outcomes | After restart, public settlement | 3/3 failed |
| Reject an amount equal to the cap | Before restart, release | 3/3 failed |

The [audit](../production/killbill/engine/audit_host.py) matched 18 unique
attempts with regenerated sources and expected checkpoints. It rejected
copies with a missing row, duplicate row, replaced digest or altered checkpoint.
No measured deployment was invalid. The five edits test detection of specific
faults. They do not establish visible-test success, paired silent regressions,
model difficulty or sensitivity to other defects. No live pilot was started.
