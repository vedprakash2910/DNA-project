import hashlib
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from config import MAX_SEQUENCE_LENGTH
from services.mutation_service import calculate_metadata
from utils.database import get_connection
from utils.exceptions import (
    DuplicateSequenceError,
    ForbiddenError,
    InvalidSequenceError,
    MissingSequenceError,
    ReportSequenceTooLongError,
    SequenceNotFoundError,
)
from utils.validation import normalize_sequence, _find_invalid_base_with_position

KINDS = ("reference", "sample")
MAX_NAME_LENGTH = 100

def validate_name(name) -> str:
    name = (name or "").strip()
    if not name:
        raise InvalidSequenceError("Sequence name must not be empty")
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidSequenceError(f"Sequence name is too long (maximum {MAX_NAME_LENGTH} characters)")
    return name


def validate_kind(kind) -> str:
    if kind not in KINDS:
        raise InvalidSequenceError("kind must be 'reference' or 'sample'")
    return kind


def validate_sequence(raw) -> str:
    """Normalize (drop FASTA header / whitespace, upper-case) and validate."""
    sequence = normalize_sequence(raw)
    if not sequence:
        raise MissingSequenceError("Sequence must not be empty")
    if len(sequence) > MAX_SEQUENCE_LENGTH:
        raise ReportSequenceTooLongError(
            f"Sequence is too long ({len(sequence)} bases). Maximum allowed is {MAX_SEQUENCE_LENGTH} bases."
        )
    invalid = _find_invalid_base_with_position(sequence)
    if invalid:
        base, position = invalid
        raise InvalidSequenceError(
            f"Sequence contains invalid character '{base}' at position {position}. "
            "Only A, T, G and C are allowed."
        )
    return sequence


def checksum_of(sequence: str) -> str:
    """SHA-256 of the normalized sequence: the fingerprint used to detect duplicates."""
    return hashlib.sha256(sequence.encode("ascii")).hexdigest()


def _summary(row) -> dict:
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "name": row["name"],
        "kind": row["kind"],
        "length": row["length"],
        "gc_content": row["gc_content"],
        "checksum": row["checksum"],
        "created_at": row["created_at"],
    }


def _fetch(sequence_id: str):
    with get_connection() as conn:
        return conn.execute("SELECT * FROM sequences WHERE id = ?", (sequence_id,)).fetchone()


def can_access(owner_id: str, user: dict) -> bool:
    return user["role"] == "admin" or owner_id == user["id"]



def create_sequence(owner_id: str, name: str, kind: str, raw_sequence: str) -> dict:
    name = validate_name(name)
    kind = validate_kind(kind)
    sequence = validate_sequence(raw_sequence)

    sequence_id = str(uuid4())
    checksum = checksum_of(sequence)
    gc_content = calculate_metadata(sequence)["GC_content"]
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO sequences (id, owner_id, name, kind, sequence, length, "
                "gc_content, checksum, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sequence_id, owner_id, name, kind, sequence, len(sequence),
                 gc_content, checksum, created_at),
            )
    except sqlite3.IntegrityError as error:
        if "UNIQUE" not in str(error):
            raise
        with get_connection() as conn:
            existing = conn.execute(
                "SELECT id, name FROM sequences WHERE owner_id = ? AND kind = ? AND checksum = ?",
                (owner_id, kind, checksum),
            ).fetchone()
        detail = f" as '{existing['name']}' (id {existing['id']})" if existing else ""
        raise DuplicateSequenceError(
            f"You already saved this {kind} sequence{detail}"
        ) from None

    return {
        "id": sequence_id, "owner_id": owner_id, "name": name, "kind": kind,
        "length": len(sequence), "gc_content": gc_content, "checksum": checksum,
        "created_at": created_at, "sequence": sequence,
    }


def list_sequences(user: dict, kind: str | None = None,
                   limit: int = 50, offset: int = 0) -> tuple[int, list[dict]]:
    """A normal user sees only their own sequences; an admin sees all."""
    where, params = [], []
    if user["role"] != "admin":
        where.append("owner_id = ?")
        params.append(user["id"])
    if kind:
        where.append("kind = ?")
        params.append(validate_kind(kind))
    clause = f"WHERE {' AND '.join(where)}" if where else ""

    with get_connection() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM sequences {clause}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM sequences {clause} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    return total, [_summary(row) for row in rows]


def get_authorized_sequence(sequence_id: str, user: dict) -> dict:
    """404 if it doesn't exist, 403 if it belongs to someone else (unless admin)."""
    row = _fetch(sequence_id)
    if row is None:
        raise SequenceNotFoundError("Sequence not found")
    if not can_access(row["owner_id"], user):
        raise ForbiddenError("You do not have permission to access this sequence")
    return {**_summary(row), "sequence": row["sequence"]}



def rename_sequence(sequence_id: str, user: dict, new_name: str) -> dict:
    """Only the name can change. The bases are immutable: a different sequence
    is a different fingerprint, so save it as a new sequence instead."""
    new_name = validate_name(new_name)
    get_authorized_sequence(sequence_id, user)  # raises 404 / 403
    with get_connection() as conn:
        conn.execute("UPDATE sequences SET name = ? WHERE id = ?", (new_name, sequence_id))
    return get_authorized_sequence(sequence_id, user)

def delete_sequence(sequence_id: str, user: dict) -> None:
    get_authorized_sequence(sequence_id, user)  
    with get_connection() as conn:
        conn.execute("DELETE FROM sequences WHERE id = ?", (sequence_id,))