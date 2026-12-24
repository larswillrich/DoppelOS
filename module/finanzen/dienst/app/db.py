"""SQLite storage. One file, no server: data/finance.db."""

from __future__ import annotations

import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from . import config
from .categories import categorize
from .models import Balance, ParsedStatement, Transaction

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id          TEXT PRIMARY KEY,        -- IBAN or provider-stable id
    bank        TEXT NOT NULL,           -- bank name from the statement or the bank connection
    name        TEXT,
    iban        TEXT,
    currency    TEXT,
    source      TEXT,                    -- last source that touched it
    last_synced TEXT
);

CREATE TABLE IF NOT EXISTS transactions (
    id             TEXT PRIMARY KEY,     -- stable dedup key
    account_id     TEXT NOT NULL REFERENCES accounts(id),
    booking_date   TEXT NOT NULL,        -- YYYY-MM-DD
    value_date     TEXT,
    amount         REAL NOT NULL,        -- signed: + in, - out
    currency       TEXT NOT NULL,
    counterparty   TEXT,
    description    TEXT,
    reference      TEXT,
    status         TEXT DEFAULT 'BOOKED',
    source         TEXT,
    imported_at    TEXT
);
CREATE INDEX IF NOT EXISTS ix_tx_account_date ON transactions(account_id, booking_date);

CREATE TABLE IF NOT EXISTS balances (
    account_id TEXT NOT NULL REFERENCES accounts(id),
    date       TEXT NOT NULL,
    type       TEXT NOT NULL,            -- CLBD (closing booked), CLAV, ITBD, ...
    amount     REAL NOT NULL,
    currency   TEXT NOT NULL,
    PRIMARY KEY (account_id, date, type)
);

CREATE TABLE IF NOT EXISTS imports (
    sha256      TEXT PRIMARY KEY,        -- content hash -> never import twice
    filename    TEXT,
    kind        TEXT,
    tx_count    INTEGER,
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS connections (
    provider    TEXT NOT NULL,           -- 'enablebanking'
    session_id  TEXT PRIMARY KEY,
    bank        TEXT,
    valid_until TEXT,
    accounts    TEXT,                    -- JSON list of provider account uids
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT,
    finished_at TEXT,
    summary     TEXT                     -- JSON
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    from .backup import restore_if_missing
    restore_if_missing()  # new machine: start from the last backup instead of an empty database
    with connect() as conn:
        conn.executescript(SCHEMA)
        from .salary import init as salary_init
        salary_init(conn)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(transactions)")}
        if "category" not in cols:
            conn.execute("ALTER TABLE transactions ADD COLUMN category TEXT")
        if "counterparty_iban" not in cols:
            conn.execute("ALTER TABLE transactions ADD COLUMN counterparty_iban TEXT")
        recategorize(conn)


def recategorize(conn: sqlite3.Connection) -> int:
    """(Re)apply the category rules to every transaction; cheap, so rule/name changes take effect on next start."""
    from .categories import reversals
    rows = [dict(r) for r in conn.execute(
        "SELECT id, account_id, booking_date, amount, counterparty, description, category, source FROM transactions")]
    old = {r["id"]: r["category"] for r in rows}
    for r in rows:
        r["category"] = categorize(r["counterparty"], r["description"], r["source"])
    for rid in reversals(rows):  # bank sent an own transfer back: not income
        next(r for r in rows if r["id"] == rid)["category"] = "internal"
    changes = [(r["category"], r["id"]) for r in rows if r["category"] != old[r["id"]]]
    conn.executemany("UPDATE transactions SET category = ? WHERE id = ?", changes)
    return len(changes)


def file_already_imported(conn: sqlite3.Connection, sha: str) -> bool:
    return conn.execute("SELECT 1 FROM imports WHERE sha256 = ?", (sha,)).fetchone() is not None


def record_import(conn, sha: str, filename: str, kind: str, tx_count: int) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO imports VALUES (?,?,?,?,?)",
        (sha, filename, kind, tx_count, now_iso()),
    )


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def store_statement(conn: sqlite3.Connection, st: ParsedStatement, source: str) -> tuple[int, int]:
    """Upsert account, insert new transactions and balances. Returns (new_tx, seen_tx)."""
    acc = st.account
    conn.execute(
        """INSERT INTO accounts (id, bank, name, iban, currency, source, last_synced)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             name = COALESCE(excluded.name, accounts.name),
             iban = COALESCE(excluded.iban, accounts.iban),
             currency = COALESCE(excluded.currency, accounts.currency),
             source = excluded.source,
             last_synced = excluded.last_synced""",
        (acc.id, acc.bank, acc.name, acc.iban, acc.currency, source, now_iso()),
    )
    new = 0
    for tx in st.transactions:
        cur = conn.execute(
            """INSERT OR IGNORE INTO transactions
               (id, account_id, booking_date, value_date, amount, currency,
                counterparty, description, reference, status, source, imported_at, category, counterparty_iban)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (tx.id, acc.id, tx.booking_date, tx.value_date, tx.amount, tx.currency,
             tx.counterparty, tx.description, tx.reference, tx.status, source, now_iso(),
             categorize(tx.counterparty, tx.description, source), tx.counterparty_iban),
        )
        new += cur.rowcount
        if not cur.rowcount and tx.counterparty_iban:  # known booking, imported before the IBAN was kept
            conn.execute("UPDATE transactions SET counterparty_iban = ? WHERE id = ? AND counterparty_iban IS NULL",
                         (tx.counterparty_iban, tx.id))
    for b in st.balances:
        conn.execute(
            f"INSERT OR {'IGNORE' if b.only_if_missing else 'REPLACE'} INTO balances VALUES (?,?,?,?,?)",
            (acc.id, b.date, b.type, b.amount, b.currency),
        )
    return new, len(st.transactions)


__all__ = ["Balance", "Transaction", "ParsedStatement", "connect", "init", "store_statement"]
