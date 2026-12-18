import os
import secrets
from urllib.parse import unquote

APP_VERSION = "1.1.0"


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _list_env(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name)
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


MAX_FILE_SIZE = _int_env("MAX_FILE_SIZE_BYTES", 5 * 1024 * 1024)  # 5 MB

MAX_SEQUENCE_LENGTH = _int_env("MAX_SEQUENCE_LENGTH", 1_000_000)

ALLOWED_ORIGINS = _list_env(
    "ALLOWED_ORIGINS",
    ["http://localhost:5173", "http://127.0.0.1:5173"],
)

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
# Secret used to SIGN tokens. Set JWT_SECRET in the environment (>= 32 random
# characters). If it is missing we make a random one at start-up: fine for
# local development, but every restart (or extra worker) then invalidates
# all tokens, so main.py logs a warning.
_jwt_secret = os.environ.get("JWT_SECRET")
JWT_SECRET_IS_EPHEMERAL = not _jwt_secret
JWT_SECRET = _jwt_secret or secrets.token_urlsafe(48)
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = _int_env("ACCESS_TOKEN_EXPIRE_MINUTES", 30)

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

# --------------------------------------------------------------------------
# Database (SQLite)
# --------------------------------------------------------------------------
# Where the SQLite file lives. Choose ONE of these environment variables:
#   DATABASE_URL   sqlite:///data/app.db        (relative to the backend folder)
#                  sqlite:////var/lib/dna/app.db (absolute path: 4 slashes)
#   DATABASE_PATH  plain file path (kept for backward compatibility)
# DATABASE_URL wins if both are set. With neither, backend/data/app.db is used.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATABASE_PATH = os.path.join(BASE_DIR, "data", "app.db")


def database_path_from_url(url: str) -> str:
    """Turn 'sqlite:///some/file.db' into a file path. Fails fast on bad values."""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise ValueError(
            "DATABASE_URL must look like sqlite:///data/app.db "
            "(only SQLite is supported)"
        )
    path = unquote(url[len(prefix):])
    if not path or path == ":memory:":
        # ':memory:' would give every connection its own empty database.
        raise ValueError("DATABASE_URL must point to a file, not an in-memory database")
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, path)


def _resolve_database_path() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return database_path_from_url(url)
    return os.environ.get("DATABASE_PATH") or DEFAULT_DATABASE_PATH


DATABASE_PATH = _resolve_database_path()

# Seconds a connection waits for another writer before raising "database is locked".
DATABASE_TIMEOUT = _int_env("DATABASE_TIMEOUT", 10)


# --------------------------------------------------------------------------
# NCBI Configuration
# --------------------------------------------------------------------------

NCBI_EMAIL = os.environ.get("NCBI_EMAIL", "")
NCBI_API_KEY = os.environ.get("NCBI_API_KEY", "")

NCBI_TIMEOUT = _int_env("NCBI_TIMEOUT", 20)
NCBI_MAX_RETRIES = _int_env("NCBI_MAX_RETRIES", 3)

NCBI_CACHE_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "data",
    "ncbi_cache",
)

NCBI_CACHE_TTL = _int_env("NCBI_CACHE_TTL", 30 * 24 * 60 * 60)
