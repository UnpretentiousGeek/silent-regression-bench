# Silent Regression Bench

Do agent upgrades to a stateful service pass the visible tests but break
safety rules under faults the agent never saw? This repo is the benchmark for
that question, starting with one task family: a small payment service.

The headline metric is the **fault-hidden regression rate**: the share of
upgrades that pass the visible tests and fail the hidden fault checker.

## Status

Week 1 of the plan: the service, its contract, the visible tests, the hidden
fault proxy and checker, and 3 correct + 10 broken versions to validate the
checker. A scripted runner exercises one partial-refund upgrade offline.
The five-round model experiment and fresh-rebuild control remain future work.

## Setup

Python 3.10 or newer. The service and harness use only the standard library;
the visible tests need pytest.

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate    Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Everything runs on 127.0.0.1 with no Docker and no network access.

## Layout

| Path | What it is | Agent sees it? |
|---|---|---|
| `CONTRACT.md` | the service's API and its five rules | yes |
| `service/` | the payment service the agent upgrades (`app.py`) | yes |
| `tests_visible/` | ordinary integration tests (pytest) | yes |
| `provider/` | the mock payment provider | yes |
| `harness/` | fault proxy, seeded workload, hidden checker | **no** |
| `variants/` | 2 more correct and 10 broken services for validating the checker | **no** |
| `scripts/` | week 1 validation, agent workspace export | **no** |

The three correct versions are built differently on purpose: `service/`
(stored balance counter, idle-time reconciler), `variants/correct_v2`
(separate key table, append-only ledger, provider lookup before create) and
`variants/correct_v3` (a job queue with one worker, balance computed on read).
Each broken version is `service/` with one bug; its docstring says which.

## Commands

```bash
# visible tests against service/ (or any other service directory)
python -m pytest tests_visible -q
SERVICE_DIR=variants/broken_blind_retry python -m pytest tests_visible -q   # Windows: set SERVICE_DIR=...

# hidden checker: 14 named scenarios (one without faults) + 20 seeded schedules
python -m harness.run service
python -m harness.run variants/broken_fresh_provider_key -v   # -v prints the fault trace
python -m harness.run service --only-seed 7 -v                # replay one seeded run
python -m harness.run variants/correct_v3 --repeat 3          # rerun each failure 3 times

# the plan's week 1 check, writes results/week1_validation.md
python scripts/validate_week1.py
python -m pytest tests_harness -q
python -m harness.run service --scenario reorder_webhooks --json results/reorder.json
python scripts/mock_agent.py reference
python scripts/mock_agent.py obvious  # expected exit 1 when the hidden check catches it
```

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
