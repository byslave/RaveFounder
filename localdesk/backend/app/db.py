from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading

from app.config import data_dir, database_path, documents_dir


SCHEMA_VERSION = 2
_LOCK = threading.RLock()
_CONNECTION: sqlite3.Connection | None = None


class LockedConnection:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def execute(self, *args, **kwargs):
        with _LOCK:
            cursor = self._connection.execute(*args, **kwargs)
            rows = cursor.fetchall()
            return _LockedCursor(rows, cursor.lastrowid, cursor.rowcount)

    def executescript(self, script: str):
        with _LOCK:
            return self._connection.executescript(script)

    def commit(self) -> None:
        with _LOCK:
            self._connection.commit()

    def rollback(self) -> None:
        with _LOCK:
            self._connection.rollback()

    def backup(self, destination: sqlite3.Connection) -> None:
        with _LOCK:
            self._connection.backup(destination)

    def close(self) -> None:
        with _LOCK:
            self._connection.close()


class _LockedCursor:
    def __init__(self, rows, lastrowid, rowcount) -> None:
        self._rows = rows
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE IF NOT EXISTS documents (
        document_id TEXT PRIMARY KEY,
        filename TEXT NOT NULL,
        stored_path TEXT NOT NULL,
        sha256 TEXT NOT NULL UNIQUE,
        file_size INTEGER NOT NULL,
        file_format TEXT NOT NULL,
        status TEXT NOT NULL,
        error_message TEXT,
        page_count INTEGER NOT NULL DEFAULT 0,
        empty_pages TEXT NOT NULL DEFAULT '[]',
        ocr_pages TEXT NOT NULL DEFAULT '[]',
        ocr_confidence TEXT NOT NULL DEFAULT '{}',
        ocr_status TEXT NOT NULL DEFAULT 'not_needed',
        truncated INTEGER NOT NULL DEFAULT 0,
        extracted_chars INTEGER NOT NULL DEFAULT 0,
        uploaded_at TEXT NOT NULL,
        processed_at TEXT,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS pages (
        document_id TEXT NOT NULL,
        page INTEGER NOT NULL,
        text TEXT NOT NULL,
        empty INTEGER NOT NULL,
        source TEXT NOT NULL,
        ocr_confidence REAL,
        PRIMARY KEY (document_id, page),
        FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS chunks (
        chunk_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL,
        filename TEXT NOT NULL,
        page INTEGER NOT NULL,
        chunk_index INTEGER NOT NULL,
        text TEXT NOT NULL,
        FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS embeddings (
        chunk_id TEXT PRIMARY KEY,
        model TEXT NOT NULL,
        dims INTEGER NOT NULL,
        vector_json TEXT NOT NULL,
        FOREIGN KEY (chunk_id) REFERENCES chunks(chunk_id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS conversations (
        conversation_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS messages (
        message_id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS message_sources (
        source_id INTEGER PRIMARY KEY AUTOINCREMENT,
        message_id TEXT NOT NULL,
        document_id TEXT,
        filename TEXT,
        page INTEGER,
        excerpt TEXT,
        FOREIGN KEY (message_id) REFERENCES messages(message_id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS app_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
    CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id);
    """,
    2: """
    CREATE TABLE IF NOT EXISTS users (
        user_id TEXT PRIMARY KEY,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        failed_logins INTEGER NOT NULL DEFAULT 0,
        locked_until TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        token_hash TEXT NOT NULL UNIQUE,
        expires_at TEXT NOT NULL,
        revoked INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS audit_events (
        event_id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        user_id TEXT,
        event_type TEXT NOT NULL,
        resource_id TEXT,
        outcome TEXT NOT NULL,
        correlation_id TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS document_permissions (
        document_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        permission TEXT NOT NULL,
        PRIMARY KEY (document_id, user_id),
        FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
    );
    ALTER TABLE documents ADD COLUMN owner_id TEXT;
    ALTER TABLE documents ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private';
    ALTER TABLE conversations ADD COLUMN owner_id TEXT;
    CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_hash);
    CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at);
    """
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def initialize_database() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    documents_dir().mkdir(parents=True, exist_ok=True)
    connection = get_connection()
    _apply_migrations(connection)


def get_connection() -> LockedConnection:
    global _CONNECTION
    with _LOCK:
        if _CONNECTION is None:
            _CONNECTION = _open_database()
        return LockedConnection(_CONNECTION)


def reset_connection() -> None:
    global _CONNECTION
    with _LOCK:
        if _CONNECTION is not None:
            _CONNECTION.close()
            _CONNECTION = None


@contextmanager
def transaction():
    connection = get_connection()
    with _LOCK:
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise


def _open_database() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection: sqlite3.Connection | None = None
    try:
        connection = _connect(path)
        _ensure_healthy(connection)
        return connection
    except sqlite3.DatabaseError:
        if connection is not None:
            connection.close()
        _quarantine_database(path)
        connection = _connect(path)
        _ensure_healthy(connection)
        return connection


def _connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def _ensure_healthy(connection: sqlite3.Connection) -> None:
    row = connection.execute("PRAGMA integrity_check").fetchone()
    if row is None or str(row[0]).lower() != "ok":
        raise sqlite3.DatabaseError("integrity check failed")


def _quarantine_database(path: Path) -> None:
    reset_connection()
    if not path.exists():
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path.replace(path.with_name(f"{path.name}.corrupt-{stamp}"))
    for suffix in ("-wal", "-shm"):
        extra = Path(str(path) + suffix)
        if extra.exists():
            extra.replace(extra.with_name(f"{extra.name}.corrupt-{stamp}"))


def _apply_migrations(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    current = connection.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]
    for version in range(int(current) + 1, SCHEMA_VERSION + 1):
        connection.executescript(MIGRATIONS[version])
        connection.execute(
            "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
            (version, utc_now()),
        )
    connection.commit()
