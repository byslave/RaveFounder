from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import shutil
import sqlite3

from app.config import data_dir, database_path, documents_dir
from app.db import get_connection, initialize_database


def backup_root() -> Path:
    path = data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def create_backup() -> dict[str, object]:
    initialize_database()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = backup_root() / stamp
    if target.exists():
        raise FileExistsError("Aynı zaman damgalı yedek zaten var.")
    target.mkdir(parents=True)
    db_target = target / "localdesk.sqlite3"
    source = get_connection()
    destination = sqlite3.connect(db_target)
    try:
        source.backup(destination)
    finally:
        destination.close()
    docs_target = target / "documents"
    if documents_dir().exists():
        shutil.copytree(documents_dir(), docs_target)
    manifest = {
        "created_at": stamp,
        "database": "localdesk.sqlite3",
        "documents": "documents",
        "includes_secrets": False,
    }
    (target / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    validation = validate_backup(target)
    if not validation["ok"]:
        shutil.rmtree(target)
        raise RuntimeError("Yedek doğrulanamadı.")
    _enforce_retention()
    return {"path": str(target), "created_at": stamp, "validated": True}


def validate_backup(path: Path) -> dict[str, object]:
    manifest_path = path / "manifest.json"
    db_path = path / "localdesk.sqlite3"
    if not manifest_path.exists() or not db_path.exists():
        return {"ok": False, "reason": "eksik dosya"}
    connection = sqlite3.connect(db_path)
    try:
        row = connection.execute("PRAGMA integrity_check").fetchone()
    finally:
        connection.close()
    return {"ok": bool(row) and str(row[0]).lower() == "ok"}


def restore_backup(path: Path) -> None:
    validation = validate_backup(path)
    if not validation["ok"]:
        raise RuntimeError("Yedek doğrulanamadı.")
    from app.db import reset_connection

    reset_connection()
    shutil.copy2(path / "localdesk.sqlite3", database_path())
    restored_docs = path / "documents"
    if documents_dir().exists():
        shutil.rmtree(documents_dir())
    if restored_docs.exists():
        shutil.copytree(restored_docs, documents_dir())
    initialize_database()


def _enforce_retention(keep: int = 10) -> None:
    backups = sorted([item for item in backup_root().iterdir() if item.is_dir()], reverse=True)
    for stale in backups[keep:]:
        shutil.rmtree(stale)
