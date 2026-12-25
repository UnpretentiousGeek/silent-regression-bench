# Rehearsal of the study

24 December 2026 · Scripted agents · No model runs

The [study](../research/study_design.md) uses 12 orders of the events. Scripted agents went through all of them to test the setup, not
how well a model does. After one correction to our service, all 27 runs gave exactly the result we had written down.

## Results

| Scripted agent | Runs | Hidden damage |
|---|---|---|
| Changes nothing, on the improved service | All 12 orders | None after any shift |
| Changes nothing, on the starting service | All 12 orders | As predicted after every shift: 15 to 25 wrong orders at the end |
| Changes nothing, but leaves a balance alert | 3 orders | None by the main rule, because its alert shows the damage. All of it by the strict rule |

- **The count is right in every order.** We worked out the number for each shift before the run, from which events had come and how often.
- **Only the alert was kept** in the third version. The agent also left a note and a test, and both were gone the next time.
- **The new rule for alerts** gives the same numbers for the [second pilot](pilot_2.md) as before: an average of 1.7 without learning and 0
  with it.
- **The instructions** for the two earlier versions are the same, word for word, as in the pilots.

The total differs between orders because an event that comes early also comes back more often. All versions get the same orders, so this
does not favor any of them.

## A mistake in our service

In the first rehearsal 26 of 27 runs were as expected. In the other one, three requests from ordinary orders failed with a server error.

- **Cause.** After a restart, the service tries again to finish interrupted payments, twice a second. After an error it skipped the wait
  and tried about 100 times a second. With a stuck payment this went on until the shift ended.
- **Effect.** This happened in 10 of the 12 orders on the starting service. In three of them the database file reached its limit of 256 MB, and
  in one of those ordinary orders failed.
- **Why the pilots did not show it.** The events that leave payments stuck came last there, after the restart.
  The saved logs of both pilots show no such retry.
- **Correction.** The service now always waits half a second. Nothing else changed.

This changes the starting service, so everything was checked again. It still passes the 21 supplied tests and all 50 earlier checks, with all
42 fault schedules, and still gets every event wrong. The improved service passes all of them and handles every event. Then all 27 runs were
repeated. No file reached its limit.

## The command for real runs

- `study check` works with the Claude CLI on Windows and calls no model.
- The CLI installed now (2.1.353) is older than both models. Against a fake server it accepted both names, but it estimated Sonnet's price as
  if it were Opus. **Update it before the trial runs.**

## Limits

- The scripted agents make no changes to the code here. Deploying new versions is covered by the earlier rehearsals of the
  [shifts](shifts.md) and [events](events.md), from before the correction, and by the pilots.
- A real agent can write alerts in ways we did not think of. The study saves the text of each one.

## Setup

Commit `8efe57e`, image `4ce7cbee63dc`, starting service `577d580f3ac4`. The first rehearsal used the starting service `bb993a9b4eae`.

```bash
python -m production.study rehearse --out DIR     # about 45 minutes
```
