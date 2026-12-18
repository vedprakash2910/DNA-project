"""SQL for the `sequences` table."""


def insert(conn, row: dict) -> None:
    """Raises sqlite3.IntegrityError on a duplicate or a CHECK violation."""
    conn.execute(
        "INSERT INTO sequences (id, owner_id, name, kind, sequence, length, "
        "gc_content, checksum, created_at) "
        "VALUES (:id, :owner_id, :name, :kind, :sequence, :length, "
        ":gc_content, :checksum, :created_at)",
        row,
    )


def get_by_id(conn, sequence_id: str):
    return conn.execute("SELECT * FROM sequences WHERE id = ?", (sequence_id,)).fetchone()


def find_duplicate(conn, owner_id: str, kind: str, checksum: str):
    return conn.execute(
        "SELECT id, name FROM sequences WHERE owner_id = ? AND kind = ? AND checksum = ?",
        (owner_id, kind, checksum),
    ).fetchone()


def list_page(conn, owner_id: str | None = None, kind: str | None = None,
              limit: int = 50, offset: int = 0):
    """Query by USER: owner_id=None means every user (admin view).

    Returns (total matching, one page of rows), newest first.
    """
    where, params = [], []
    if owner_id is not None:
        where.append("owner_id = ?")
        params.append(owner_id)
    if kind is not None:
        where.append("kind = ?")
        params.append(kind)
    clause = f"WHERE {' AND '.join(where)}" if where else ""  # clause holds only constants

    total = conn.execute(f"SELECT COUNT(*) FROM sequences {clause}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM sequences {clause} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return total, rows


def update_name(conn, sequence_id: str, name: str) -> int:
    """Returns the number of rows changed (0 = no such sequence)."""
    return conn.execute(
        "UPDATE sequences SET name = ? WHERE id = ?", (name, sequence_id)
    ).rowcount


def delete(conn, sequence_id: str) -> int:
    """Returns the number of rows deleted (0 = no such sequence)."""
    return conn.execute("DELETE FROM sequences WHERE id = ?", (sequence_id,)).rowcount
