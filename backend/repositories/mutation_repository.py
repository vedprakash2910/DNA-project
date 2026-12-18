"""SQL for the `mutations` table."""

from uuid import uuid4


def insert_many(conn, record_id: str, mutations: list[dict], created_at: str) -> int:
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


def list_by_record(conn, record_id: str, mutation_type: str | None = None,
                   limit: int = 100, offset: int = 0):
    """Query by ANALYSIS (record): (total matching, one page ordered by position)."""
    where = "WHERE record_id = ?"
    params: list = [record_id]
    if mutation_type:
        where += " AND type = ?"
        params.append(mutation_type)

    total = conn.execute(f"SELECT COUNT(*) FROM mutations {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM mutations {where} ORDER BY position, mutation_no LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return total, rows


def get(conn, record_id: str, mutation_id: str):
    return conn.execute(
        "SELECT * FROM mutations WHERE id = ? AND record_id = ?",
        (mutation_id, record_id),
    ).fetchone()
