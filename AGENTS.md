# Working on Silent Regression Bench

Read [the plan](PLAN.md) and [current progress](PROGRESS.md) before changing the benchmark.
Use the [README](README.md) for setup and commands. Check [the contract](CONTRACT.md)
before changing service behavior.

## Research management

Before changing the research plan, study scope, experimental protocol or research
tracking, read the [research workflow](RESEARCH_WORKFLOW.md). Follow the steps
for that change across GitHub, Notion and Google Drive, including verification.

In PDFs, capitalize the first letter of every word in headings.

## Keep evaluation independent

- Use the workspace exporter for subjects. Give live models only Request.prompt.
  Keep this repository, maintainer notes, fixtures, traces and hidden results outside
  their accessible filesystem. Isolate submitted code before grading.
- For the December 17 design, reset conversations each round. Fresh builds start
  from the original service. Incremental arms inherit the last submission, even
  after visible failure. Match cumulative allowances and record actual usage.
- Require paired evidence on unchanged obligations for regression claims.
  Reserve replication cases before tuning and report missing trigger coverage.
- Version changes to pinned workloads or fault schedules. Document the reason and
  comparison impact in the plan. Separate invalid grades from failures.
- Label mock results and projections. Never commit keys or raw sensitive logs.
  Obtain explicit approval before starting paid runs.

## Before handing off

Run relevant checks. For code changes start with `python -m pytest tests_visible tests_harness -q`.
For protocol changes also run the validation and mock commands in the README.
Check links for documentation changes. Report skipped checks.
Update PROGRESS.md when the project state changes. Keep it short and link to evidence.
Use PLAN.md for agreed design changes and Git history for earlier versions.
