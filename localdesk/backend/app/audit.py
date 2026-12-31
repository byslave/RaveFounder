from __future__ import annotations

import uuid

from app.db import get_connection, initialize_database, transaction, utc_now


def write_audit(
    event_type: str,
    user_id: str | None,
    outcome: str,
    resource_id: str | None,
) -> None:
    initialize_database()
    from app.auth import correlation_id_var

    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO audit_events(event_id, created_at, user_id, event_type, resource_id, outcome, correlation_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex,
                utc_now(),
                user_id,
                event_type,
                resource_id,
                outcome,
                correlation_id_var.get() or uuid.uuid4().hex,
            ),
        )


def list_audit_events(limit: int = 200) -> list[dict[str, object]]:
    initialize_database()
    rows = get_connection().execute(
        """
        SELECT event_id, created_at, user_id, event_type, resource_id, outcome, correlation_id
        FROM audit_events
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]
