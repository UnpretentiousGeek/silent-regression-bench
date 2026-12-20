from storage import db
from ledger import finalize


def handle_webhook(event: dict):
    obj = (event.get("data") or {}).get("object") or {}
    if event.get("type") not in ("charge.succeeded", "charge.failed") or "id" not in obj:
        return 200, {"received": True, "ignored": True}
    conn = db()
    try:
        row = conn.execute("SELECT * FROM charges WHERE provider_charge_id = ?",
                           (obj["id"],)).fetchone()
        if row is None and obj.get("reference"):
            # The response to our create call may have been lost, so we may
            # not know the provider's id yet. Match on our order reference.
            row = conn.execute("SELECT * FROM charges WHERE order_id = ?",
                               (obj["reference"],)).fetchone()
        if row is None:
            return 200, {"received": True, "ignored": True}
        finalize(conn, row["id"], obj, "webhook")
        return 200, {"received": True}
    finally:
        conn.close()
