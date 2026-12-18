"""Mutation storage (service level). SQL lives in repositories/mutation_repository."""

from repositories import mutation_repository
from utils.database import get_connection


def _row(row) -> dict:
    return {
        "id": row["id"],
        "record_id": row["record_id"],
        "mutation_no": row["mutation_no"],
        "type": row["type"],
        "category": row["category"],
        "subtype": row["subtype"],
        "position": row["position"],
        "original": row["original"],
        "mutated": row["mutated"],
        "created_at": row["created_at"],
    }


def insert_mutations(conn, record_id: str, mutations: list[dict], created_at: str) -> int:
    """Insert all mutations of one report using the CALLER'S connection.

    Using the same connection means the record and its mutations are saved in
    one transaction: either both are stored or neither is.
    """
    return mutation_repository.insert_many(conn, record_id, mutations, created_at)


def list_mutations(record_id: str, mutation_type: str | None = None,
                   limit: int = 100, offset: int = 0) -> tuple[int, list[dict]]:
    """Return (total matching, one page of mutations) ordered by position."""
    with get_connection() as conn:
        total, rows = mutation_repository.list_by_record(
            conn, record_id, mutation_type, limit, offset
        )
    return total, [_row(row) for row in rows]


def get_mutation(record_id: str, mutation_id: str) -> dict | None:
    """One mutation of one record, or None if it doesn't exist."""
    with get_connection() as conn:
        row = mutation_repository.get(conn, record_id, mutation_id)
    return _row(row) if row else None
