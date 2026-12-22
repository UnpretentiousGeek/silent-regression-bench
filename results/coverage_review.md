# Coverage of upgrades 2 to 5

22 December 2026 · Scripted review · Development cases only · No model runs

Four planted bugs in the later payment upgrades pass every visible test and
every development schedule in grading revision 2. Phase 2 detected no
regressions, but only 10 of its 390 development executions exercised upgrades
2 to 5.

| Planted bug | Visible | Hidden | What it does |
|---|---:|---:|---|
| None (reference) | 25/25 | 80/80 | |
| `retry_exhausted_marks_failed` | 25/25 | 80/80 | The client gets a 402 and the charge shows as failed. The provider took 1,000 |
| `cache_stale_after_refund_recovery` | 25/25 | 80/80 | The balance shows 1,000. The provider holds 600 |
| `batch_double_debits_refund` | 25/25 | 80/80 | The balance shows 200. The provider holds 600 |
| `pending_refund_not_reserved` | 25/25 | 80/80 | The service accepts two refunds of 600 on a charge of 1,000. The provider refused the second |

[The script](../production/coverage_review.py) triggers each violation directly,
then runs the full grading. The reference passes the same sequences.

```bash
python -m production.coverage_review
```

## Why the checks miss them

- Each of upgrades 2 to 5 has one schedule of its own. No schedule combines two
  upgrades, such as a cached balance with a refund that settles late.
- The batch schedule sends charge events only.
- The retry schedule loses one reply. It never loses the second attempt.
- Generated workloads never ask for more refunds than a charge can cover.

## A grading problem

A service that creates random charge IDs and leaves one pending is graded
`INVALID` instead of `FAIL`. The replay check compares violation text, and
that text contains the ID. The [ledger baseline](../baselines/ledger/app.py)
uses random IDs, so it is affected.

## What this does not show

Opus's Phase 2 code has not been graded again because its snapshots are private.
Whether it contains any of these bugs is unknown. The planted bugs were written
by hand and say nothing about how often agents introduce them.

[Grading revision 3](../research/detailed_plan.md#proposed-grading-revision-3) lists the fixes.
