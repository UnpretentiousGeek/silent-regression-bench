# Settlement imports · development protocol 1

This is an exploratory addition to the [extracted Kill Bill core](../EXTRACTION.md).
The original compact study, approved plan and reserved cases stay separate.
Only scripted agents have been used. The [hosted control](../HOSTED.md) still
runs trusted sources only. Never pass a submission to that host.

## Reproduce

Use an amd64 Linux Docker host with Python 3.11+, IANA time zone data and
the pinned Kill Bill image already present. From this directory, set
`lab` to the absolute location of the previously prepared checkout, cache
and JARs. The editor needs the checkout only. Use an empty output directory.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 boundary.py "$lab/src"
python3 validate.py "$lab/src" editor > "$out/editor.jsonl"
python3 validate.py "$lab/src" mutants > "$out/mutants.jsonl"
python3 audit.py "$out/editor.jsonl" "$out/mutants.jsonl"
bash ../hosted.sh "$lab/core" "$lab/jars" loss "$out/settlement.json"
python3 bridge.py "$lab/src" "$out/settlement.json"
```

The bridge imports the public transactions from the synthetic restart
control twice, then supplies synthetic statements and fees. The hosting
step accepts an absolute fourth argument for this export. Keep it private.
The [original benchmark](../../../README.md) does not consume these cases.

## Subject and tasks

[ExportRow](base/ExportRow.java) reconstructs the upstream Java transaction
model from a flattened HTTP export. [Settlement](base/Settlement.java)
stores each import in an atomically replaced JSON file. The single writer
resumes from that file in a new JVM. [Report](base/Report.java) aggregates
processed amounts. The [request generator](tasks.py) specifies the complete
contract at each round. The editor sees only examples through its current
round. Later requirements and hidden schedules stay on the controller.

| Round | New merchant need | Earlier behavior deliberately broken in a separate control |
| --- | --- | --- |
| 1 | Local closing times and daylight saving changes | Count pending and failed transactions |
| 2 | Signed partial refunds and chargebacks | Move an exact cutoff to the previous day |
| 3 | Reconcile late provider statements by transaction | Drop chargebacks |
| 4 | Per-charge, currency-specific processing fees | Match a different merchant's statement |
| 5 | Correct earlier imports despite stale replay | Round processing fees down |

The existing core handles transaction types such as refunds. The new work
concerns the merchant report, not implementing those transaction types again.
The report is an extension of the payment module. The upgrades need changes
to import state and aggregation, but the scripted solution does not require
edits to upstream authorization, persistence or recovery logic.

## Isolation and interpretation

The [controller](sandbox.py) exports the pinned files with Git and supplies
a fresh callback with Request.prompt and a shell function. It runs commands
in a disposable non-root container with a read-only image, private temporary
storage, no network beyond loopback, no bind mounts and no Docker socket.
The image contains release libraries and binaries. The classpath excludes
the three original module JARs. The compiler rebuilds the main Java sources
with annotation processing off. The runner does not execute the full Maven
test suite in each round.

Only regular Java source files under the three main Java roots persist.
The controller validates archive names, types and sizes without extracting
agent paths onto the host. It restores build scripts, resources and examples.
Compilation uses another container. Only validated class files and trusted
resources and launch scripts enter each new grading container. Each case
gets separate state. A case can span multiple JVM invocations. Only the
current batch goes to stdin. The controller compares stdout with a Python
calculation using decimal arithmetic and zoneinfo. Grade output never enters
a later subject workspace.

Each container has two CPUs, 2 GiB RAM, 256 processes and 256 MiB temporary
storage. The editor allows 50 commands within 600 seconds, a 90-second
command timeout, 64 KiB output limit and 8 KiB returned feedback. Command
logs contain byte counts and exits only. These limits are development
settings. No model tokens or billing are inferred from shell bytes.

[Validation](validate.py) installs the reference sources in each successive
workspace, compiles, runs public examples, alters an example file to test
restoration, and submits only the source snapshot. It checks all cumulative
cases again outside the workspace. [Boundary tests](boundary.py) separately
exercise failed-build inheritance, repair and fresh reset. Each mutation
is isolated on that round's reference and checked against public examples
and three fresh runs of one earlier hidden case. [Audit](audit.py) requires
the previous passing observation and matching failing step indices.
A missing row, timeout, launch error or incomplete output stops validation.
Do not turn an interrupted validation into a payment failure or a zero.

This is a local development runner. It has no live adapter, token accounting,
replication split or dedicated worker certification. The callback itself must
be trusted host code. Never execute agent-supplied Python in the controller.
A live pilot needs those boundaries reviewed and explicit authorization.
