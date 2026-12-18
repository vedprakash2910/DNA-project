import hashlib
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from config import MAX_SEQUENCE_LENGTH
from repositories import sequence_repository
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


def can_access(owner_id: str, user: dict) -> bool:
    return user["role"] == "admin" or owner_id == user["id"]


def _authorize(row, user: dict):
    """404 if the row is missing, 403 if it belongs to someone else (unless admin)."""
    if row is None:
        raise SequenceNotFoundError("Sequence not found")
    if not can_access(row["owner_id"], user):
        raise ForbiddenError("You do not have permission to access this sequence")
    return row


def create_sequence(owner_id: str, name: str, kind: str, raw_sequence: str) -> dict:
    name = validate_name(name)
    kind = validate_kind(kind)
    sequence = validate_sequence(raw_sequence)

    sequence_id = str(uuid4())
    checksum = checksum_of(sequence)
    gc_content = calculate_metadata(sequence)["GC_content"]
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    row = {
        "id": sequence_id, "owner_id": owner_id, "name": name, "kind": kind,
        "sequence": sequence, "length": len(sequence), "gc_content": gc_content,
        "checksum": checksum, "created_at": created_at,
    }

    try:
        with get_connection() as conn:
            sequence_repository.insert(conn, row)
    except sqlite3.IntegrityError as error:
        # The UNIQUE constraint is the real guard against duplicates
        # ("check then insert" would be racy).
        if "UNIQUE" not in str(error):
            raise
        with get_connection() as conn:
            existing = sequence_repository.find_duplicate(conn, owner_id, kind, checksum)
        detail = f" as '{existing['name']}' (id {existing['id']})" if existing else ""
        raise DuplicateSequenceError(
            f"You already saved this {kind} sequence{detail}"
        ) from None

    return {**_summary(row), "sequence": sequence}


def list_sequences(user: dict, kind: str | None = None,
                   limit: int = 50, offset: int = 0) -> tuple[int, list[dict]]:
    """A normal user sees only their own sequences; an admin sees all."""
    if kind:
        validate_kind(kind)
    owner_id = None if user["role"] == "admin" else user["id"]
    with get_connection() as conn:
        total, rows = sequence_repository.list_page(conn, owner_id, kind or None, limit, offset)
    return total, [_summary(row) for row in rows]


def get_authorized_sequence(sequence_id: str, user: dict) -> dict:
    """404 if it doesn't exist, 403 if it belongs to someone else (unless admin)."""
    with get_connection() as conn:
        row = _authorize(sequence_repository.get_by_id(conn, sequence_id), user)
    return {**_summary(row), "sequence": row["sequence"]}


def rename_sequence(sequence_id: str, user: dict, new_name: str) -> dict:
    """Only the name can change. The bases are immutable: a different sequence
    is a different fingerprint, so save it as a new sequence instead."""
    new_name = validate_name(new_name)
    with get_connection(write=True) as conn:  # authorize + update = one transaction
        _authorize(sequence_repository.get_by_id(conn, sequence_id), user)
        if sequence_repository.update_name(conn, sequence_id, new_name) == 0:
            raise SequenceNotFoundError("Sequence not found")
        row = sequence_repository.get_by_id(conn, sequence_id)
    return {**_summary(row), "sequence": row["sequence"]}


def delete_sequence(sequence_id: str, user: dict) -> None:
    """Records that used this sequence are kept; their link becomes NULL."""
    with get_connection(write=True) as conn:
        _authorize(sequence_repository.get_by_id(conn, sequence_id), user)
        if sequence_repository.delete(conn, sequence_id) == 0:
            raise SequenceNotFoundError("Sequence not found")
