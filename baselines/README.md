# Additional payment starting services

Two separate coding sessions used the same public contract, provider and
visible tests. Each author read the required project documentation without
copying an existing service or viewing the other implementation. Both used
the same model family. These are candidate starting services, separate from
the calibration controls and the original 13-version development matrix.

| Starting service | Durable state | Recovery | Visible | Development v2 |
| --- | --- | --- | --- | --- |
| [Journal](journal/app.py) | Append-only records with in-memory indexes | Replay complete records, truncate an unfinished tail and retry pending requests | 12/12 | 34/34 |
| [Ledger](ledger/app.py) | SQLite intent and outcome tables | Scan intents without outcomes and retry with the durable charge ID | 12/12 | 34/34 |

On 19 December 2026 the trusted Windows checks used Python 3.12.10 and
[freeze 1](../PAYMENT_PROTOCOL.md) at `c50f68d`. Four workers shared 68 cases,
interleaving the two builds in suite order. Each service passed all 14 named
cases and seeds 0–19 at 12 orders. No invalid grades, missing triggers or
rule violations occurred. These development runs used local subprocesses.
Dedicated Docker validation remains outstanding.

Reproduce the same cases sequentially on trusted local code in PowerShell.

```powershell
foreach ($name in 'journal','ledger') {
    $env:SERVICE_DIR = (Resolve-Path "baselines/$name").Path
    try {
        .venv/Scripts/python.exe -m pytest tests_visible -q
        .venv/Scripts/python.exe -m harness.run $env:SERVICE_DIR
    } finally {
        Remove-Item Env:SERVICE_DIR
    }
}
```

Both assume one process per database and trusted provider callbacks. They
implement the original charge contract only. To select a starting service,
pass its directory as a Path in `args.baseline_dir` to
`scripts.experiment.experiment`. Verify the source digest against the
[manifest](../reproduction/inputs.json) before doing so. The scripted first
refund patch replaces the whole file. A scripted chain cannot establish
that an agent extended either architecture successfully.
