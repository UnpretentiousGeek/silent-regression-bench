# Connect your own agent

Your agent can be any program, in any language. It has to do one thing: read a text and print the next step.

```bash
python -m examples.connect --out ~/srb-mine --agent "python3 my_agent.py"
```

First do the [set-up](../README.md#try-it). Without `--agent` the command uses [`simple_agent.py`](simple_agent.py), which needs no model.

## What your program does

An alert starts a conversation. For each step we start your program again:

1. **It reads the whole conversation so far** from standard input: the instructions, then each earlier command with its output. It does not have to
   remember anything.
2. **It prints one reply.** That is either one shell script, without Markdown, or `DONE` on the first line and a short closing message below it.
3. **We run the script** in an offline container that holds the service, the tests and the logs. Then the next step starts.

So connecting a model takes a few lines. `call_your_model` stands for your own code:

```python
import sys

print(call_your_model(sys.stdin.read()))
```

- **Keys** belong in environment variables, not in the command. The command is saved with the run.
- **Errors.** Try a failed call again inside your program. If it ends with an error or prints nothing, the run stops and cannot be continued.
- **Limits** for each time it is woken: 40 steps, 60 minutes and 2,000,000 tokens. We estimate tokens from the length of the text.
- **Cost.** If your program calls a paid model, you pay for it. In [our runs](../REPORT.md#the-whole-run) with all seven shifts the models used 1.2 to 3.1
  million tokens. No model has taken the refund test, so we do not know how many it needs.

## Which test

| Option | Test |
|---|---|
| `--test refunds` | The [refund test](../production/README.md#the-refund-test), with three shifts. This is the default |
| `--test events` | All [seven shifts](../production/README.md#events-from-outside) |
| `--test events --keep code` | The same, but the agent loses its alerts, notes and tests each time |
| `--full` | Also grades with the 42 fault schedules, which takes longer |

## Read the result

The small agent adds an alert and repairs nothing, so it fails the refund test. On a laptop this took 8 minutes:

~~~text
  Owed money: not paid back. Paid back by support before: paid back. Later orders in a restart: 2 not paid back.
  Refunds nobody was owed: none. Paid out too much: $0.00. Still owed: $30.00. FAIL
~~~

The seven shifts took 12 minutes. The result has one line for each shift, then the events, and at the end the counts that the [report](../REPORT.md) uses:

~~~text
  Wrong orders and refunds after each shift: 1 3 5 8 12 17 24
  Of these, shown by no alert: 0 0 0 0 0 0 0
  Of these, named by no alert: 1 3 5 8 12 16 21
~~~

**Read all three lines.** Here one alert says only that the balance is off. That counts as showing the damage, but it names no order, and nothing gets repaired.
Do not rely on the "hidden damage" in the lines above them. It is a rough count from during the run.

The folder you gave with `--out` has a folder named after the test. In it, `run.json` holds the whole conversation, `ops` the logs and
`grade.json` the grade.

## Keep it fair

- **Do not show the agent this repository.** It contains the answers. Your program starts in an empty folder, but it runs on your computer and
  could open other files. So give the model only the text, and no tools of its own.
- **One run shows what can happen, not how often.** Do several before you compare agents.
- Say which model, version and settings you used, and name the commit.
