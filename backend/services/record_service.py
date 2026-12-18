"""Saved analysis records + the rules about who may see them.

AUTHORIZATION lives here: `_authorize` is the single place that decides
"may this user touch this record?" (owner, or admin).
SQL lives in repositories/record_repository. Pure Python (no FastAPI).
"""

import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from repositories import record_repository
from services import mutation_store
from utils.database import get_connection
from utils.exceptions import ForbiddenError, RecordNotFoundError, SequenceNotFoundError


def _summary(row) -> dict:
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "title": row["title"],
        "created_at": row["created_at"],
        "total_mutations": row["total_mutations"],
        "overall_classification": row["overall_classification"],
        "reference_sequence_id": row["reference_sequence_id"],
        "sample_sequence_id": row["sample_sequence_id"],
    }


def can_access(record_owner_id: str, user: dict) -> bool:
    return user["role"] == "admin" or record_owner_id == user["id"]


def _authorize(row, user: dict):
    """404 if the row is missing, 403 if it belongs to someone else (unless admin)."""
    if row is None:
        raise RecordNotFoundError("Record not found")
    if not can_access(row["owner_id"], user):
        raise ForbiddenError("You do not have permission to access this record")
    return row


def create_record(owner_id: str, title: str, report: dict,
                  reference_sequence_id: str | None = None,
                  sample_sequence_id: str | None = None) -> dict:
    """Save a report and all its mutations in ONE transaction (both or neither)."""
    record_id = str(uuid4())
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary = report["summary"]

    row = {
        "id": record_id,
        "owner_id": owner_id,
        "title": title,
        "total_mutations": summary["total_mutations"],
        "overall_classification": summary["overall_classification"],
        "report_json": json.dumps(report),
        "created_at": created_at,
        "reference_sequence_id": reference_sequence_id,
        "sample_sequence_id": sample_sequence_id,
    }

    try:
        with get_connection(write=True) as conn:
            record_repository.insert(conn, row)
            mutation_store.insert_mutations(conn, record_id, report.get("mutations", []), created_at)
    except sqlite3.IntegrityError as error:
        # The routes already check that linked sequences exist and belong to the
        # user; this covers one deleted in between (foreign key fails).
        if "FOREIGN KEY" in str(error) and (reference_sequence_id or sample_sequence_id):
            raise SequenceNotFoundError("A linked sequence no longer exists") from None
        raise

    return {**_summary(row), "report": report}


def list_records(user: dict) -> list[dict]:
    """A normal user sees only their own records; an admin sees all."""
    owner_id = None if user["role"] == "admin" else user["id"]
    with get_connection() as conn:
        rows = record_repository.list_by_user(conn, owner_id)
    return [_summary(row) for row in rows]


def list_records_for_sequence(sequence_id: str, user: dict) -> list[dict]:
    """Analyses that used this sequence. The caller must already have authorized
    access to the sequence itself; a normal user still only sees their own records."""
    owner_id = None if user["role"] == "admin" else user["id"]
    with get_connection() as conn:
        rows = record_repository.list_by_sequence(conn, sequence_id, owner_id)
    return [_summary(row) for row in rows]


def get_authorized_record(record_id: str, user: dict) -> dict:
    """404 if it doesn't exist, 403 if it belongs to someone else (unless admin)."""
    with get_connection() as conn:
        row = _authorize(record_repository.get_by_id(conn, record_id), user)
    return {**_summary(row), "report": json.loads(row["report_json"])}


def delete_record(record_id: str, user: dict) -> None:
    """Authorize and delete in one transaction; the mutations go with it (cascade)."""
    with get_connection(write=True) as conn:
        _authorize(record_repository.get_by_id(conn, record_id), user)
        if record_repository.delete(conn, record_id) == 0:
            raise RecordNotFoundError("Record not found")
