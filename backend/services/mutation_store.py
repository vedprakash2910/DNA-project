from uuid import uuid4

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
    rows = [
        (
            str(uuid4()), record_id, str(m.get("id") or f"M{number}"),
            m["type"], m.get("category"), m.get("subtype"),
            int(m["position"]), str(m["original"]), str(m["mutated"]),
            created_at,
        )
        for number, m in enumerate(mutations, start=1)
    ]
    conn.executemany(
        "INSERT INTO mutations (id, record_id, mutation_no, type, category, subtype, "
        "position, original, mutated, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    return len(rows)


def list_mutations(record_id: str, mutation_type: str | None = None,
                   limit: int = 100, offset: int = 0) -> tuple[int, list[dict]]:
    """Return (total matching, one page of mutations) ordered by position."""
    where = "WHERE record_id = ?"
    params: list = [record_id]
    if mutation_type:
        where += " AND type = ?"
        params.append(mutation_type)

    with get_connection() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM mutations {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM mutations {where} ORDER BY position, mutation_no LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    return total, [_row(row) for row in rows]


def get_mutation(record_id: str, mutation_id: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM mutations WHERE id = ? AND record_id = ?",
            (mutation_id, record_id),
        ).fetchone()
    return _row(row) if row else None