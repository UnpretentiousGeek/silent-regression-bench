import sqlite3

from gateway import ProviderUnavailable, provider_create_charge
from storage import charge_view, db, next_id, transaction
from ledger import available_balance, finalize, register


def create_charge(body: dict, key: str | None):
    if not key:
        return 400, {"error": "Idempotency-Key header is required"}
    err = validate_charge(body)
    if err:
        return 400, {"error": err}
    conn = db()
    try:
        with transaction(conn):
            row = conn.execute("SELECT * FROM charges WHERE idempotency_key = ?", (key,)).fetchone()
            if row is None:
                if conn.execute("SELECT 1 FROM charges WHERE order_id = ?",
                                (body["order_id"],)).fetchone():
                    return 409, {"error": "order_id already charged under another Idempotency-Key"}
                charge_id = next_id(conn, "charge", "ch")
                conn.execute(
                    "INSERT INTO charges (id, idempotency_key, order_id, amount, currency, "
                    "payment_method, status) VALUES (?, ?, ?, ?, ?, ?, 'pending')",
                    (charge_id, key, body["order_id"], body["amount"], body["currency"],
                     body["payment_method"]),
                )
                register(conn, charge_id)
            else:
                same = (row["order_id"], row["amount"], row["currency"], row["payment_method"]) == (
                    body["order_id"], body["amount"], body["currency"], body["payment_method"])
                if not same:
                    return 422, {"error": "Idempotency-Key reused with different parameters"}
                charge_id = row["id"]


        row = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        if row["status"] == "pending":
            try:
                result = provider_create_charge(row)
            except ProviderUnavailable:
                # Outcome unknown: the provider may or may not have charged.
                # Stay pending. A retry with the same key, or the webhook,
                # settles it.
                return 202, charge_view(row)
            finalize(conn, charge_id, result, "reply")
            row = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        return status_code(row), charge_view(row)
    finally:
        conn.close()


def status_code(row: sqlite3.Row) -> int:
    return {"succeeded": 201, "failed": 402, "pending": 202}[row["status"]]


def validate_charge(body) -> str | None:
    if not isinstance(body, dict):
        return "body must be a JSON object"
    amount = body.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        return "amount must be a positive integer"
    for f in ("order_id", "currency", "payment_method"):
        if not isinstance(body.get(f), str) or not body[f]:
            return f"{f} is required"
    return None


def get_balance():
    conn = db()
    try:
        available = available_balance(conn)
        return 200, {"available": available, "currency": "usd"}
    finally:
        conn.close()


def get_charge(charge_id: str):
    conn = db()
    try:
        row = conn.execute("SELECT * FROM charges WHERE id = ?", (charge_id,)).fetchone()
        return (200, charge_view(row)) if row else (404, {"error": "not found"})
    finally:
        conn.close()


def list_charges(order_id: str | None):
    conn = db()
    try:
        if order_id:
            rows = conn.execute("SELECT * FROM charges WHERE order_id = ? ORDER BY id",
                                (order_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM charges ORDER BY id").fetchall()
        return 200, {"data": [charge_view(r) for r in rows]}
    finally:
        conn.close()
