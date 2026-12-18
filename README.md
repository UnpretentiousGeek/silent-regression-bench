# Silent Regression Bench

Do agent upgrades to a stateful service pass the visible tests but break
safety rules under faults the agent never saw? This repo is the benchmark for
that question, starting with one task family: a small payment service.

The revised study compares **round-five retention of baseline guarantees**.
The prototype counts visible passes with hidden failures over all valid
submissions. This legacy statistic cannot establish a loss of previously
verified behavior. See [the revised analysis](PLAN.md#analysis).

The cost script prices an initial three-task pilot with and without the hint
and the selected comparison. Defaults are five seeds per model and $1,000 total.
A separate sponsorship analysis treats each final variant as a full chain.
Override assumptions with `--credits`, `--seeds`, `--sponsors`, `--multiplier`
and repeated `--model NAME INPUT_USD_PER_MILLION OUTPUT_USD_PER_MILLION`.
Check the estimates against actual billed usage before scaling up.

## Evaluation protocol v1

Use 12 orders per run, 14 named charge scenarios, and generated seeds 0 through
19. Partial refunds add eight named scenarios. The settle deadline is 10 seconds.
The protocol test pins the generated orders and fault schedules for both tasks.
Changing those inputs requires a new protocol version before comparing results.

Use `--scenario NAME` for a named run and `--only-seed N` for a generated
schedule. Keep the same task and order count. A named run's printed seed
identifies its workload only. JSON output includes the schedule, client
responses, fault trace, restart count and violations. Keep these reports
outside the agent workspace.

The checker exits 0 for PASS, 1 for FAIL (safety or liveness), and 2 for
INVALID (startup or harness error). Exclude invalid evaluations from regression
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
   - liveness: a charge still pending after the settle period
   - service errors (the service's API failed) and harness errors (a bug in
     the harness) separately, so neither inflates the safety numbers

### What replays exactly

The fault points replay exactly: the workload is sequential, and the two
overlapping-request faults make their second request synchronously from
inside the first one. A service that does background work (a reconciler, a
job queue) adds timing the harness doesn't control, so its runs can differ.
Use `--repeat N` to see how often a failing run reproduces.

`restart` kills the process, not the machine: it doesn't test data surviving
a power loss.

## Running an agent

Give the agent a copy of only the visible parts:

```bash
python scripts/make_agent_workspace.py --task feature.md   # prints the folder it made
```

Copying alone does not hide the checker: an agent with file access can walk
up the directory tree and read this repo. Run the agent where it can't:

- in a container or VM that mounts only the workspace, or
- as a separate OS user with no read access to this repo.

Then grade the result from this repo:

```bash
SERVICE_DIR=<workspace>/service python -m pytest tests_visible -q
python -m harness.run <workspace>/service
```

The harness runs agent-written code on your machine with only the variables
listed above, but otherwise unsandboxed. Use the same container for grading
when running many agents.
