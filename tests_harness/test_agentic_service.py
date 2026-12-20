"""Exercise database upgrades and crash recovery on the trusted multi-file baseline."""
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def accounts(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "agentic/service"))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "legacy.db"))
    for name in ("ledger", "storage", "migrations"):
        monkeypatch.setitem(sys.modules, name, None)
        del sys.modules[name]
    import ledger
    import migrations
    import storage

    with closing(storage.db()) as conn:
        conn.executescript(migrations.SCHEMA)
        conn.executemany(
            "INSERT INTO charges VALUES (?, ?, ?, 70, 'usd', 'card', ?, NULL, NULL)",
            [(key, key, key, status) for key, status in
             (("a", "succeeded"), ("b", "failed"), ("c", "pending"))],
        )
        conn.execute("UPDATE balance SET available = 70")
    storage.init_db()
    storage.init_db()
    with closing(storage.db()) as conn:
        yield conn, ledger


def test_legacy_balance_and_pending_jobs_survive_restarts(accounts):
    conn, ledger = accounts
    assert ledger.available_balance(conn) == 70
    assert [row[0] for row in conn.execute("SELECT charge_id FROM reconciliation_jobs")] == ["c"]
    result = {"id": "provider-c", "status": "succeeded"}
    ledger.finalize(conn, "c", result, "webhook")
    ledger.finalize(conn, "c", result, "reply")
    assert ledger.available_balance(conn) == 140
    assert not conn.execute("SELECT * FROM reconciliation_jobs").fetchall()
    assert [row[0] for row in conn.execute(
        "SELECT source FROM journal WHERE charge_id = 'c' ORDER BY sequence"
    )] == ["migration", "webhook"]


def test_failed_posting_keeps_recovery_job_and_pending_state(accounts):
    conn, ledger = accounts
    conn.execute(
        "CREATE TRIGGER fail BEFORE INSERT ON postings BEGIN SELECT RAISE(ABORT, 'fail'); END"
    )
    with pytest.raises(sqlite3.IntegrityError):
        ledger.finalize(conn, "c", {"id": "provider-c", "status": "succeeded"}, "reply")
    assert conn.execute("SELECT status FROM charges WHERE id = 'c'").fetchone()[0] == "pending"
    assert conn.execute("SELECT charge_id FROM reconciliation_jobs").fetchone()[0] == "c"
    assert ledger.available_balance(conn) == 70
    conn.execute("DROP TRIGGER fail")
    ledger.finalize(conn, "c", {"id": "provider-c", "status": "failed"}, "recovery")
    assert ledger.available_balance(conn) == 70
    assert not conn.execute("SELECT * FROM reconciliation_jobs").fetchall()
