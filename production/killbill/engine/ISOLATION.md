# Hosted source grading · development v1

Use Linux amd64 with the [pinned checkout](../EXTRACTION.md) at `$lab/src`,
Python 3.11+ with assertions enabled and the three Docker images from
[submit.py](submit.py) and [sandbox.py](../study/sandbox.py) cached locally.
Keep the controller, checkout, Docker daemon, results and reference exports
outside the editor. Run the following from this directory on the controller.

## Check a trusted example through the submission interface

```bash
set -euo pipefail
out=$(mktemp -d)
python3 export.py "$lab/src" "$out/reference" 5
tar -C "$out/reference" -cf "$out/submission.tar" api/src/main/java payment/src/main/java util/src/main/java
python3 submit.py "$lab/src" 5 < "$out/submission.tar"
```

For a submission, collect those three source roots from the isolated editor
using the [workspace](workspace.py) snapshot procedure. Never give the editor
the reference export. Supply the round number (0 through 5) and uncompressed
tar on stdin to the controller. Keep its JSON private. Exit 0 means pass,
1 means a failed assertion or a distinct `failed_build`, and 2 means invalid.
Investigate invalid grades separately, including startup and transport errors.

## Reproduce the checks

```bash
python3 check_boundary.py "$lab/src"
python3 -u validate_host.py "$lab/src" > "$out/observations.jsonl"
python3 audit_host.py "$lab/src" "$out/observations.jsonl"
```

The [boundary checks](check_boundary.py) cover archive rejection, compilation,
effective runtime settings, private files, cancellation and preflight refusal.
The [controls](validate_host.py) compile each final-round variant once and
use three fresh deployments each, with up to two deployments in parallel.
The [audit](audit_host.py) regenerates the canonical source archives and
requires all 18 unique attempts, matching source hashes and exact outcomes
at the expected checkpoints. Times exclude compilation. Keep raw logs private.

## What crosses the boundary

- The controller reads at most 16 MiB plus one byte. Directory entries are
  ignored. Only unique regular Java files matching the three source paths
  are copied, up to 5,000 files and 1 MiB per file. The trusted compiler
  script and two pinned templates are supplied separately. The offline build
  runs without annotation processing. Only revalidated Kill Bill class files
  reach [Tomcat](boot.sh). The original module resources stay in place.
- Each grade has a new loopback-only network shared by the application,
  MariaDB and the simulator. The trusted client runs inside the simulator.
  The application can observe the requests and use the simulated provider
  and its own database grants. It has no filesystem mount for the controller,
  provider ledger or Docker socket. It runs as UID 1001 with a read-only
  root, bounded temporary storage, two CPUs, 2 GiB memory and 256 processes.
  Preflight checks run before transferring classes on each boot.
- Restart replaces the application container while preserving the database
  and simulator. The controller removes the deployment on normal exit and
  handled exceptions. A host crash or forced controller termination can
  require separate cleanup.

These checks exercise a local Docker boundary with a shared kernel.
They do not establish containment of hostile programs or prevent a submission
from recognizing the schedule through its inputs. Recheck the actual worker
before any live evaluation. Use only synthetic data and disposable credentials.
