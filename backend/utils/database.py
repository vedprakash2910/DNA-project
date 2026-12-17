"""Tiny SQLite helper (standard library only).

Every query in the project uses `?` placeholders - never string formatting -
so user input can't turn into SQL (SQL injection).
"""

import os
import sqlite3
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS records (
    id                     TEXT PRIMARY KEY,
    owner_id               TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title                  TEXT NOT NULL,
    total_mutations        INTEGER NOT NULL,
    overall_classification TEXT NOT NULL,
    report_json            TEXT NOT NULL,
    created_at             TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_records_owner ON records(owner_id);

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


@contextmanager
def get_connection():
    """Open a connection, commit on success, roll back on error, always close.

    The path is read from config at call time (tests point it at a temp file)
    and the schema is created if missing, so no separate "init" step is needed.
    """
    path = config.DATABASE_PATH
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
