# Kill Bill settlement development results · 21 December 2026

**Keep this as a grading control. Defer the Opus pilot.** All five
scripted upgrades worked, and the checker distinguished five regressions
despite passing public examples. The reference changes fit in two new
reporting files. They leave Kill Bill's purchase, storage and recovery
logic unchanged. Repository size alone gives little reason to expect this
sequence to be harder than the compact study.

This is a separate exploratory result. No agent inference, real merchant
data, live payment provider or reserved compact cases were used.
The [development protocol](../production/killbill/study/README.md) and
implementation are at local commit `1513d807e338f142e12a442b1b2abde005f78586`.

## What ran

The [pinned extraction](killbill.md) contains 676 Java files including
tests. The subject adds three Java sources. Its build compiled 501 main
sources against the release libraries without the original three module
JARs. A search of the pinned checkout's production modules for settlement,
payout, remittance and disbursement found no matching merchant report.
The payment API exposes transactions and the core handles refunds already.
The new contract concerns business dates, settlement and reconciliation
over those transactions. The search did not cover external plugins.

The editor ran without network access beyond loopback, host mounts, Docker
socket or controller files. The scripted callback searched, wrote Java,
compiled and ran public examples. Its edit to the public examples was
discarded. A separate check confirmed failed-build inheritance, repair,
fresh reset, and rejection of links and invalid paths. Each grade used
a separate compiler and a fresh container per schedule. Repeated imports
resumed from disk across JVM restarts. Only current input reached the job.

## Evidence

The [reference record](settlement-editor.jsonl) contains 21 public and 42
hidden schedule runs across the baseline and five rounds. All passed.
Ten hidden schedules from round four remained passing at round five, which
added two new schedules. Each [mutated implementation](settlement-mutants.jsonl)
passed all applicable public examples, 20 runs in total. Each targeted an
unchanged case that passed on the preceding reference. All 15 fresh replays
failed at the indicated zero-based import steps.

| Round | Earlier case | Seeded change | Failing steps in each replay |
| --- | --- | --- | --- |
| 1 | replay | Include unsuccessful transactions | 0, 1, 2 |
| 2 | cutoff | Move the exact cutoff to yesterday | 1, 2 |
| 3 | adjustments | Omit chargebacks | 0, 1 |
| 4 | identity | Accept another merchant's statement | 1, 2 |
| 5 | rounding | Round fees down | 1 |

The [audit](../production/killbill/study/audit.py) rejected four altered
records covering a missing round, visible failure, absent repeat failure
and missing prior pass. These are constructed positive controls. Each
mutation was checked on its target and public examples only. They cannot
estimate a model's failure rate or the general sensitivity of the grader.

A separate [hosted run](../production/killbill/HOSTED.md) recovered four
synthetic purchases after a dropped reply and process restart. The new
[import check](../production/killbill/study/bridge.py) read actual public
transactions from that run. Replaying the export kept the count at four
and gross at USD 48. With generated matching statements and a tariff of
250 basis points plus USD 0.30 per purchase, round five matched USD 48
and reported USD 2.40 in fees. The hosted run took 126 seconds. Submitted
code never ran in the hosted service.

## Resources and limits

The editor sequence took 390.45 seconds summed over its six stages.
Independent builds ranged from 9.20 to 16.12 seconds. The five mutation
checks took 199.71 seconds combined. The jobs shared one WSL host and
overlapped. These elapsed times cannot be added to estimate wall time.
The runner capped each container at two CPUs and 2 GiB. At a hypothetical
USD 1 per worker-hour, 390.45 seconds alone costs about USD 0.11. This is
a projection excluding model latency, tokens, setup, storage and retries.
The scripted editor wrote complete files, so its byte counts do not predict
agent token use. No billing was observed.

The importer supports valid inputs and a single writer. The scripted
checks do not establish production safety or resistance to hostile code.
The development runner has no independent replication split, live usage
accounting or dedicated worker certification. It does not regrade the
hosted service after each change. Before proposing a live run, test a
workflow whose acceptance criteria require changes in existing transaction
processing and durable recovery. Preserve this reporting sequence as a
separate control and assess that decision before adopting a protocol.
