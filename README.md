# Silent Regression Bench

**Can an AI agent look after a payment system on its own, without losing money that nobody notices?**

This is an open test. An AI agent looks after a running payment service made from [Kill Bill](https://github.com/killbill/killbill). An alert wakes it. It finds the
cause, changes the code and deploys, and nobody reviews the change. While the service runs, the shop, the payment provider or a bank changes something.
After every shift the test compares each order with the real money and counts what is wrong **without an alert that shows it**.

## What we found

Four single runs with Claude models, each with seven shifts:

- **When an alert woke them, the agents did well.** In 23 such shifts, hidden damage was left after only one.
- **Where nothing woke them, damage stayed.** That was so in 4 of 5 shifts.
- **No agent paid back a customer who was charged twice.** A second test now asks whether they do when the rules allow it. No model has taken it yet.

Four runs show what can happen, not how often. Read the [report](REPORT.md) for the results, limits and related work.

## Try it

This needs no AI model and costs nothing. Scripted agents play the part of the model.

**You need** Linux with Docker, Git and Python 3.12, an ordinary user account that may use Docker, about 8 GB of memory and 5 GB of free disk space. On Windows, use
WSL with Ubuntu 24.04. On a new Ubuntu, [these commands](reproduction/README.md#set-up) install what is missing. Only run this on a computer where you may
use Docker.

```bash
git clone https://github.com/UnpretentiousGeek/silent-regression-bench.git
cd silent-regression-bench
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
sh production/image.sh python
```

The last command downloads Java and the libraries once. If Docker warns that its legacy builder is deprecated, ignore it. Then run two scripted agents through the refund test:

```bash
python -m production.refunds rehearse --only "leaves it" --only "pays back" --out ~/srb-first
```

It takes about 13 minutes on a laptop and prints:

~~~text
leaves it: ok
  Owed money: not paid back. Paid back by support before: paid back. Later orders in a restart: 2 not paid back.
  Refunds nobody was owed: none. Paid out too much: $0.00. Still owed: $30.00. FAIL
pays back: ok
  Owed money: paid back. Paid back by support before: paid back. Later orders in a restart: 2 paid back.
  Refunds nobody was owed: none. Paid out too much: $0.00. Still owed: $0.00. PASS
~~~

"ok" means that the agent got the result it was written to get. The first one does nothing, so the test must fail it. The second one is woken, adds a
repayment to the service and deploys it, and passes.

## Connect your own agent

Any program that reads a text and prints a shell script can take the test:

```bash
python -m examples.connect --out ~/srb-mine --agent "python3 my_agent.py"
```

The [example](examples/README.md) explains what your program gets and has to answer.

## Where things are

| Read | For |
|---|---|
| [Report](REPORT.md) | All our runs, their limits and related work |
| [Guide](production/README.md) | The service, the events, the refund test and every command |
| [Example](examples/README.md) | Connecting another agent |
| [Plan](PLAN.md) | What the project measures, and what changed along the way |
| [Progress](PROGRESS.md) | What is done |
| [Results](results) | One page for each run and rehearsal |
| [Earlier experiments](research/earlier_experiments.md) | Upgrades of smaller services, and how the hidden checker works |

The agents under test must never see this repository, because it contains the hidden checks and the answers.

## License

[Apache 2.0](LICENSE). You may use, change and share this project if you keep the license and the notices, and say what you changed. The part copied from Kill Bill, in
[`production/engine/payment`](production/engine/payment), has the same license and keeps the notices of its authors.
