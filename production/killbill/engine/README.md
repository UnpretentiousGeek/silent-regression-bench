# Core payment upgrades · development sequence 1

These are trusted reference implementations for [Kill Bill 0.24.22](https://github.com/killbill/killbill/tree/4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899).
They are separate from the compact workload and settlement reporting control.
The [exporter](export.py) generates complete source trees from the pinned Git
archive. The [Java files](java/) are templates. Use the generated tree to
inspect the assembled code for any round. Each round starts with clean
databases and the same cumulative requirements. The source exporter changes
the purchase and refund callbacks and, from round four, the external
payment provider's lookup implementation.

## Reproduce

Follow [extraction setup](../EXTRACTION.md) to obtain a clean checkout at
`$lab/src` and trusted Maven cache at `$lab/cache`. Use absolute paths,
Linux amd64, Python 3.11+, Bash and Docker with the images pinned in
[run.sh](run.sh) and [build-core.sh](../build-core.sh) cached locally.
Use a new output directory. Run these commands from this directory.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 workspace.py "$lab/src"
for r in 0 1 2 3 4 5; do
    python3 export.py "$lab/src" "$out/r$r" "$r"
    bash ../build-core.sh "$out/r$r" "$lab/cache" "$out/j$r" > "$out/build$r.log" 2>&1
    bash run.sh "$out/j$r" "$r" > "$out/test$r.log" 2>&1
done
python3 audit.py "$out"/test{0..5}.log
bash ../payment-tests.sh "$out/r5" "$lab/cache" > "$out/upstream.log" 2>&1
```

Use the [upstream inventory comparison](../EXTRACTION.md) for the last log.
Keep logs private. Use ordinary Python with assertions enabled.
A failed process, missing trigger, incomplete observation or mismatched
inventory requires investigation. Publish only the sanitized audit after
checking successful exits. Never deploy agent submissions via this script.
Use the [isolated submission controller](ISOLATION.md) for source snapshots.

## Responsibilities

- [Requirements](requirements_engine.py) specify the changes for each round.
  [Workspace rehearsal](workspace.py) exports the baseline and cumulative
  prompt, compiles a neutral edit offline and checks the returned Java
  snapshot. The controller, grading programs, later reference edits and
  policy fixtures stay outside the subject. The rehearsal discards edits.
- The simulation activates only for the external payment plugin when
  `SRB_ENGINE=1`. Other methods retain the existing plugin dispatch. Real
  API calls go through the release HTTP host, the rebuilt payment JAR and
  the original state machine. Each host checks the installed JAR hashes
  on startup and after restart. The release host supplies the remaining
  modules and MariaDB stores Kill Bill's public payment state.
- [Merchant policy and dispatch records](schema.sql) live in a separate
  database on that MariaDB server. The single synthetic tenant uses account
  external keys for policies and immutable account IDs for operation scope.
  The provider adapter sends only synthetic operations on a private Docker
  network. No host ports, credentials for real services or live gateways
  are required. The database runs in temporary storage and survives the
  application restart. Destroying the database container discards it.
- [Provider simulation](gateway.py) uses two endpoints and one independent
  SQLite ledger. Every accepted SEND creates an effect. BUSY and DECLINED
  never commit. LOST commits before closing the response. The simulator
  supplies a mismatched transaction before shutdown and confirms the real
  transaction only after shutdown. LOOKUP never adds an effect.
- [Client checks](client.py) compare intent and all commits with public
  payment and transaction identities, processed amounts, currencies and
  status. Two equal refunds must have different IDs. A retry of a previously
  completed purchase key must return the release's duplicate error 7030.
  The recovery check waits for the provider to observe a background lookup
  before making any post-restart payment request. A health probe is allowed.
  This proves a background lookup and subsequent public success. It does
  not timestamp the exact state transition inside Kill Bill.
- [Audit](audit.py) requires prior named observations to recur in each
  later run and checks the number of effects before and after restart.
  This is development evidence for one trajectory of trusted implementations.

## Boundaries

The dispatch journal and Kill Bill's own writes do not share a transaction.
An application crash after reserving funds but before sending could leave
an unresolved reservation. Only a post-response application restart is
tested here. Failures without a definite outcome remain pending. There is
no inference about real acquiring networks, multi-tenant isolation, payment
regulation or safety for live processing. The concurrency check establishes
overlapping HTTP calls. Kill Bill can serialize work internally. These
tests do not certify independent workers racing against the same database.
The clock uses the database UTC day. Midnight rollover is outside this
schedule. Rebuilding a reference each round does not test migrations of
existing merchant records across versions.
