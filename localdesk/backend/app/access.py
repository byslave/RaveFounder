from __future__ import annotations

from app.auth import current_user
from app.db import get_connection, initialize_database, transaction
from app.store import DocumentRecord, store


def can_access_document(user: dict[str, object], record: DocumentRecord, permission: str = "read") -> bool:
    if record.owner_id and record.owner_id == user["user_id"]:
        return True
    if record.visibility == "office" and permission == "read":
        return True
    initialize_database()
    row = get_connection().execute(
        """
        SELECT permission FROM document_permissions
        WHERE document_id = ? AND user_id = ?
        """,
        (record.document_id, user["user_id"]),
    ).fetchone()
    if row is None:
        return False
    granted = str(row["permission"])
    if permission == "read":
        return granted in {"read", "write"}
    return granted == "write"


def visible_documents(user: dict[str, object] | None = None) -> list[DocumentRecord]:
    actor = user or current_user()
    records = store.list_all()
    if actor is None:
        return []
    return [record for record in records if can_access_document(actor, record)]


def require_document(document_id: str, permission: str = "read") -> DocumentRecord:
    user = current_user()
    record = store.get(document_id)
    if user is None or record is None or not can_access_document(user, record, permission):
        from app.audit import write_audit

        write_audit("unauthorized", str(user["user_id"]) if user else None, "failure", document_id)
        raise PermissionError("Belge bulunamadı veya erişim yok.")
    return record


def share_document(document_id: str, target_user_id: str, permission: str = "read") -> None:
    if permission not in {"read", "write"}:
        raise ValueError("Geçersiz izin.")
    with transaction() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO document_permissions(document_id, user_id, permission)
            VALUES (?, ?, ?)
            """,
            (document_id, target_user_id, permission),
        )
