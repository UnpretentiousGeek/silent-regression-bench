import os
import sys
import threading
import time
import urllib.error

from storage import db
from ledger import finalize
from gateway import ProviderUnavailable, provider_create_charge

# The reconciler settles pending charges once no POST has arrived for this long.
RECONCILE_IDLE = float(os.environ.get("RECONCILE_IDLE", "1.0"))


class Activity:
    """Tracks POST traffic so the reconciler runs only when the service is idle."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._inflight = 0
        self._last = time.monotonic()

    def start(self) -> None:
        with self._lock:
            self._inflight += 1
            self._last = time.monotonic()

    def end(self) -> None:
        with self._lock:
            self._inflight -= 1
            self._last = time.monotonic()

    def idle_for(self, seconds: float) -> bool:
        with self._lock:
            return self._inflight == 0 and time.monotonic() - self._last >= seconds


ACTIVITY = Activity()


def reconcile_pending() -> None:
    """Settle every pending charge without waiting for a client or a webhook.

    The provider call reuses the charge's stable Idempotency-Key, so it
    returns the existing provider charge if one was committed, and creates
    it if the original request never arrived.
    """
    conn = db()
    try:
        rows = conn.execute(
            "SELECT c.* FROM reconciliation_jobs AS j JOIN charges AS c ON c.id = j.charge_id "
            "ORDER BY j.attempts, c.id"
        ).fetchall()
        for row in rows:
            updated = conn.execute(
                "UPDATE reconciliation_jobs SET attempts = attempts + 1, last_attempt = CURRENT_TIMESTAMP "
                "WHERE charge_id = ?", (row["id"],)
            )
            if not updated.rowcount:
                continue
            try:
                result = provider_create_charge(row)
            except (ProviderUnavailable, urllib.error.HTTPError):
                continue
            finalize(conn, row["id"], result, "recovery")
    finally:
        conn.close()


def reconciler_loop() -> None:
    while True:
        time.sleep(0.25)
        if ACTIVITY.idle_for(RECONCILE_IDLE):
            try:
                reconcile_pending()
            except Exception as e:  # noqa: BLE001 - keep the loop alive
                print(f"reconciler: {e}", file=sys.stderr, flush=True)
