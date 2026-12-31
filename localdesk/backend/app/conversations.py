from __future__ import annotations

import threading
import uuid

from app.db import get_connection, initialize_database, transaction, utc_now

_ACTIVE_LOCK = threading.Lock()


def _owner_id() -> str | None:
    from app.auth import current_user

    user = current_user()
    return str(user["user_id"]) if user else None


def list_conversations() -> list[dict[str, object]]:
    initialize_database()
    owner_id = _owner_id()
    if not owner_id:
        return []
    rows = get_connection().execute(
        """
        SELECT conversation_id, title, created_at, updated_at
        FROM conversations
        WHERE owner_id = ?
        ORDER BY updated_at DESC
        """,
        (owner_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def create_conversation(title: str = "Yeni sohbet") -> dict[str, object]:
    initialize_database()
    conversation_id = uuid.uuid4().hex
    now = utc_now()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO conversations(conversation_id, title, created_at, updated_at, owner_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversation_id, title, now, now, _owner_id()),
        )
        connection.execute(
            "INSERT OR REPLACE INTO app_state(key, value) VALUES (?, ?)",
            (_active_key(), conversation_id),
        )
    return get_conversation(conversation_id) or {
        "conversation_id": conversation_id,
        "title": title,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }


def get_conversation(conversation_id: str) -> dict[str, object] | None:
    initialize_database()
    row = get_connection().execute(
        "SELECT conversation_id, title, created_at, updated_at, owner_id FROM conversations WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    if row is None:
        return None
    owner_id = _owner_id()
    if not owner_id or not row["owner_id"] or str(row["owner_id"]) != owner_id:
        return None
    messages = []
    message_rows = get_connection().execute(
        """
        SELECT message_id, role, content, created_at
        FROM messages
        WHERE conversation_id = ?
        ORDER BY created_at ASC, rowid ASC
        """,
        (conversation_id,),
    ).fetchall()
    for message in message_rows:
        sources = get_connection().execute(
            """
            SELECT document_id, filename, page, excerpt
            FROM message_sources
            WHERE message_id = ?
            ORDER BY source_id
            """,
            (message["message_id"],),
        ).fetchall()
        messages.append(
            {
                "message_id": message["message_id"],
                "role": message["role"],
                "content": message["content"],
                "created_at": message["created_at"],
                "sources": [dict(source) for source in sources],
            }
        )
    payload = dict(row)
    payload["messages"] = messages
    return payload


def delete_conversation(conversation_id: str) -> bool:
    initialize_database()
    owner_id = _owner_id()
    if not owner_id:
        return False
    with transaction() as connection:
        cursor = connection.execute(
            "DELETE FROM conversations WHERE conversation_id = ? AND owner_id = ?",
            (conversation_id, owner_id),
        )
        if cursor.rowcount != 1:
            return False
        active = connection.execute(
            "SELECT value FROM app_state WHERE key = ?",
            (_active_key(),),
        ).fetchone()
        if active and active["value"] == conversation_id:
            connection.execute("DELETE FROM app_state WHERE key = ?", (_active_key(),))
    return True


def active_conversation_id() -> str:
    initialize_database()
    with _ACTIVE_LOCK:
        row = get_connection().execute(
            "SELECT value FROM app_state WHERE key = ?",
            (_active_key(),),
        ).fetchone()
        if row and get_conversation(str(row["value"])):
            return str(row["value"])
        created = create_conversation()
        return str(created["conversation_id"])


def set_active_conversation(conversation_id: str) -> dict[str, object] | None:
    conversation = get_conversation(conversation_id)
    if conversation is None:
        return None
    with transaction() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO app_state(key, value) VALUES (?, ?)",
            (_active_key(), conversation_id),
        )
    return conversation


def append_message(
    role: str,
    content: str,
    sources: list[dict[str, object]] | None = None,
    conversation_id: str | None = None,
) -> None:
    initialize_database()
    target = conversation_id or active_conversation_id()
    if get_conversation(target) is None:
        return
    message_id = uuid.uuid4().hex
    now = utc_now()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO messages(message_id, conversation_id, role, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (message_id, target, role, content, now),
        )
        for source in sources or []:
            connection.execute(
                """
                INSERT INTO message_sources(message_id, document_id, filename, page, excerpt)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    source.get("document_id"),
                    source.get("filename"),
                    source.get("page"),
                    source.get("excerpt"),
                ),
            )
        title = content.strip().splitlines()[0][:80] if role == "user" else None
        if title:
            connection.execute(
                """
                UPDATE conversations
                SET title = CASE WHEN title = 'Yeni sohbet' THEN ? ELSE title END,
                    updated_at = ?
                WHERE conversation_id = ?
                """,
                (title, now, target),
            )
        else:
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
                (now, target),
            )


def _active_key() -> str:
    owner_id = _owner_id()
    return f"active_conversation_id:{owner_id}" if owner_id else "active_conversation_id"


def recent_history(limit: int) -> list[dict[str, str]]:
    conversation = get_conversation(active_conversation_id())
    if conversation is None:
        return []
    messages = conversation["messages"]
    trimmed = messages[-limit:]
    return [{"role": str(item["role"]), "content": str(item["content"])} for item in trimmed]
