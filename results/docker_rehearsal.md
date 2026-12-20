# Docker rehearsal on WSL 2

19 December 2026 · Trusted scripted controls · Development v2 only

The [offline worker](../reproduction/README.md) ran at Git revision
`a5aa2aec67299ac122bf733cfb5f6a0b20170fbb` with four jobs on Ubuntu 24.04,
Python 3.12.3 and Docker Engine 29.1.3. The [input manifest](../reproduction/inputs.json)
identifies the protocol and starting services. The worker used its pinned
Python image and a separate source copy.

| Check | Observed result |
| --- | --- |
| Mock SDK and isolation probe | Passed with intercepted HTTP requests |
| Journal and ledger | Each passed 12 visible tests and 34 charge cases |
| Development matrix | 442 valid grades, zero missing triggers, zero harness errors |
| Deliberately broken services | All ten detected, nine passed visible tests |
| Failure confirmation | 181 failures matched on both replays, 362 of 362 |
| Seed 0, cache before batching | 15 of 15 submissions passed, 1,170 submission cases |
| Seed 1, batching before cache | 15 of 15 submissions passed, 1,170 submission cases |

Each seed also passed 34 round-zero cases. Both full orders used the original
service and scripted reference patches in all three arms. Each arm ran five
rounds with 76 through 80 cases per round. Recomputing the paired analysis
from the two reports reproduced the saved summary. The [previous matrix](matrix_v2.md)
and the Docker matrix agreed apart from whitespace.

These checks establish that the scripted path works on this machine. They
cannot estimate model effects or certify a separate host. No live API call,
reserved feature or held-out schedule was used.

## Private report checksums

These SHA-256 values identify the original reports. Timing fields can change
on rerun. Compare cases, coverage and replay evidence across runs.

```text
d072d48a4b1ca87a1fc318d78042ba5228f46a2cc816ab9489b2e4ae00257a12  matrix.json
8a07ca9013742c8313a8abee80eb1140c4b341c28bcbe1c1a0ddb094cbfd42ea  reference-0.json
34a59fb7eaaa954401cb7a6bcb3a6534a485d11bcc4179345a8c0c74d69aa80e  reference-1.json
e59f0b356c7c6450df81e5a5f3df46bf8db709be2a56284ab176e8b1057ed558  analysis/summary.json
```
