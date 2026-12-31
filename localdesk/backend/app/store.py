from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import uuid

from app.db import get_connection, initialize_database, transaction, utc_now
from app.retrieval import Chunk


@dataclass
class DocumentRecord:
    document_id: str
    filename: str
    pages: list[int]
    chunks: list[Chunk] = field(default_factory=list)
    empty_pages: list[int] = field(default_factory=list)
    ocr_pages: list[int] = field(default_factory=list)
    ocr_confidence: dict[int, float] = field(default_factory=dict)
    truncated: bool = False
    stored_path: str = ""
    sha256: str = ""
    file_size: int = 0
    file_format: str = "pdf"
    status: str = "ready"
    error_message: str | None = None
    ocr_status: str = "not_needed"
    uploaded_at: str = ""
    processed_at: str | None = None
    missing_original: bool = False
    owner_id: str = ""
    visibility: str = "private"


class DocumentStore:
    def add(
        self,
        filename: str,
        chunks: list[Chunk],
        pages: list[int],
        empty_pages: list[int] | None = None,
        truncated: bool = False,
        ocr_pages: list[int] | None = None,
        stored_path: str = "",
        sha256: str = "",
        file_size: int = 0,
        file_format: str = "pdf",
        status: str = "ready",
        owner_id: str = "",
        visibility: str = "private",
    ) -> DocumentRecord:
        initialize_database()
        document_id = uuid.uuid4().hex
        now = utc_now()
        digest = sha256 or document_id
        with transaction() as connection:
            connection.execute(
                """
                INSERT INTO documents(
                    document_id, filename, stored_path, sha256, file_size, file_format, status,
                    page_count, empty_pages, ocr_pages, truncated, uploaded_at, processed_at, updated_at,
                    owner_id, visibility
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    filename,
                    stored_path,
                    digest,
                    file_size,
                    file_format,
                    status,
                    len(pages),
                    json.dumps(empty_pages or []),
                    json.dumps(ocr_pages or []),
                    int(truncated),
                    now,
                    now if status == "ready" else None,
                    now,
                    owner_id,
                    visibility,
                ),
            )
        record = self.get(document_id)
        if record is None:
            raise RuntimeError("Belge kaydı oluşturulamadı.")
        if chunks:
            self.replace_chunks(document_id, chunks)
            record = self.get(document_id) or record
        return record

    def get(self, document_id: str) -> DocumentRecord | None:
        initialize_database()
        row = get_connection().execute(
            "SELECT * FROM documents WHERE document_id = ?",
            (document_id,),
        ).fetchone()
        if row is None:
            return None
        return self._record_from_row(row)

    def get_by_hash(self, sha256: str) -> DocumentRecord | None:
        initialize_database()
        row = get_connection().execute(
            "SELECT * FROM documents WHERE sha256 = ?",
            (sha256,),
        ).fetchone()
        if row is None:
            return None
        return self._record_from_row(row)

    def list_all(self) -> list[DocumentRecord]:
        initialize_database()
        rows = get_connection().execute(
            "SELECT * FROM documents ORDER BY uploaded_at DESC, filename ASC"
        ).fetchall()
        return [self._record_from_row(row) for row in rows]

    def list(self) -> list[DocumentRecord]:
        from app.access import visible_documents
        from app.auth import current_user

        if current_user() is None:
            return self.list_all()
        return visible_documents()

    def all_chunks(self) -> list[Chunk]:
        chunks: list[Chunk] = []
        for record in self.list():
            if record.status == "ready" and not record.missing_original:
                chunks.extend(record.chunks)
        return chunks

    def replace_chunks(self, document_id: str, chunks: list[Chunk]) -> None:
        initialize_database()
        with transaction() as connection:
            connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            for index, chunk in enumerate(chunks, start=1):
                connection.execute(
                    """
                    INSERT INTO chunks(chunk_id, document_id, filename, page, chunk_index, text)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (chunk.chunk_id, document_id, chunk.filename, chunk.page, index, chunk.text),
                )
                if chunk.embedding:
                    connection.execute(
                        """
                        INSERT INTO embeddings(chunk_id, model, dims, vector_json)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            chunk.chunk_id,
                            "bge-m3",
                            len(chunk.embedding),
                            json.dumps(list(chunk.embedding)),
                        ),
                    )

    def replace_pages(self, document_id: str, pages: list[dict[str, object]]) -> None:
        initialize_database()
        with transaction() as connection:
            connection.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))
            for page in pages:
                connection.execute(
                    """
                    INSERT INTO pages(document_id, page, text, empty, source, ocr_confidence)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        document_id,
                        int(page["page"]),
                        str(page["text"]),
                        int(bool(page["empty"])),
                        str(page["source"]),
                        page.get("ocr_confidence"),
                    ),
                )

    def update_document(self, document_id: str, **fields: object) -> None:
        if not fields:
            return
        initialize_database()
        allowed = {
            "status",
            "error_message",
            "page_count",
            "empty_pages",
            "ocr_pages",
            "ocr_confidence",
            "ocr_status",
            "truncated",
            "extracted_chars",
            "processed_at",
            "filename",
            "stored_path",
        }
        if any(key not in allowed for key in fields):
            raise ValueError("Geçersiz belge alanı.")
        assignments = ", ".join(f"{key} = ?" for key in fields)
        values = list(fields.values())
        values.append(utc_now())
        values.append(document_id)
        with transaction() as connection:
            connection.execute(
                f"UPDATE documents SET {assignments}, updated_at = ? WHERE document_id = ?",
                values,
            )

    def delete(self, document_id: str) -> None:
        initialize_database()
        with transaction() as connection:
            connection.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))

    def clear(self) -> None:
        initialize_database()
        with transaction() as connection:
            connection.execute("DELETE FROM message_sources")
            connection.execute("DELETE FROM messages")
            connection.execute("DELETE FROM conversations")
            connection.execute("DELETE FROM embeddings")
            connection.execute("DELETE FROM chunks")
            connection.execute("DELETE FROM pages")
            connection.execute("DELETE FROM documents")
            connection.execute("DELETE FROM app_state")

    def mark_interrupted(self) -> int:
        initialize_database()
        with transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE documents
                SET status = 'failed', error_message = ?, updated_at = ?
                WHERE status IN ('uploaded', 'processing')
                """,
                ("İşlem yarıda kesildi. Belgeyi yeniden işleyin.", utc_now()),
            )
            return cursor.rowcount

    def _record_from_row(self, row) -> DocumentRecord:
        document_id = str(row["document_id"])
        chunk_rows = get_connection().execute(
            """
            SELECT c.chunk_id, c.page, c.text, c.filename, c.document_id, e.vector_json
            FROM chunks c
            LEFT JOIN embeddings e ON e.chunk_id = c.chunk_id
            WHERE c.document_id = ?
            ORDER BY c.page, c.chunk_index
            """,
            (document_id,),
        ).fetchall()
        chunks = []
        for chunk_row in chunk_rows:
            embedding = None
            if chunk_row["vector_json"]:
                embedding = tuple(float(value) for value in json.loads(chunk_row["vector_json"]))
            chunks.append(
                Chunk(
                    page=int(chunk_row["page"]),
                    text=str(chunk_row["text"]),
                    document_id=str(chunk_row["document_id"]),
                    filename=str(chunk_row["filename"]),
                    chunk_id=str(chunk_row["chunk_id"]),
                    embedding=embedding,
                )
            )
        page_rows = get_connection().execute(
            "SELECT page FROM pages WHERE document_id = ? ORDER BY page",
            (document_id,),
        ).fetchall()
        pages = [int(item["page"]) for item in page_rows] or list(range(1, int(row["page_count"]) + 1))
        stored_path = str(row["stored_path"] or "")
        missing_original = bool(stored_path) and not Path(stored_path).exists()
        confidence = json.loads(row["ocr_confidence"] or "{}")
        return DocumentRecord(
            document_id=document_id,
            filename=str(row["filename"]),
            pages=pages,
            chunks=chunks,
            empty_pages=json.loads(row["empty_pages"] or "[]"),
            ocr_pages=json.loads(row["ocr_pages"] or "[]"),
            ocr_confidence={int(key): float(value) for key, value in confidence.items()},
            truncated=bool(row["truncated"]),
            stored_path=stored_path,
            sha256=str(row["sha256"]),
            file_size=int(row["file_size"]),
            file_format=str(row["file_format"]),
            status=str(row["status"]),
            error_message=row["error_message"],
            ocr_status=str(row["ocr_status"]),
            uploaded_at=str(row["uploaded_at"]),
            processed_at=row["processed_at"],
            missing_original=missing_original,
            owner_id=str(row["owner_id"] or ""),
            visibility=str(row["visibility"] or "private"),
        )


store = DocumentStore()
