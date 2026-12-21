"""Development fixtures. Only the rendered public examples enter the workspace."""
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from zoneinfo import ZoneInfo

DAY = "2026-03-08T07:30:00Z"
ACCOUNT = str(UUID(int=100))
OTHER = str(UUID(int=200))


def tx(n, value=12, kind="PURCHASE", account=ACCOUNT, currency="USD", at=DAY, **changes):
    return dict(dict(accountId=account, paymentId=str(UUID(int=500+n)), transactionId=str(UUID(int=n)),
                     transactionExternalKey=str(n), effectiveDate=at, transactionType=kind,
                     status="SUCCESS", amount=value, currency=currency, processedAmount=value,
                     processedCurrency=currency), **changes)


def item(n, value=12, account=ACCOUNT, currency="USD", **extra):
    return dict(transactionId=str(UUID(int=n)), value=value, currency=currency, accountId=account, **extra)


def calendar(zone="America/New_York", cutoff="04:00"):
    return dict(accountId=ACCOUNT, zone=zone, cutoff=cutoff)


def fee(bps=250, flat=0.3, currency="USD"):
    return dict(accountId=ACCOUNT, currency=currency, bps=bps, flat=flat)


# Each list element starts a fresh JVM with the same state file.
PUBLIC = [
    [{"transactions": [tx(1), tx(2, kind="CAPTURE")]}, {}],
    [{"calendars": [calendar()], "transactions": [tx(1)]}],
    [{"transactions": [tx(1), tx(2, 4, "REFUND")]}],
    [{"transactions": [tx(1)], "statements": [item(1)]}],
    [{"transactions": [tx(1)], "fees": [fee()], "statements": [item(1)]}],
    [{"transactions": [tx(1, 10, revision=2), tx(1, revision=1)]}],
]

HIDDEN = [
    {
        "replay": [{"transactions": [tx(1), tx(2, kind="CAPTURE"), tx(3, status="PENDING"),
                                     tx(4, kind="AUTHORIZE"), tx(5, status="PAYMENT_FAILURE")]},
                   {"transactions": [tx(1), tx(6, account=OTHER)]}, {}],
        "processed": [{"transactions": [tx(7, 12, processedAmount=9.15, processedCurrency="EUR"),
                                        tx(8, 9.15, currency="EUR"), tx(9, 5, currency="JPY")]}],
    },
    {
        "cutoff": [{"transactions": [tx(1), tx(2, at="2026-03-08T08:00:00Z"), tx(3, account=OTHER)]},
                   {"calendars": [calendar()]}, {}],
        "fold": [{"calendars": [calendar(cutoff="01:45")]},
                 {"transactions": [tx(4, at="2026-11-01T05:30:00Z"), tx(5, at="2026-11-01T06:30:00Z")]}],
    },
    {
        "adjustments": [{"transactions": [tx(1), tx(2, 6, "REFUND"), tx(3, 6, "CHARGEBACK"),
                                          tx(4, kind="VOID"), tx(5, kind="CREDIT")]},
                        {"transactions": [tx(2, 6, "REFUND"), tx(6, 5, "REFUND", OTHER)]}],
        "late-return": [{"calendars": [calendar()], "transactions": [tx(7)]},
                        {"transactions": [tx(8, 3, "REFUND", at="2026-03-09T09:12:00Z")]}],
    },
    {
        "identity": [{"statements": [item(1, account=OTHER), item(2, currency="EUR"), item(3, 11),
                                     item(4, -3), item(5, 12), item(6)]},
                     {"transactions": [tx(1), tx(2), tx(3), tx(4, 3, "REFUND"), tx(5, status="PENDING")]}, {}],
        "late-match": [{"transactions": [tx(2), tx(3, 4, "CHARGEBACK")]},
                       {"statements": [item(2), item(3, -4), item(2)]}, {}],
    },
    {
        "rounding": [{"fees": [fee(50, 0), fee(500, 0, "JPY")]},
                     {"transactions": [tx(1, 1), tx(2, 1), tx(3, 10, currency="JPY"), tx(4)],
                      "statements": [item(1, 1), item(2, 1), item(3, 10, currency="JPY")]}],
        "fee-scope": [{"transactions": [tx(1, 4, "REFUND"), tx(2, account=OTHER), tx(3, kind="CAPTURE")],
                       "statements": [item(1, -4), item(2, account=OTHER), item(3)]},
                      {"fees": [fee()]}, {}],
    },
    {
        "reopen": [{"transactions": [tx(1)], "statements": [item(1)], "fees": [fee()]},
                   {"transactions": [tx(1, status="PENDING", revision=1)]},
                   {"transactions": [tx(1, 9, revision=3), tx(1, revision=2)]},
                   {"statements": [item(1, 9, revision=4)]}, {"statements": [item(1, revision=2)]}],
        "move": [{"calendars": [calendar()], "transactions": [tx(1)]},
                 {"transactions": [tx(1, at="2026-03-10T05:00:00Z", revision=4294967297)]},
                 {"transactions": [tx(1, revision=9)]}, {}],
    },
]


def oracle(steps):
    """Recompute from immutable inputs, choosing the latest facts by sorting."""
    history = defaultdict(list)
    results = []
    for batch in steps:
        for name, rows in batch.items():
            history[name].extend(rows)
        calendars = {r["accountId"]: r for r in history["calendars"]}
        fees = {(r["accountId"], r["currency"]): r for r in history["fees"]}

        def latest(kind):
            return {r["transactionId"]: r for r in sorted(history[kind], key=lambda r: r.get("revision", 0))}

        statements = latest("statements")
        groups = {}
        for tid, row in latest("transactions").items():
            direction = {"PURCHASE": 1, "CAPTURE": 1, "REFUND": -1, "CHARGEBACK": -1}.get(row["transactionType"])
            if not direction or row["status"] != "SUCCESS":
                continue
            a, c = row["accountId"], row["processedCurrency"]
            rule = calendars.get(a, {})
            local = datetime.fromisoformat(row["effectiveDate"]).astimezone(ZoneInfo(rule.get("zone", "UTC")))
            day = local.date() - timedelta(days=int(local.strftime("%H:%M") < rule.get("cutoff", "00:00")))
            bucket = groups.setdefault(f"{a}/{c}/{day}", {"gross": Decimal(0), "count": 0})
            amount = Decimal(str(row["processedAmount"])) * direction
            bucket["gross"] += amount
            bucket["count"] += 1
            entry = statements.get(tid)
            if entry and (entry["accountId"], entry["currency"], Decimal(str(entry["value"]))) == (a, c, amount):
                bucket["matched"] = bucket.get("matched", 0) + amount
                if direction > 0 and (a, c) in fees:
                    tariff = fees[a, c]
                    price = amount * tariff["bps"] / 10000 + Decimal(str(tariff["flat"]))
                    bucket["fee"] = bucket.get("fee", 0) + price.quantize(
                        Decimal(1 if c == "JPY" else "0.01"), rounding=ROUND_HALF_UP)
        results.append(groups)
    return results
