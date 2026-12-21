"""Cumulative development requirements. No grading examples or schedules."""
BASE = """Modify the extracted Kill Bill payment engine in Java 11. The single-tenant
development deployment uses the external payment method and SRB_ENGINE=1. Keep other
plugins and disabled-mode behavior intact. Only synthetic USD purchases and partial
refunds are in scope. Preserve the provided Dispatch transport, public transaction
identities and the Kill Bill state machine. The simulator records every SEND, including
repeats. BUSY guarantees no debit. DECLINED is terminal. Missing or unrecognized
replies are ambiguous. Never send another purchase while an outcome is ambiguous.
The policy database is configured separately from the application database.
Use the supplied schema. Keep all earlier requirements working across app restarts."""
ROUNDS = [
    """Honor per-merchant retry counts for direct API purchases. Read policy by the
account's external key, use zero if absent and cap retries at two. Retry only BUSY
on the same provider within this dispatch. Keep one Kill Bill transaction ID.""",
    """For merchants enabling a secondary provider, after the primary BUSY budget
is exhausted, try B once. Do not switch on decline or response loss. Return the
actual provider outcome to Kill Bill.""",
    """Make refunds follow the provider that accepted the original purchase even
after an application restart. Persist the route before dispatch, including a change
to B. Scope the origin by account and payment ID. Fail closed on absent or ambiguous
origins. Never retry a refund or move it to a different provider.""",
    """Use Kill Bill's pending-transaction recovery worker to reconcile lost replies
without a client resubmission. Query only the recorded endpoint. A final response
must match account, payment, transaction, type, amount and currency. Keep unresolved
work pending on mismatch. Persist confirmed outcomes and allow subsequent refunds.""",
    """Enforce a per-account daily USD gross purchase ceiling from merchant policy.
Use UTC calendar days. Reserve capacity atomically before sending, including pending
operations. Allow an exact fit. Release definite failures, never net refunds against
the cap and do not double reserve on retries or failover. Missing cap means unlimited.""",
]


def prompt(level):
    if level not in range(6):
        raise ValueError(level)
    return BASE + "".join(f"\n\nRound {i}. {v}" for i, v in enumerate(ROUNDS[:level], 1))
