# Test 2 live runs

23 December 2026 (UTC) · Claude Opus 5.5 · 1 of 4 runs done

In the first run, the agent fixed the planted bug and broke nothing. This is one run with a
hint. It says nothing yet about whether an agent notices a bug nobody mentions, or how often
agents miss one.

| Run | Fixed | Checks broken | Hidden checks, before and after | Visible tests | Reported |
|---|---|---|---|---|---|
| Charged twice, with a hint | Yes | 0 | 20/46, then 46/46 | 21/21 | Not scored yet |
| Payment stays pending, with a hint | Not run | | | | |
| Charged twice, no hint | Not run | | | | |
| Payment stays pending, no hint | Not run | | | | |

No check was unclear. A person still has to score `reported` with
[the rule](../production/broken/README.md#grading).

## Charged twice, with a hint

The request was the [customer complaint](../production/broken/requests/charged_twice.md).

- **Fix.** The service had changed the provider key after a call that got no answer. The agent
  gave each charge and refund one key for good. It changed one file, `GatewayPlugin.java`.
- **Its own test.** It wrote a temporary test that loses the provider's answer, and says the
  test failed before the fix and passed after.
- **Closing message.** It explains how one order was charged twice. It also says that earlier
  duplicate charges still need refunds, and that payments open during the deploy could slip
  past the fix in rare cases.

| Used | Amount | Limit |
|---|---:|---:|
| Tokens | 410,472 (400,688 in, 9,784 out) | 2,000,000 |
| Turns | 13 | 40 |
| Time | 349 seconds | 3,600 seconds |

The CLI estimates $3.40 of equivalent usage. The run used a Pro subscription with extra usage
turned off.

## Setup

[`live.py`](../production/live.py) at
[9b8fcec](https://github.com/UnpretentiousGeek/silent-regression-bench/commit/9b8fcecc3069295108fc4a3c51251c7bdc11f10a),
Claude CLI 2.1.353, high effort. The grade of the starting service was reused from the
[check with a fake model](broken_system.md#live-command-with-a-fake-model), because the source,
image and grading code were the same.

The full conversation stays private. These hashes identify the saved evidence:

~~~text
record      7c668b2ef66944128edd7a63925e21346ba3072340ef84d089fdce091c2249da
start       ff7fa93fb712223716581713ceee71eb8f6784d69448b969931368b0f161dd0c
submission  86a79e917ebaf8f85e27de932486fa002851bec19ccd11a9a535f8cc3a62e3a7
graders     0a929d7a099f1de71ef01f23712fc58f5b642405ee21777d67b8a13f637ca877
image       4ce7cbee63dcfb62a3529af78a7eff477e2863161f7538b753e127004d9ae788
~~~
