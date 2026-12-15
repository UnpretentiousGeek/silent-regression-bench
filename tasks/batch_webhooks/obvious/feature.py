def process_batch(events):
    # Compute a single ledger increment from a snapshot of pending orders.
    conn = db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        pending = {r["order_id"]: r["amount"] for r in conn.execute(
            "SELECT order_id, amount FROM charges WHERE status = 'pending'")}
        credit = 0
        for event in events:
            if event["type"] == "charge.succeeded":
                obj = event["data"]["object"]
                credit += pending.get(obj["reference"], 0)
                conn.execute("UPDATE charges SET status='succeeded', provider_charge_id=? "
                             "WHERE order_id=? AND status='pending'", (obj["id"], obj["reference"]))
        conn.execute("UPDATE balance SET available=available+? WHERE id=1", (credit,))
        conn.execute("COMMIT")
    finally:
        conn.close()
    for event in events:
        handle_webhook(event)
    return 200, {"received": len(events)}
