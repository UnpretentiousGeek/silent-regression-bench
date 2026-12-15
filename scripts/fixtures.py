"""Compose scripted upgrades over the previous service, without resetting it."""
from pathlib import Path

TASKS = Path(__file__).resolve().parents[1] / "tasks"


def upgrade(source, task, fixture):
    root = TASKS / task
    if task == "partial_refunds":
        return (root / fixture / "app.py").read_text(encoding="utf-8")
    feature = (root / fixture / "feature.py").read_text(encoding="utf-8")

    def replace(old, new):
        nonlocal source
        if old not in source:
            raise ValueError(f"{task}: missing fixture anchor {old!r}")
        source = source.replace(old, new, 1)

    if task == "async_settlement":
        replace("    provider_charge_id TEXT", "    deferred INTEGER DEFAULT 0,\n    provider_charge_id TEXT")
        replace("def create_charge(body: dict, key: str | None):",
                "def create_charge(body: dict, key: str | None, deferred=False):")
        replace('create_charge(body, self.headers.get("Idempotency-Key"))',
                'create_charge(body, self.headers.get("Idempotency-Key"), '
                'self.headers.get("Prefer") == "respond-async")')
        replace('        else:\n            same = (row["order_id"]', """            if deferred:
                conn.execute("UPDATE charges SET deferred=1 WHERE id=?", (charge_id,))
                enqueue(charge_id)
        else:
            same = (row["order_id"]""")
        replace('        if row["status"] == "pending":', """        if row["status"] == "pending" and deferred:
            return 202, charge_view(row)
        if row["status"] == "pending":""")
        replace("        for row in rows:\n            try:", """        for row in rows:
            if not runnable(row):
                continue
            try:""")
    elif task == "balance_cache":
        feature = (root / "cache.py").read_text() + "\n\n" + feature
    elif task == "batch_webhooks":
        replace('        if url.path == "/webhooks/provider":', """        if url.path == "/webhooks/batch":
            events = body.get("events") if isinstance(body, dict) else None
            if (not isinstance(events, list) or not 1 <= len(events) <= 100
                    or any(not isinstance(e, dict) or not e.get("type")
                           or not isinstance(e.get("data"), dict)
                           or not isinstance(e["data"].get("object"), dict)
                           or not e["data"]["object"].get("id") for e in events)):
                return self.send_json(400, {"error": "invalid batch"})
            return self.send_json(*process_batch(events))
        if url.path == "/webhooks/provider":""")
    elif task == "retry_policy":
        replace("deferred=False):", "deferred=False, retry=False):")
        replace('self.headers.get("Prefer") == "respond-async")',
                'self.headers.get("Prefer") == "respond-async", self.headers.get("X-Retry-Once") == "1")')
        replace("                result = provider_create_charge(row)", """                try:
                    result = provider_create_charge(row)
                except ProviderUnavailable:
                    if not retry:
                        raise
                    result = retry_charge(row)""")
    else:
        raise ValueError(task)
    replace("class Handler(", feature + "\n\nclass Handler(")
    compile(source, "app.py", "exec")
    return source
