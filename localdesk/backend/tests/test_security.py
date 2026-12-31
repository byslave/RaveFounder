from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import create_user, login
from app.backup import create_backup, restore_backup, validate_backup
from app.main import app
from app.store import store
from tests.conftest import write_sample_pdf


client = TestClient(app, base_url="http://127.0.0.1")


def _login(username: str, password: str) -> str:
    response = client.post("/auth/login", json={"username": username, "password": password}, headers={"Authorization": ""})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def test_valid_and_invalid_login():
    ok = client.post(
        "/auth/login",
        json={"username": "test.accountant", "password": "TestPassword1"},
        headers={"Authorization": ""},
    )
    assert ok.status_code == 200
    assert "token" in ok.json()
    bad = client.post(
        "/auth/login",
        json={"username": "test.accountant", "password": "wrong-password"},
        headers={"Authorization": ""},
    )
    assert bad.status_code == 401


def test_protected_endpoint_requires_session():
    response = client.get("/documents", headers={"Authorization": ""})
    assert response.status_code == 401


def test_logout_revokes_session():
    token = _login("test.accountant", "TestPassword1")
    logout = client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200
    denied = client.get("/documents", headers={"Authorization": f"Bearer {token}"})
    assert denied.status_code == 401


def test_deactivated_user_cannot_login():
    created = create_user("pasif.kullanici", "TestPassword1", "user")
    from app.auth import set_user_active

    set_user_active(str(created["user_id"]), False)
    response = client.post(
        "/auth/login",
        json={"username": "pasif.kullanici", "password": "TestPassword1"},
        headers={"Authorization": ""},
    )
    assert response.status_code == 401


def test_password_change_revokes_old_session():
    token = _login("test.accountant", "TestPassword1")
    changed = client.post(
        "/auth/password",
        json={"current_password": "TestPassword1", "new_password": "TestPassword2"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert changed.status_code == 200
    denied = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert denied.status_code == 401
    fresh = client.post(
        "/auth/login",
        json={"username": "test.accountant", "password": "TestPassword2"},
        headers={"Authorization": ""},
    )
    assert fresh.status_code == 200


def test_user_cannot_read_another_users_document_or_conversation(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    conversation_id = client.post("/conversations").json()["conversation_id"]

    other = create_user("diger.kullanici", "TestPassword1", "user")
    other_token = _login("diger.kullanici", "TestPassword1")
    headers = {"Authorization": f"Bearer {other_token}"}

    listed = client.get("/documents", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["documents"] == []

    asked = client.post(
        f"/documents/{document_id}/ask",
        json={"question": "KDV oranı nedir?"},
        headers=headers,
    )
    assert asked.status_code == 404

    search = client.post("/ask", json={"question": "2025 yılı genel KDV oranı nedir?"}, headers=headers)
    assert search.status_code == 200
    assert search.json()["sources"] == []

    opened = client.get(f"/conversations/{conversation_id}", headers=headers)
    assert opened.status_code == 404

    deleted = client.delete(f"/documents/{document_id}", headers=headers)
    assert deleted.status_code == 404
    assert store.get(document_id) is not None
    assert other["role"] == "user"


def test_admin_cannot_read_private_document_without_share(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    create_user("ofis.admin", "TestPassword1", "admin")
    admin_token = _login("ofis.admin", "TestPassword1")
    asked = client.post(
        f"/documents/{document_id}/ask",
        json={"question": "KDV oranı nedir?"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert asked.status_code == 404


def test_shared_document_is_visible_to_recipient(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    recipient = create_user("paylasilan.kullanici", "TestPassword1", "user")
    shared = client.post(
        f"/documents/{document_id}/share",
        json={"user_id": recipient["user_id"], "permission": "read"},
    )
    assert shared.status_code == 200
    token = _login("paylasilan.kullanici", "TestPassword1")
    listed = client.get("/documents", headers={"Authorization": f"Bearer {token}"})
    ids = {item["document_id"] for item in listed.json()["documents"]}
    assert document_id in ids


def _conversation_row(conversation_id: str):
    from app.db import get_connection

    return get_connection().execute(
        "SELECT conversation_id, owner_id FROM conversations WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()


def _message_count(conversation_id: str) -> int:
    from app.db import get_connection

    row = get_connection().execute(
        "SELECT COUNT(*) AS count FROM messages WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    return int(row["count"])


def test_owner_can_read_and_delete_own_conversation(monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "Tamam."

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)
    created = client.post("/conversations")
    conversation_id = created.json()["conversation_id"]
    client.post("/chat", json={"message": "Sahip mesaji"})
    opened = client.get(f"/conversations/{conversation_id}")
    assert opened.status_code == 200
    assert any(item["content"] == "Sahip mesaji" for item in opened.json()["messages"])
    deleted = client.delete(f"/conversations/{conversation_id}")
    assert deleted.status_code == 200
    assert _conversation_row(conversation_id) is None


def test_other_user_cannot_read_or_delete_foreign_conversation(monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "Tamam."

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)
    conversation_id = client.post("/conversations").json()["conversation_id"]
    client.post("/chat", json={"message": "Gizli mesaj"})
    before = _message_count(conversation_id)
    assert before >= 1

    create_user("sohbet.b", "TestPassword1", "user")
    token_b = _login("sohbet.b", "TestPassword1")
    headers = {"Authorization": f"Bearer {token_b}"}

    opened = client.get(f"/conversations/{conversation_id}", headers=headers)
    assert opened.status_code == 404
    assert opened.json()["detail"] == "Sohbet bulunamadı."

    deleted = client.delete(f"/conversations/{conversation_id}", headers=headers)
    assert deleted.status_code == 404
    assert deleted.json()["detail"] == "Sohbet bulunamadı."
    assert _conversation_row(conversation_id) is not None
    assert _message_count(conversation_id) == before


def test_ownerless_conversation_is_hidden_from_normal_users():
    from app.db import get_connection, utc_now
    import uuid

    conversation_id = uuid.uuid4().hex
    now = utc_now()
    connection = get_connection()
    connection.execute(
        """
        INSERT INTO conversations(conversation_id, title, created_at, updated_at, owner_id)
        VALUES (?, ?, ?, ?, NULL)
        """,
        (conversation_id, "Sahipsiz", now, now),
    )
    connection.execute(
        """
        INSERT INTO messages(message_id, conversation_id, role, content, created_at)
        VALUES (?, ?, 'user', 'eski kayit', ?)
        """,
        (uuid.uuid4().hex, conversation_id, now),
    )
    connection.commit()

    opened = client.get(f"/conversations/{conversation_id}")
    assert opened.status_code == 404
    deleted = client.delete(f"/conversations/{conversation_id}")
    assert deleted.status_code == 404
    assert _conversation_row(conversation_id) is not None
    assert _message_count(conversation_id) == 1
    listed = client.get("/conversations").json()["conversations"]
    assert all(item["conversation_id"] != conversation_id for item in listed)


def test_missing_conversation_returns_not_found():
    missing = "a" * 32
    opened = client.get(f"/conversations/{missing}")
    deleted = client.delete(f"/conversations/{missing}")
    assert opened.status_code == 404
    assert deleted.status_code == 404
    assert opened.json()["detail"] == "Sohbet bulunamadı."
    assert deleted.json()["detail"] == "Sohbet bulunamadı."


def test_non_admin_cannot_open_audit_or_users():
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/audit").status_code == 403


def _admin_headers() -> dict[str, str]:
    create_user("ofis.admin.reset", "TestPassword1", "admin")
    token = _login("ofis.admin.reset", "TestPassword1")
    return {"Authorization": f"Bearer {token}"}


def test_admin_can_reset_password_with_json_body():
    target = create_user("sifre.hedef", "TestPassword1", "user")
    headers = _admin_headers()
    response = client.post(
        f"/admin/users/{target['user_id']}/password",
        json={"password": "ResetPassword9"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json() == {"status": "reset"}
    assert "password=" not in str(response.request.url)
    login_new = client.post(
        "/auth/login",
        json={"username": "sifre.hedef", "password": "ResetPassword9"},
        headers={"Authorization": ""},
    )
    assert login_new.status_code == 200


def test_non_admin_cannot_reset_password():
    target = create_user("sifre.hedef2", "TestPassword1", "user")
    response = client.post(
        f"/admin/users/{target['user_id']}/password",
        json={"password": "ResetPassword9"},
    )
    assert response.status_code == 403
    still_old = client.post(
        "/auth/login",
        json={"username": "sifre.hedef2", "password": "TestPassword1"},
        headers={"Authorization": ""},
    )
    assert still_old.status_code == 200


def test_password_reset_rejects_query_parameter():
    target = create_user("sifre.hedef3", "TestPassword1", "user")
    headers = _admin_headers()
    query_only = client.post(
        f"/admin/users/{target['user_id']}/password",
        params={"password": "QueryPassword9"},
        headers=headers,
    )
    assert query_only.status_code == 422
    still_old = client.post(
        "/auth/login",
        json={"username": "sifre.hedef3", "password": "TestPassword1"},
        headers={"Authorization": ""},
    )
    query_login = client.post(
        "/auth/login",
        json={"username": "sifre.hedef3", "password": "QueryPassword9"},
        headers={"Authorization": ""},
    )
    assert still_old.status_code == 200
    assert query_login.status_code == 401

    mixed = client.post(
        f"/admin/users/{target['user_id']}/password",
        params={"password": "QueryPassword9"},
        json={"password": "ResetPassword9"},
        headers=headers,
    )
    assert mixed.status_code == 422
    assert "QueryPassword9" not in mixed.text
    assert "ResetPassword9" not in mixed.text
    still_old_after_mixed = client.post(
        "/auth/login",
        json={"username": "sifre.hedef3", "password": "TestPassword1"},
        headers={"Authorization": ""},
    )
    query_after_mixed = client.post(
        "/auth/login",
        json={"username": "sifre.hedef3", "password": "QueryPassword9"},
        headers={"Authorization": ""},
    )
    body_after_mixed = client.post(
        "/auth/login",
        json={"username": "sifre.hedef3", "password": "ResetPassword9"},
        headers={"Authorization": ""},
    )
    assert still_old_after_mixed.status_code == 200
    assert query_after_mixed.status_code == 401
    assert body_after_mixed.status_code == 401


def test_password_reset_rejects_missing_or_empty_body():
    target = create_user("sifre.hedef4", "TestPassword1", "user")
    headers = _admin_headers()
    missing = client.post(f"/admin/users/{target['user_id']}/password", headers=headers)
    empty = client.post(
        f"/admin/users/{target['user_id']}/password",
        json={"password": ""},
        headers=headers,
    )
    short = client.post(
        f"/admin/users/{target['user_id']}/password",
        json={"password": "kisa"},
        headers=headers,
    )
    assert missing.status_code == 422
    assert empty.status_code == 422
    assert short.status_code == 422
    assert "kisa" not in short.text
    still_old = client.post(
        "/auth/login",
        json={"username": "sifre.hedef4", "password": "TestPassword1"},
        headers={"Authorization": ""},
    )
    assert still_old.status_code == 200


def test_password_reset_stores_argon2id_and_revokes_sessions(caplog):
    import logging

    from app.auth import verify_password
    from app.db import get_connection

    target = create_user("sifre.hedef5", "TestPassword1", "user")
    old_token = _login("sifre.hedef5", "TestPassword1")
    headers = _admin_headers()
    with caplog.at_level(logging.DEBUG):
        response = client.post(
            f"/admin/users/{target['user_id']}/password",
            json={"password": "ResetPassword9"},
            headers=headers,
        )
    assert response.status_code == 200
    row = get_connection().execute(
        "SELECT password_hash FROM users WHERE user_id = ?",
        (target["user_id"],),
    ).fetchone()
    stored = str(row["password_hash"])
    assert stored.startswith("$argon2id$")
    assert "ResetPassword9" not in stored
    assert "TestPassword1" not in stored
    assert verify_password(stored, "ResetPassword9")
    denied = client.get("/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert denied.status_code == 401
    fresh = client.post(
        "/auth/login",
        json={"username": "sifre.hedef5", "password": "ResetPassword9"},
        headers={"Authorization": ""},
    )
    assert fresh.status_code == 200
    assert "ResetPassword9" not in caplog.text
    audit = client.get("/admin/audit", headers=headers)
    assert audit.status_code == 200
    assert "ResetPassword9" not in audit.text
    events = [item for item in audit.json()["events"] if item["event_type"] == "password_reset"]
    assert events
    assert all("ResetPassword9" not in str(item) for item in events)


def test_password_reset_unknown_user_returns_not_found():
    headers = _admin_headers()
    missing = client.post(
        f"/admin/users/{'a' * 32}/password",
        json={"password": "ResetPassword9"},
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Kullanıcı bulunamadı."
    assert "ResetPassword9" not in missing.text


def test_backup_and_restore_round_trip(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    backup = create_backup()
    assert validate_backup(Path(backup["path"]))["ok"] is True
    store.delete(document_id)
    assert store.get(document_id) is None
    restore_backup(Path(backup["path"]))
    assert store.get(document_id) is not None


def test_concurrent_conversation_writes_do_not_corrupt_history(monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "Tamam."

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)

    def send(index: int) -> int:
        response = client.post("/chat", json={"message": f"Mesaj {index}"})
        return response.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(send, range(8)))
    assert statuses == [200] * 8
    conversations = client.get("/conversations").json()
    opened = client.get(f"/conversations/{conversations['active_conversation_id']}")
    user_messages = [item for item in opened.json()["messages"] if item["role"] == "user"]
    assert len(user_messages) == 8
    assert len({item["content"] for item in user_messages}) == 8


def test_health_and_ready_are_public():
    assert client.get("/health", headers={"Authorization": ""}).status_code == 200
    ready = client.get("/ready", headers={"Authorization": ""})
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"
