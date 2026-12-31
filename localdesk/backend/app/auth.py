from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Header, HTTPException, Request

from app.audit import write_audit
from app.db import get_connection, initialize_database, transaction, utc_now


HASHER = PasswordHasher()
SESSION_HOURS = 8
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
current_user_var: ContextVar[dict[str, object] | None] = ContextVar("current_user", default=None)
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")


def hash_password(password: str) -> str:
    return HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return HASHER.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def bootstrap_admin() -> None:
    initialize_database()
    row = get_connection().execute("SELECT COUNT(*) AS count FROM users").fetchone()
    if int(row["count"]) > 0:
        return
    import os

    password = os.environ.get("LOCALDESK_BOOTSTRAP_PASSWORD", "").strip()
    username = os.environ.get("LOCALDESK_BOOTSTRAP_USER", "admin").strip() or "admin"
    if not password:
        return
    create_user(username, password, "admin")


def create_user(username: str, password: str, role: str) -> dict[str, object]:
    if role not in {"admin", "accountant", "user"}:
        raise ValueError("Geçersiz rol.")
    if len(password) < 10:
        raise ValueError("Parola en az 10 karakter olmalıdır.")
    initialize_database()
    user_id = uuid.uuid4().hex
    now = utc_now()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO users(user_id, username, password_hash, role, active, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, username.strip(), hash_password(password), role, now, now),
        )
    write_audit("user_created", user_id, "success", user_id)
    return public_user(get_user(user_id))


def get_user(user_id: str) -> dict[str, object] | None:
    initialize_database()
    row = get_connection().execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_user_by_username(username: str) -> dict[str, object] | None:
    initialize_database()
    row = get_connection().execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
    return dict(row) if row else None


def public_user(user: dict[str, object] | None) -> dict[str, object]:
    if not user:
        return {}
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "role": user["role"],
        "active": bool(user["active"]),
    }


def list_users() -> list[dict[str, object]]:
    initialize_database()
    rows = get_connection().execute(
        "SELECT user_id, username, role, active, created_at, updated_at FROM users ORDER BY username"
    ).fetchall()
    return [dict(row) | {"active": bool(row["active"])} for row in rows]


def set_user_active(user_id: str, active: bool) -> None:
    with transaction() as connection:
        connection.execute(
            "UPDATE users SET active = ?, updated_at = ? WHERE user_id = ?",
            (int(active), utc_now(), user_id),
        )
        if not active:
            connection.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (user_id,))
    write_audit("user_deactivated" if not active else "user_activated", user_id, "success", user_id)


def set_user_role(user_id: str, role: str) -> None:
    if role not in {"admin", "accountant", "user"}:
        raise ValueError("Geçersiz rol.")
    with transaction() as connection:
        connection.execute(
            "UPDATE users SET role = ?, updated_at = ? WHERE user_id = ?",
            (role, utc_now(), user_id),
        )
    write_audit("role_changed", user_id, "success", user_id)


def reset_password(user_id: str, password: str) -> None:
    if len(password) < 10:
        raise ValueError("Parola en az 10 karakter olmalıdır.")
    with transaction() as connection:
        connection.execute(
            "UPDATE users SET password_hash = ?, failed_logins = 0, locked_until = NULL, updated_at = ? WHERE user_id = ?",
            (hash_password(password), utc_now(), user_id),
        )
        connection.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (user_id,))
    write_audit("password_reset", user_id, "success", user_id)


def change_password(user_id: str, current_password: str, new_password: str) -> None:
    user = get_user(user_id)
    if not user or not verify_password(str(user["password_hash"]), current_password):
        raise ValueError("Mevcut parola doğrulanamadı.")
    reset_password(user_id, new_password)


def login(username: str, password: str) -> dict[str, object]:
    user = get_user_by_username(username)
    if user and user.get("locked_until") and str(user["locked_until"]) > utc_now():
        write_audit("login_failure", str(user["user_id"]), "locked", str(user["user_id"]))
        raise HTTPException(status_code=423, detail="Hesap geçici olarak kilitlendi.")
    if not user or not user["active"] or not verify_password(str(user["password_hash"]), password):
        if user:
            _register_failure(user)
        write_audit("login_failure", str(user["user_id"]) if user else None, "failure", username)
        raise HTTPException(status_code=401, detail="Kullanıcı adı veya parola hatalı.")
    token = secrets.token_urlsafe(32)
    session_id = uuid.uuid4().hex
    expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).replace(microsecond=0).isoformat()
    with transaction() as connection:
        connection.execute(
            "UPDATE users SET failed_logins = 0, locked_until = NULL, updated_at = ? WHERE user_id = ?",
            (utc_now(), user["user_id"]),
        )
        connection.execute(
            """
            INSERT INTO sessions(session_id, user_id, token_hash, expires_at, revoked, created_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (session_id, user["user_id"], hash_token(token), expires, utc_now()),
        )
    write_audit("login_success", str(user["user_id"]), "success", session_id)
    return {"token": token, "expires_at": expires, "user": public_user(user)}


def logout(token: str) -> None:
    session = session_for_token(token)
    if not session:
        return
    with transaction() as connection:
        connection.execute("UPDATE sessions SET revoked = 1 WHERE session_id = ?", (session["session_id"],))
    write_audit("logout", str(session["user_id"]), "success", str(session["session_id"]))


def session_for_token(token: str) -> dict[str, object] | None:
    initialize_database()
    row = get_connection().execute(
        "SELECT * FROM sessions WHERE token_hash = ?",
        (hash_token(token),),
    ).fetchone()
    return dict(row) if row else None


def user_from_token(token: str) -> dict[str, object] | None:
    session = session_for_token(token)
    if not session or int(session["revoked"]) or str(session["expires_at"]) <= utc_now():
        return None
    user = get_user(str(session["user_id"]))
    if not user or not user["active"]:
        return None
    return user


def require_user(authorization: str | None = Header(default=None)) -> dict[str, object]:
    if not authorization or not authorization.lower().startswith("bearer "):
        write_audit("unauthorized", None, "failure", None)
        raise HTTPException(status_code=401, detail="Oturum gerekli.")
    user = user_from_token(authorization.split(" ", 1)[1].strip())
    if not user:
        write_audit("unauthorized", None, "failure", None)
        raise HTTPException(status_code=401, detail="Oturum geçersiz veya süresi dolmuş.")
    current_user_var.set(user)
    return user


def require_role(*roles: str):
    def dependency(authorization: str | None = Header(default=None)) -> dict[str, object]:
        user = require_user(authorization)
        if str(user["role"]) not in roles:
            write_audit("unauthorized", str(user["user_id"]), "failure", "role")
            raise HTTPException(status_code=403, detail="Bu işlem için yetkiniz yok.")
        return user

    return dependency


def current_user() -> dict[str, object] | None:
    return current_user_var.get()


def _register_failure(user: dict[str, object]) -> None:
    failures = int(user["failed_logins"]) + 1
    locked_until = None
    if failures >= MAX_FAILED_LOGINS:
        locked_until = (datetime.now(timezone.utc) + timedelta(minutes=LOCK_MINUTES)).replace(microsecond=0).isoformat()
    with transaction() as connection:
        connection.execute(
            "UPDATE users SET failed_logins = ?, locked_until = ?, updated_at = ? WHERE user_id = ?",
            (failures, locked_until, utc_now(), user["user_id"]),
        )


def bind_request_context(request: Request) -> None:
    correlation_id_var.set(request.headers.get("x-correlation-id") or uuid.uuid4().hex)
