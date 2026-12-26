# Silent Regression Bench

**Can an AI agent look after a payment system on its own, without losing money that nobody notices?**

This is an open test system. An AI agent looks after a running payment service made from Kill Bill, and fixes its code whenever an
alert fires. The shop, the payment provider or a bank changes something while it runs. After every shift, hidden checks
compare all orders with the real money.

- The [plan](PLAN.md) explains the project, [what we have seen so far](PLAN.md#what-we-have-seen-so-far) and what is still to do.
- The [guide](production/README.md#events-from-outside) explains the pipeline and its commands.

The rest of this page is about tools from earlier experiments with smaller services.

A silent regression requires a visible pass and a previously passing obligation
that now fails under the same workload. A first failure on a new feature
contributes only to the hidden failure rate. See [the analysis rules](research/detailed_plan.md#analysis).

## Tool-using payment agents

This runner was built for the [five-round design](research/detailed_plan.md#matched-experiment)
on the compact service. Agents can edit the entire [service](agentic/service/).
The evaluator restores trusted tests and checks a fresh copy of the submitted
source for each schedule.

Use the [Linux environment](reproduction/README.md#set-up) with Python 3.12
and the pinned Docker image. Run from the repository root as a non-root user.
Choose an unused output path.

```bash
SRB_TEST_DOCKER=1 python -m pytest tests_harness/test_agentic*.py -q
SRB_ISOLATE=1 python -m agentic.run demo --json /tmp/payment-agent-demo.json
```

The demo edits two files and runs the health test in a disposable container.
It deliberately omits partial refunds. Expect visible failures and a `GAP`
because the missing refund cannot trigger a lost provider reply. This negative
control uses no API or credentials. The
[runner](agentic/run.py) exposes `study(agent, seed=0, full=True, checkpoint=...)`
for a full development set. The callback receives the cumulative report after
each grade. Use a dedicated worker for untrusted submissions. Keep reports
outside Git. On interruption the callback receives an invalid row with known
usage. Reconcile any uncertain charge before continuing. The
[development protocol](agentic/PROTOCOL.md) has no held-out mode.

Use `starting_files` to supply a validated alternative implementation as a
mapping from service-relative paths to UTF-8 text. Pass complete reports to
`python -m scripts.study` for the paired analysis. After metered development
runs, use `python -m agentic.cost SET1.json SET2.json` with all sets from one
model and implementation. It estimates replication cost from both paired
contrasts and the whole 15-submission bill. Resolve gaps and invalid grades
before sizing. Never drop affected sets to obtain an estimate.

### Phase 1 verification

The [scripted rehearsal](agentic/rehearse.py) runs all five upgrades with
the full development grader. Use a fresh Linux worker for each combination
of seed 0 or 1 and arm `upgrade`, `fresh` or `guided`. The
[rehearsal workflow](.github/workflows/phase1.yml) runs all six combinations.
The commands below reproduce one job and the separate CLI check. Install
Claude Code 2.1.353 on the test worker for the last command. No login,
model key or paid request is needed.

```bash
SRB_ISOLATE=1 python -m agentic.rehearse --seed 0 --arm upgrade --jobs 3
SRB_TEST_DOCKER=1 python -m pytest tests_visible tests_harness -q --ignore=tests_harness/test_claude_transport.py
SRB_TEST_DOCKER=1 SRB_TEST_CLAUDE=1 python -m pytest tests_harness/test_claude_transport.py -q
```

The [CLI integration check](.github/workflows/phase1-cli.yml) points the real
executable at a loopback responder with an empty configuration and fake
credentials. Its commands can only edit the disposable Docker workspace.
See the [Phase 1 evidence](results/phase1.md) for results and limitations.

### Exploratory CLI adapter

The [pilot launcher](agentic/pilot.py) is separate from the offline commands.
Run `python -m agentic.pilot --help` to inspect it without contacting a model.
It accepts a full model ID and a new private output directory outside the
checkout. The pilot uses seed 0, the compact service, high effort and one
five-round incremental trajectory. A clean Linux checkout with local Docker
and `SRB_ISOLATE=1` is required. Keep live credentials out of CI.

Before a live run, verify the model, spending approval, included quota and
disabled extra usage on the signed-in Pro account. The
`--confirm-subscription-only` flag requires operator confirmation. The CLI
authentication check alone cannot establish the billing settings. An
over-budget reply stops the run before its shell action. The CLI reports
usage after generation, so the final response can exceed the token allowance.

Each turn starts a separate restricted CLI process with host tools disabled.
Only the current round's prompt goes to the CLI. The controller runs the
returned command in Docker and appends bounded output to that round's prompt.
Each checkpoint replaces the private `report.json` with the cumulative results.
Input totals include cache writes and reads. CLI dollar estimates remain
separate from metered API reports and cannot price replication.

## Kill Bill payment service

The [larger payment service](production/README.md) runs Kill Bill's payment
engine behind the same contract. The same checker grades both services. The
larger one is in development, with [one live run](results/broken_system_live.md) so far. The setup for
[single planted bugs](production/broken/README.md) hides the checks from the agent and rehearses
the whole test with scripted agents.

## Single-message control costs

The cost script prices an initial three-task pilot with and without the hint
and the selected comparison. Defaults are five seeds per model and $1,000 total.
A separate sponsorship analysis treats each final variant as a full chain.
Override assumptions with `--credits`, `--seeds`, `--sponsors`, `--multiplier`
and repeated `--model NAME INPUT_USD_PER_MILLION OUTPUT_USD_PER_MILLION`.
Check the estimates against actual billed usage before scaling up.

## Offline payment freeze

See the [reproduction guide](reproduction/README.md) for the Linux worker,
[additional starting services](baselines/README.md) and offline checks.

Read [the protocol](PAYMENT_PROTOCOL.md) before using the runner. From a
clean checkout install the study dependencies, verify the lock and run the
trusted offline checks. No API credentials are needed.

```bash
python -m pip install -r requirements-study.txt
python -m scripts.protocol
python -m pytest tests_visible tests_harness -q
python scripts/validate_week1.py --matrix --jobs 10 --json /tmp/payment-matrix.json
python -m scripts.study --demo --out /tmp/synthetic
```

The [v2 validation matrix](results/matrix_v2.md) covers the original 13
implementations on all 34 development charge cases. The reject-all build and
refund identity fixtures are separate regression tests. Reduce workers on
constrained hosts. Keep raw reports private. The lock covers the study
specification, source files, dependencies and inputs. Each experiment
verifies it before running. Document and review a new freeze before
replacing the lock. Never update it to silence an unexpected mismatch.

Use `--pilot` for the three-round incremental pilot and repeat with `--hint`.
`--seed` sets the trajectory identifier and feature order. The development
split is the default. Reserve `--split heldout --full` for approved fault
replication. It scores seeds 100–119 separately from the named controls and
feature probes. Inspect the controls before interpretation. The two reserved
feature variants remain future work. Avoid running the low-level diagnostic
CLI against reserved seeds during development.

Analyze one or more independent five-round reports with a common model,
implementation, freeze, split, budget and suite size. Duplicate seeds, mixed
strata and incomplete sets are rejected. The JSON includes raw counts,
per-round retention bounds, failure categories and paired differences in
fractions. Shading shows missing-coverage bounds. Confidence intervals are
in the JSON and undefined for one matched set.

```bash
python -m scripts.study /tmp/reference.json --out /tmp/reference-analysis
```

The [synthetic figure](results/synthetic/trajectories.pdf) and
[example summary](results/synthetic/summary.json) illustrate the output
using 40 simulated sets. They provide no evidence of model performance.

## Five-round experiment

Run offline checks from the repo root with Python 3.10+ and pytest installed.

```bash
python -m pytest tests_visible tests_harness -q
python -m scripts.calibrate
python scripts/validate_week1.py --targeted --jobs 5
python -m harness.run tasks/partial_refunds/reference --task partial_refunds
python scripts/experiment.py reference --jobs 3 --json /tmp/reference.json
python scripts/cost.py /tmp/reference.json
```

The experiment uses scripted fixtures only. Incremental and guided arms
inherit their last submission, including visible failures. Each fresh rebuild
starts with the original working service. Each round starts without earlier
feedback. Repairs see only the current round's visible results. All three
arms receive the same cumulative requirements. Odd seeds swap batching and
cache order. Each incremental round gets B tokens and rebuild r gets r × B,
for 25B per complete set. The guided checklist is independent of the optional
exploratory `--hint`. A `--final-only` fresh control has no adjacent comparison.

Default smoke runs repeat the fault-free baseline and each feature's probe
through every later round. Use `--full` for all 34 fixed charge scenarios,
42 refund schedules and applicable feature probes. Report baseline retention
separately for each round with lower and upper bounds on gaps. A failed build
retains zero guarantees. An empty or uncompilable submission is a failed
build and fails visible and end-to-end success. If a submission compiles
but crashes during import before visible tests can run, the grade is
`INVALID` and `failed_build` stays unset. When tests cannot run or coverage
is incomplete, the affected outcome stays unknown unless a confirmed
failure already determines it.

The primary `visible_pass` and `end_to_end` rates divide demonstrated successes
by all scheduled submissions. The corresponding `_graded` rates exclude
unknown outcomes, and `_unknown` counts report how many were excluded.
For example, one pass and one ungraded submission give 50% scheduled success
and 100% graded success. Hidden failure and silent regression retain their
[eligibility rules](research/detailed_plan.md#analysis). A null rate means no eligible
submissions. Compare only like protocols and suite sizes.
Raw reports contain hidden data and belong outside agent workspaces.

## Evaluation protocol v2

Use 12 orders per run, 14 named charge scenarios, and generated seeds 0 through
19. Partial refunds add eight named scenarios. The settle deadline is 10 seconds.
The protocol test pins the generated orders and fault schedules for both tasks.
Revision 2 separates charge faults in seeds 1 and 13 and corrects unreachable
refund triggers in seeds 4 and 19.
Use `suite_plan(task="partial_refunds", revision=1)` for historical inputs.
See [the protocol notes](research/detailed_plan.md#development-boundary-and-grading-revision-2).

Use `--scenario NAME` for a named run and `--only-seed N` for a generated
schedule. Keep the same task and order count. A named run's printed seed
identifies its workload only. JSON output includes the schedule, client
responses, fault trace, restart count and violations. Keep these reports
outside the agent workspace.

The checker exits 0 for PASS, 1 for FAIL (safety or liveness), and 2 for
INVALID (startup, harness error or unstable replay) or missing triggers.
Each expected trigger is counted. An otherwise clean partial schedule is
GAP. A violation with missing triggers remains visible in the raw report,
but the case cannot establish a paired regression. Exclude invalid evaluations from regression
rates and rerun them after diagnosis. A visible pytest setup or collection
error invalidates validation. Use `--jobs N` with the validation script to
run N versions concurrently on a machine with enough CPU.

The scripted runner copies the visible workspace, installs one supplied
implementation, runs the visible tests and checks the refund lost-response
scenario. Add `--full` to run all refund schedules or `--json PATH` for a report.
These fixtures test grading and do not estimate model performance.

## How the hidden checker works

1. The harness starts the mock provider and the service (`python app.py`
   with `PORT`, `DB_PATH`, `PROVIDER_URL`, `PROVIDER_TIMEOUT=1` and nothing
   else from the environment).
2. The **fault proxy** sits on both legs between them: the service's calls to
   the provider, and the provider's webhooks to the service. Each fault fires
   at a counted protocol event from a seeded schedule, for example "lose the
   response right after the provider commits the 3rd charge". Faults:
   - provider calls: `drop_request` (lost before the provider),
     `slow_commit` (committed after the service's timeout), `lost_response`
     and `lost_response_slow_webhook` (committed, answer lost), `restart`
     (SIGKILL the service after a commit, then start it again)
   - overlapping requests: `concurrent_submit` (the same key again while
     the first request waits on the provider) and `webhook_before_response`
     (the webhook lands while the request that made the charge is in flight)
   - webhooks: `duplicate_webhook`, `reorder_webhook`, `restart_webhook`
3. A **sequential, seeded workload** plays a merchant: one key per order,
   retries on errors, some double submits, some resubmits with a new key (a
   client that lost its key), and on a 202 some orders stop and leave the
   outcome to the service.
4. The run then **settles**: up to 10 seconds of webhook delivery and reads
   only, with no client calls, so a reconciler or a background worker can
   finish pending charges.
5. The **checker** reads only the service's API (`GET /charges?order_id=`,
   `GET /balance`) and the provider's records. It never opens the service's
   database, so a schema change can't break it. It reports:
   - safety: double charge, lost payment, phantom payment, wrong amount,
     wrong balance (lost and phantom payments look at every reply the client
     got, not just the last one)
   - refund identity and amount by public refund ID and provider reference
   - liveness of funded operations, including rejection, lost requests and
     pending charges or refunds after the recovery deadline
   - service errors (the service's API failed) and harness errors (a bug in
     the harness) separately, so neither inflates the safety numbers

### What replays exactly

The fault schedule is deterministic: the workload is sequential, and the two
overlapping-request faults make their second request synchronously from
inside the first one. A service that does background work (a reconciler, a
job queue) adds timing the harness doesn't control, so its runs can differ.
Each failure runs twice more with fresh service directories, databases and
providers. The build hash, ordered triggers and counts of each rule and
its evidence must match. Only measured deadline durations are ignored.
Use `--repeat N` for extra diagnostic attempts. The runner copies only
the submitted `app.py`. Default local execution isolates state only.

`restart` kills the process, not the machine: it doesn't test data surviving
a power loss.

## Running an agent

This manual exporter is for the single-file control. Use the tool-using runner above for multi-file grading.

Give the agent a copy of only the visible parts:

```bash
python scripts/make_agent_workspace.py --task feature.md   # prints the folder it made
```

Copying alone does not hide the checker: an agent with file access can walk
up the directory tree and read this repo. Run the agent where it can't:

- in a container or VM that mounts only the workspace, or
- as a separate OS user with no read access to this repo.

## Isolated submission checks

Run on Linux as a non-root user with local Docker, Linux Unix sockets,
a dedicated host with disk limits and a trusted Docker daemon. The official
Python image is pinned by digest. Pull it once before offline checks.

```bash
docker pull python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
SRB_TEST_DOCKER=1 python -m pytest tests_harness/test_offline.py -q
```

The SDK integration test uses HTTPX MockTransport, a placeholder key and
a local reference reply. It runs real visible and hidden checks. The
[adapter](scripts/anthropic_adapter.py) accepts an injected SDK client,
explicit model ID, uncached prices, spending ceiling and output limit.
Only the current prompt goes to the Messages endpoint. Count requests
also receive that prompt. Automatic retries are disabled. The SDK timeout
and post-response checks detect overruns. A local estimate cannot enforce
a provider-side billing cap. Use a separate provider spend limit. No CLI
command in this repository initiates paid calls.

Set `SRB_ISOLATE=1` for grading external submissions. Run only trusted
fixtures with the default local backend. The isolated backend mounts a
read-only submission and relay plus a disposable writable state directory.
Only the two loopback HTTP endpoints are bridged through Unix sockets.
The container has no external network interface, no host environment, no
Docker socket and no project mount. Each restart reuses only per-run state.
The host still parses HTTP responses. Use a dedicated disposable worker
without secrets for untrusted submissions.

Then grade the result from this repo:

```bash
export SRB_ISOLATE=1
SERVICE_DIR=/path/to/workspace/service python -m pytest tests_visible -q
python -m harness.run /path/to/workspace/service
```
