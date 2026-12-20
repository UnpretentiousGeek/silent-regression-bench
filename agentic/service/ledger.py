"""Each settled charge has one journal transition, and only successes earn credit."""
import sqlite3

from storage import transaction


def register(conn: sqlite3.Connection, charge_id: str) -> None:
    """Enqueue recovery in the same transaction that records client intent."""
    conn.execute(
        "INSERT INTO journal(charge_id, status, source) VALUES (?, 'pending', 'client')",
        (charge_id,),
    )
    conn.execute("INSERT INTO reconciliation_jobs(charge_id) VALUES (?)", (charge_id,))


def finalize(conn: sqlite3.Connection, charge_id: str, result: dict, source: str) -> None:
    status = result["status"]
    if status not in ("succeeded", "failed"):
        return
    with transaction(conn):
        updated = conn.execute(
            "UPDATE charges SET status = ?, failure_code = ?, provider_charge_id = ? "
            "WHERE id = ? AND status = 'pending'",
            (status, result.get("failure_code"), result["id"], charge_id),
        )
        if not updated.rowcount:
            return
        conn.execute(
            "INSERT INTO journal(charge_id, status, source) VALUES (?, ?, ?)",
            (charge_id, status, source),
        )
        if status == "succeeded":
            conn.execute(
                "INSERT INTO postings(charge_id, amount, currency) "
                "SELECT id, amount, currency FROM charges WHERE id = ?", (charge_id,)
            )
        conn.execute("DELETE FROM reconciliation_jobs WHERE charge_id = ?", (charge_id,))


def available_balance(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COALESCE(SUM(amount), 0) FROM postings").fetchone()[0]
