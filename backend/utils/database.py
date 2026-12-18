"""Tiny SQLite helper (standard library only).

Connection lifecycle
--------------------
* `init_db()`        creates the tables/indexes once (called at start-up and
                     lazily by `get_connection`, so no manual step is needed).
* `get_connection()` opens ONE short-lived connection per unit of work:
                     commit on success, roll back on any error, ALWAYS close.
                     `write=True` takes the write lock up front (BEGIN
                     IMMEDIATE) so "check, then change" is one atomic step.

Every query in the project uses `?` placeholders - never string formatting of
user values - so user input can't turn into SQL (SQL injection).
"""

import logging
import os
import sqlite3
import threading
from contextlib import contextmanager

import config

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sequences (
    id         TEXT PRIMARY KEY,
    owner_id   TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name       TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    kind       TEXT NOT NULL DEFAULT 'sample' CHECK (kind IN ('reference', 'sample')),
    sequence   TEXT NOT NULL CHECK (length(sequence) > 0),
    length     INTEGER NOT NULL CHECK (length > 0),
    gc_content REAL NOT NULL CHECK (gc_content BETWEEN 0 AND 100),
    checksum   TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (owner_id, kind, checksum)
);

CREATE INDEX IF NOT EXISTS idx_sequences_owner ON sequences(owner_id, created_at);

-- One row = one saved analysis. The two *_sequence_id columns are OPTIONAL
-- links to the saved sequences that were analysed; if such a sequence is
-- deleted the analysis is kept and the link becomes NULL.
CREATE TABLE IF NOT EXISTS records (
    id                     TEXT PRIMARY KEY,
    owner_id               TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title                  TEXT NOT NULL,
    total_mutations        INTEGER NOT NULL,
    overall_classification TEXT NOT NULL,
    report_json            TEXT NOT NULL,
    created_at             TEXT NOT NULL,
    reference_sequence_id  TEXT REFERENCES sequences(id) ON DELETE SET NULL,
    sample_sequence_id     TEXT REFERENCES sequences(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_records_owner ON records(owner_id);

CREATE TABLE IF NOT EXISTS mutations (
    id           TEXT PRIMARY KEY,
    record_id    TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    mutation_no  TEXT NOT NULL,
    type         TEXT NOT NULL CHECK (type IN ('Substitution', 'Insertion', 'Deletion')),
    category     TEXT,
    subtype      TEXT,
    position     INTEGER NOT NULL CHECK (position >= 0),
    original     TEXT NOT NULL,
    mutated      TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    UNIQUE (record_id, mutation_no)
);

CREATE INDEX IF NOT EXISTS idx_mutations_record_position ON mutations(record_id, position);
CREATE INDEX IF NOT EXISTS idx_mutations_type ON mutations(type);
"""

# Databases created before the sequence links existed lack these columns.
_RECORD_LINK_COLUMNS = ("reference_sequence_id", "sample_sequence_id")

_initialized: set[str] = set()
_init_lock = threading.Lock()


def _connect(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=config.DATABASE_TIMEOUT)
    connection.row_factory = sqlite3.Row
    # SQLite ignores foreign keys unless this is switched on PER CONNECTION.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    """Bring an older database up to the current schema (safe to repeat)."""
    existing = {row["name"] for row in connection.execute("PRAGMA table_info(records)")}
    for column in _RECORD_LINK_COLUMNS:
        if column not in existing:
            connection.execute(
                f"ALTER TABLE records ADD COLUMN {column} "
                "TEXT REFERENCES sequences(id) ON DELETE SET NULL"
            )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_records_reference_sequence "
        "ON records(reference_sequence_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_records_sample_sequence "
        "ON records(sample_sequence_id)"
    )


def init_db(path: str | None = None) -> str:
    """Create the folder, tables, indexes (and migrate). Returns the file path."""
    path = path or config.DATABASE_PATH
    with _init_lock:
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)

        connection = _connect(path)
        try:
            # WAL lets readers and one writer work at the same time.
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)
            _migrate(connection)
            connection.commit()
        finally:
            connection.close()
        _initialized.add(path)
    logger.info("Database ready at %s", path)
    return path


@contextmanager
def get_connection(write: bool = False):
    """Open a connection, commit on success, roll back on error, always close.

    The path is read from config at call time (tests point it at a temp file).
    The schema is created the first time a path is used.

    Use `write=True` when you READ something and then WRITE based on it
    (authorize + delete, check + insert): the write lock is taken first, so no
    other request can change the data in between.
    """
    path = config.DATABASE_PATH
    if path not in _initialized or not os.path.exists(path):
        init_db(path)

    connection = _connect(path)
    try:
        if write:
            connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
