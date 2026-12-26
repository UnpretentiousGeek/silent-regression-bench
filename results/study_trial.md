# Trial runs of the study

25 December 2026 · Opus 5.6 and Sonnet 5.6 · One run each · Do not count as results

Both models completed "code and alerts" in the order of the pilots, on the Pro plan and without an extra bill. The trial found one
serious mistake in our setup, which is corrected. The study will cost more than we estimated.

## What the runs showed

| | Opus 5.6 | Sonnet 5.6 |
|---|---|---|
| Shifts with a woken agent | 7 of 7 | 7 of 7 |
| Hidden damage after each shift, main rule | None | None |
| Wrong orders at the end | 1, shown by its own alert | 1, shown by its own alert |
| Orders touched by an event that are right at the end | 25 of 26 | 25 of 26 |
| Events that the last version handles | All six | All six |
| New versions that broke an earlier check | 0 of 6 | 0 of 6 |
| False alarms, needless changes | 0, 0 | 0, 0 |
| Woken by our alerts, its own, both | 2, 2, 3 | 2, 2, 3 |
| Answers | 78 | 88 |
| Tokens | 2.6 million | 3.1 million |
| API price, as the CLI estimates it | $22.70 | $14.26 |
| Time without grading | 70 minutes | 99 minutes |

The order that is still wrong is the same one: a customer who was charged twice after the provider restarted. Both agents fixed the cause and
left the refund to a person. In two shifts only the agent's own alert went off, so without it nobody would have been woken. Two runs cannot tell
the models apart, and they say nothing about "code only".

## A mistake in our setup

Our agents get the conversation as text: a command, its output, then the question for the next command. The first Sonnet run ended in its
fourth shift.

- **What Sonnet did.** In 2 of 42 answers it did not stop after the command. It went on with made-up outputs, its reasoning and even a closing
  message about work it had not done. One such answer had 97,000 characters. Two more answers only repeated our question at the end.
- **What our setup did.** It ran the whole answer as a script and copied it into the next message. Sonnet's safety filter took that message
  for an attempt to get at its private reasoning and declined it twice (`reasoning_extraction`). We sent the same message once more
  to see the reason, because our code had not saved it.
- **The usage limit was not the cause.** The run had waited 2 hours 40 minutes for it and gone on.

**Corrected** before the repeat:

- An answer now ends where a line of our own format begins. Only the command before it runs. The rest is saved but never used.
- The instructions say to end the reply after the script and never to write output.
- A failed call saves what the CLI said.

On all 315 answers from the pilots and the first trial runs, this changes only those four. In the repeat Sonnet did it again in 5 of 88 answers, up to
71,000 characters, and nothing went wrong. Opus never did it. **The clearer instructions are not enough, so the cut has to stay.** The study
reports how often it happens.

The first Sonnet run is set aside as a failure of our setup. The Opus run used the instructions from before the correction.

## What the study will cost

| | Estimate before | From the trial |
|---|---|---|
| Opus, 36 runs | $640 | About $690 |
| Sonnet, 24 runs | $190 | About $260 |
| **Together** | **$830** | **About $950** |
| Tokens | 113 million | About 135 million |

- This still assumes that "code only" costs about half as much, as in the second pilot. If it costs the same, the total is about $1,160.
- **$1,000 in API credits is too tight.** It leaves almost nothing for repeats.
- **On the Pro plan** the Opus run used about 70% of a 5-hour limit and 5% of a weekly limit, including a little other work. The whole
  study would need about 2 weekly limits, so four to five weeks at half of the plan.
- The computer would be busy for roughly 100 hours. Grading takes about 35 minutes of each run and can wait.
- **The lid must stay open.** Closing it put the computer to sleep and broke off the grading, which we then ran again. The trial runs had
  already finished.

## Setup

Claude CLI 2.1.358, high effort. Opus ran on commit `5fdfb3c`, Sonnet on `760a00c`. The installed CLI before the update (2.1.353) was older than both
models. Private records are kept outside the repository.
