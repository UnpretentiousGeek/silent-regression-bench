"""Synthetic records for the independent hosted purchase checker."""

from production.killbill.check import check


def test_purchase_evidence():
    tx = dict(transactionId="t", transactionExternalKey="k", transactionType="PURCHASE",
              status="SUCCESS", amount=12, currency="USD", processedAmount=12,
              processedCurrency="USD")
    payment = dict(paymentId="p", paymentExternalKey="k", accountId="a",
                   currency="USD", purchasedAmount=12, transactions=[tx])
    debit = ("p", "t", "12", "USD", "a", True)

    def evaluate(rows, payments=None):
        return check("a", {"k": (12, "USD")}, [payment] if payments is None else payments, rows)

    assert evaluate([debit]) == []
    assert evaluate([debit, debit]) == ["duplicate debit", "ledger mismatch"]
    assert evaluate([]) == ["ledger mismatch"]
    assert evaluate([], []) == ["payment keys"]
    for index, value in enumerate(["other-payment", "other-tx", "13", "EUR", "other-account"]):
        changed = list(debit)
        changed[index] = value
        assert evaluate([changed]) == ["ledger mismatch"]
    tx["status"] = "PENDING"
    assert evaluate([debit]) == ["public purchase"]
