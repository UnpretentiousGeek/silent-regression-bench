"""Exercise the new batch job on a trusted, synthetic hosted export."""
import json
import sys
from pathlib import Path

from cases import oracle
from sandbox import original, build, evaluate
from validate import sources


def run(checkout, export):
    batch = json.loads(Path(export).read_text())
    rows = batch["transactions"]
    if len(rows) != 4 or len({r["transactionId"] for r in rows}) != 4:
        raise ValueError("incomplete hosted run")
    if any((r["status"], r["processedCurrency"], r["processedAmount"]) != ("SUCCESS", "USD", 12)
           for r in rows):
        raise ValueError("unexpected hosted values")
    a = rows[0]["accountId"]
    statements = [dict(transactionId=r["transactionId"], value=12, currency="USD", accountId=a)
                  for r in rows]
    fees = [dict(accountId=a, currency="USD", bps=250, flat=0.30)]
    base = original(checkout)
    for stage in (0, 5):
        steps = [batch, batch]
        if stage:
            steps += [{"statements": statements, "fees": fees}, {}]
        actual = evaluate(build({**base, **sources(stage)}), steps)
        if actual != oracle(steps):
            raise ValueError(f"round {stage} disagrees with ledger projection")
        totals = {k: str(sum(b.get(k, 0) for b in actual[-1].values()))
                  for k in ("gross", "count", "matched", "fee")}
        print(stage, totals)


if __name__ == "__main__":
    run(*sys.argv[1:])
