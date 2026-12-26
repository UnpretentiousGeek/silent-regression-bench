# Reproduce the offline checks

Use the reviewed Git revision on Linux. [Freeze 1](../PAYMENT_PROTOCOL.md)
pins the workload. [inputs.json](inputs.json) pins the two extra service
sources and the separate reserve archive. The runner verifies the locked
text using LF line endings. It never opens a reserved case or calls a model.

## Set up

For trusted fixtures on Windows, install Ubuntu 24.04 with
`wsl --install -d Ubuntu-24.04` in elevated PowerShell. Open Ubuntu, create
the Linux account and work under its home directory. Use a disposable
Linux worker without credentials, with disk limits, for final validation.
WSL with access to Windows files is suitable for a trusted rehearsal only.

On a fresh Ubuntu 24.04 installation with systemd, run the following in
Ubuntu. Skip Docker installation if a compatible local engine already runs.
[Docker group access](https://docs.docker.com/engine/install/linux-postinstall/)
allows root-level control. Use a dedicated account and sign out and back in
after changing groups. Run the checks as that ordinary user.

```bash
sudo apt update
sudo apt install -y docker.io git python3-venv
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

Start from a fresh checkout or extract the release archive into an empty
directory under your Linux home. From the project root, run the following.

```bash
docker version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-study.txt
python -m pip check
python -m scripts.protocol
python -m pytest tests_visible tests_harness -q -rs
docker pull python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
python reproduction/worker.py "$HOME/srb-run-01" --jobs 2
```

The ordinary test suite skips Docker by default. The worker separately
requires the integration test to execute. It rejects root, non-Linux
platforms, nondefault Docker contexts and a missing pinned image. Keep the
Docker socket local. Check the worker's ownership, available disk and
isolation independently. A client cannot prove host exclusivity.

## Read the output

Use a new short path outside the checkout per attempt. The worker creates
a private source copy and logs each command there or in the output root.
It stops on a failed command. Keep incomplete directories for diagnosis.
The final `PASS` file appears only after these checks finish.

1. Verify the source, record dependencies and run the mock SDK test in Docker.
   The submitted process checks network, filesystem and environment isolation.
2. Run visible tests and 34 charge cases on each additional baseline.
3. Validate 442 development cases on the original 13 implementations.
   The expected failures are part of the control. Inspect
   `source/results/matrix_v2.md` for replay and trigger counts.
4. Run all three arms across five rounds with the original service and
   scripted reference replies, using both feature orders. Each seed includes
   34 round-zero checks and 1,170 submission checks. Reject incomplete sets.
5. Inspect `analysis/summary.json` and the plots for scripted controls.
   `cost.log` is a projection from seed 0. It contains no billing evidence.

Record Git SHA, environment, protocol ID, worker type, outcome and missing
coverage. Keep raw JSON and logs private. Publish only reviewed summaries.
For one failure use the named scenario or seed with the same build, order
count and task as described in the [runner guide](../research/earlier_experiments.md#evaluation-protocol-v2).
Retain the original outcome even if a later attempt passes.

## Reserve custody

Only the SHA-256 commitment belongs in Git. The maintainer keeps a separate
read-only ZIP outside the exported inputs. It contains two task definitions,
visible checks and separate evaluation probes with an internal manifest.
Verify the unopened file with `sha256sum` or `Get-FileHash` against
[inputs.json](inputs.json). The digest detects changes and does not encrypt
the archive. Keep access restricted. Do not use these files for tuning.
At replication, validate the probes independently in isolation before
interpreting outcomes. Keep feature replication separate from the runner's
held-out fault split. The latter alone cannot test a new feature variant.
