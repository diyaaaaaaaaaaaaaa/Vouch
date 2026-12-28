"""SQLite storage. Every change happens inside one transaction."""

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from vouch.core.activity_log import FIRST_PREV_HASH, make_entry

REPEAT_WINDOW_MS = 60_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS owners (
    owner_id TEXT PRIMARY KEY, name TEXT, is_test INTEGER,
    registration_allowed INTEGER DEFAULT 0, created_ms INTEGER);
CREATE TABLE IF NOT EXISTS owner_logins (
    token_hash TEXT PRIMARY KEY, owner_id TEXT, expires_ms INTEGER);
CREATE TABLE IF NOT EXISTS agents (
    agent_id TEXT PRIMARY KEY, owner_id TEXT, name TEXT, profile TEXT,
    owner_signature TEXT, agent_signature TEXT, replaces TEXT, replaced_by TEXT,
    registered_ms INTEGER, paused_by TEXT, quarantined INTEGER DEFAULT 0,
    revoked_by TEXT, quarantine_from INTEGER DEFAULT 0,
    probation_issued INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, agent_id TEXT, last_seen_ms INTEGER,
    closed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS nonces (scope TEXT, nonce TEXT, PRIMARY KEY (scope, nonce));
CREATE TABLE IF NOT EXISTS jobs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT UNIQUE, agent_id TEXT,
    skill TEXT, case_id TEXT, outcome TEXT, counted INTEGER);
CREATE TABLE IF NOT EXISTS identity_violations (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT, skill TEXT);
CREATE TABLE IF NOT EXISTS reviews (
    job_id TEXT PRIMARY KEY, reviewer_id TEXT, reviewee_id TEXT, skill TEXT,
    value INTEGER, reason TEXT);
CREATE TABLE IF NOT EXISTS vouches (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, voucher_id TEXT, newcomer_id TEXT, skill TEXT,
    reason TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY, task_type TEXT, case_id TEXT, state TEXT, lead_id TEXT,
    probation INTEGER DEFAULT 0, revised INTEGER DEFAULT 0, report TEXT,
    lead_deadline_ms INTEGER, created_ms INTEGER, mode TEXT,
    lead_extended INTEGER DEFAULT 0, lead_round INTEGER DEFAULT 0, note TEXT, reused TEXT);
CREATE TABLE IF NOT EXISTS steps (
    step_id TEXT PRIMARY KEY, task_id TEXT, skill TEXT, agent_id TEXT, hired_by TEXT,
    state TEXT, attempt INTEGER DEFAULT 1, extended INTEGER DEFAULT 0,
    revision INTEGER DEFAULT 0, contract TEXT,
    permit TEXT, output TEXT, deadline_ms INTEGER, check_outcome TEXT, check_reason TEXT,
    heard_ms INTEGER, mode TEXT, hirer_proven INTEGER, earlier TEXT);
CREATE TABLE IF NOT EXISTS discovery_runs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, skill TEXT, at_ms INTEGER,
    candidates TEXT, chosen_id TEXT, reason TEXT, top_choice INTEGER);
CREATE TABLE IF NOT EXISTS alerts (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, owner_id TEXT, agent_id TEXT, text TEXT,
    at_ms INTEGER, count INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS log_repeats (
    entry TEXT PRIMARY KEY, since_ms INTEGER, count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS activity_log (idx INTEGER PRIMARY KEY, entry TEXT);
"""

# Columns added after data was first saved: (table, column, definition).
ADDED_COLUMNS = (
    ("tasks", "lead_round", "INTEGER DEFAULT 0"),
    ("alerts", "count", "INTEGER DEFAULT 1"),
    ("tasks", "note", "TEXT"),
    ("tasks", "reused", "TEXT"),
    ("steps", "hirer_proven", "INTEGER"),
    ("steps", "earlier", "TEXT"),
)


def upgrade(conn: sqlite3.Connection) -> None:
    """Older databases gain the new columns. Nothing saved is changed or removed."""
    for table, column, definition in ADDED_COLUMNS:
        present = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in present:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


class Database:
    def __init__(self, data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self.head_file = data_dir / "log_head.txt"  # latest hash, kept outside the database
        self._lock = threading.RLock()
        # isolation_level=None: we write BEGIN and COMMIT ourselves.
        self._conn = sqlite3.connect(
            data_dir / "vouch.db", check_same_thread=False, isolation_level=None
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        upgrade(self._conn)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """One request at a time, all or nothing."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")
            self._save_log_head()

    def _save_log_head(self) -> None:
        row = self._conn.execute(
            "SELECT entry FROM activity_log ORDER BY idx DESC LIMIT 1"
        ).fetchone()
        if row:
            self.head_file.write_text(json.loads(row["entry"])["hash"], encoding="utf-8")

    def saved_log_head(self) -> str | None:
        if not self.head_file.exists():
            return None
        return self.head_file.read_text(encoding="utf-8").strip() or None

    def close(self) -> None:
        self._conn.close()


class SqlNonceStore:
    """Same interface as the core NonceStore, saved with the rest of the request."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def use(self, scope: str, nonce: str) -> bool:
        cursor = self._conn.execute("INSERT OR IGNORE INTO nonces VALUES (?, ?)", (scope, nonce))
        return cursor.rowcount == 1


def write_log(
    conn: sqlite3.Connection,
    now_ms: int,
    actor: str,
    action: str,
    reason: str,
    details: dict[str, Any] | None = None,
) -> None:
    row = conn.execute("SELECT idx, entry FROM activity_log ORDER BY idx DESC LIMIT 1").fetchone()
    index = row["idx"] + 1 if row else 0
    prev_hash = json.loads(row["entry"])["hash"] if row else FIRST_PREV_HASH
    entry = make_entry(index, prev_hash, actor, action, reason, details or {}, now_ms)
    conn.execute("INSERT INTO activity_log VALUES (?, ?)", (index, json.dumps(entry)))


def write_log_once(
    conn: sqlite3.Connection,
    now_ms: int,
    actor: str,
    action: str,
    reason: str,
    details: dict[str, Any] | None = None,
) -> None:
    """The first of a kind is logged at once; the same again within a minute is only counted,
    so junk cannot flood the log.
    """
    entry = json.dumps([actor, action, reason, details or {}], sort_keys=True)
    row = conn.execute("SELECT * FROM log_repeats WHERE entry = ?", (entry,)).fetchone()
    if row and now_ms - row["since_ms"] < REPEAT_WINDOW_MS:
        conn.execute("UPDATE log_repeats SET count = count + 1 WHERE entry = ?", (entry,))
        return
    flush_repeats(conn, now_ms)
    write_log(conn, now_ms, actor, action, reason, details)
    conn.execute("INSERT OR REPLACE INTO log_repeats VALUES (?, ?, 0)", (entry, now_ms))


def flush_repeats(conn: sqlite3.Connection, now_ms: int) -> None:
    """A finished minute's repeats become one new entry with their number."""
    rows = conn.execute(
        "SELECT * FROM log_repeats WHERE since_ms <= ?", (now_ms - REPEAT_WINDOW_MS,)
    ).fetchall()
    for row in rows:
        if row["count"]:
            actor, action, reason, details = json.loads(row["entry"])
            write_log(conn, now_ms, actor, action, reason, details | {"repeats": row["count"]})
        conn.execute("DELETE FROM log_repeats WHERE entry = ?", (row["entry"],))


def read_log(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT entry FROM activity_log ORDER BY idx").fetchall()
    return [json.loads(row["entry"]) for row in rows]


def update(conn: sqlite3.Connection, table: str, key: str, key_value: str, **values: Any) -> None:
    """Table and column names come from our own code, never from a request."""
    columns = ", ".join(f"{name} = ?" for name in values)
    conn.execute(f"UPDATE {table} SET {columns} WHERE {key} = ?", (*values.values(), key_value))
