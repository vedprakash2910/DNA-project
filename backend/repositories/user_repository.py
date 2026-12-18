"""SQL for the `users` table."""


def insert(conn, user_id: str, email: str, password_hash: str, created_at: str) -> None:
    """Raises sqlite3.IntegrityError if the email is already registered."""
    conn.execute(
        "INSERT INTO users (id, email, password_hash, role, created_at) "
        "VALUES (?, ?, ?, 'user', ?)",
        (user_id, email, password_hash, created_at),
    )


def get_by_email(conn, email: str):
    return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_by_id(conn, user_id: str):
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
