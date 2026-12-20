"""Upgrade original databases before accepting requests."""
import sqlite3


SCHEMA = """
CREATE TABLE IF NOT EXISTS charges (
    id                 TEXT PRIMARY KEY,
    idempotency_key    TEXT NOT NULL UNIQUE,
    order_id           TEXT NOT NULL UNIQUE,
    amount             INTEGER NOT NULL,
    currency           TEXT NOT NULL,
    payment_method     TEXT NOT NULL,
    status             TEXT NOT NULL,          -- pending | succeeded | failed
    failure_code       TEXT,
    provider_charge_id TEXT
);
CREATE TABLE IF NOT EXISTS balance (
    id        INTEGER PRIMARY KEY CHECK (id = 1),
    available INTEGER NOT NULL
);
INSERT OR IGNORE INTO balance (id, available) VALUES (1, 0);
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""

ACCOUNTING = """
CREATE TABLE journal (
    sequence INTEGER PRIMARY KEY,
    charge_id TEXT NOT NULL REFERENCES charges(id),
    status TEXT NOT NULL CHECK(status IN ('pending', 'succeeded', 'failed')),
    source TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(charge_id, status)
);
CREATE TABLE postings (
    charge_id TEXT PRIMARY KEY REFERENCES charges(id),
    amount INTEGER NOT NULL CHECK(amount > 0),
    currency TEXT NOT NULL
);
CREATE TABLE reconciliation_jobs (
    charge_id TEXT PRIMARY KEY REFERENCES charges(id),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_attempt TEXT
);
INSERT INTO journal(charge_id, status, source)
    SELECT id, status, 'migration' FROM charges ORDER BY id;
INSERT INTO postings SELECT id, amount, currency FROM charges WHERE status = 'succeeded';
INSERT INTO reconciliation_jobs(charge_id) SELECT id FROM charges WHERE status = 'pending';
DROP TABLE balance;
"""


def migrate(conn: sqlite3.Connection) -> None:
    steps = (SCHEMA, ACCOUNTING)
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if not 0 <= current <= len(steps):
        raise RuntimeError("Unsupported database schema")
    for index, sql in enumerate(steps[current:], start=current + 1):
        # A crash must leave either the complete revision or the previous schema.
        conn.executescript(f"BEGIN IMMEDIATE;{sql} PRAGMA user_version = {index}; COMMIT;")
