"""SQL for the `records` table (one row = one saved analysis)."""


def insert(conn, row: dict) -> None:
    conn.execute(
        "INSERT INTO records (id, owner_id, title, total_mutations, "
        "overall_classification, report_json, created_at, "
        "reference_sequence_id, sample_sequence_id) "
        "VALUES (:id, :owner_id, :title, :total_mutations, "
        ":overall_classification, :report_json, :created_at, "
        ":reference_sequence_id, :sample_sequence_id)",
        row,
    )


def get_by_id(conn, record_id: str):
    return conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()


def list_by_user(conn, owner_id: str | None = None):
    """Query by USER: owner_id=None means every user (admin view). Newest first."""
    if owner_id is None:
        return conn.execute("SELECT * FROM records ORDER BY created_at DESC, id").fetchall()
    return conn.execute(
        "SELECT * FROM records WHERE owner_id = ? ORDER BY created_at DESC, id",
        (owner_id,),
    ).fetchall()


def list_by_sequence(conn, sequence_id: str, owner_id: str | None = None):
    """Query by SEQUENCE: analyses that used this sequence as reference or sample."""
    sql = (
        "SELECT * FROM records "
        "WHERE (reference_sequence_id = ? OR sample_sequence_id = ?)"
    )
    params: list = [sequence_id, sequence_id]
    if owner_id is not None:
        sql += " AND owner_id = ?"
        params.append(owner_id)
    return conn.execute(sql + " ORDER BY created_at DESC, id", params).fetchall()


def delete(conn, record_id: str) -> int:
    """Returns the number of rows deleted (0 = no such record). Mutations cascade."""
    return conn.execute("DELETE FROM records WHERE id = ?", (record_id,)).rowcount
