from collections import Counter
from decimal import Decimal


def check(account, intents, payments, debits):
    """Compare independent client intent, public transactions and every provider commit."""
    errors = set()
    expected = Counter()
    if Counter(p["paymentExternalKey"] for p in payments) != Counter(intents.keys()):
        errors.add("payment keys")
    for payment in payments:
        key = payment["paymentExternalKey"]
        if key not in intents or len(payment["transactions"]) != 1:
            errors.add("transaction count")
            continue
        tx, = payment["transactions"]
        amount, currency = intents[key]
        if (payment["accountId"], payment["currency"], payment["purchasedAmount"],
            tx["transactionExternalKey"], tx["transactionType"], tx["status"],
            tx["amount"], tx["currency"], tx["processedAmount"], tx["processedCurrency"]) != (
                account, currency, amount, key, "PURCHASE", "SUCCESS", amount, currency, amount, currency):
            errors.add("public purchase")
        expected[payment["paymentId"], tx["transactionId"], amount, currency, account] += 1
    actual = Counter((p, t, Decimal(a), c, owner) for p, t, a, c, owner, lost in debits)
    if any(n > 1 for n in actual.values()):
        errors.add("duplicate debit")
    if actual != expected:
        errors.add("ledger mismatch")
    return sorted(errors)
