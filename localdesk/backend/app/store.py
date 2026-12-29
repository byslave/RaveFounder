from __future__ import annotations

from dataclasses import dataclass, field
import uuid

from app.retrieval import Chunk


@dataclass
class DocumentRecord:
    document_id: str
    filename: str
    pages: list[int]
    chunks: list[Chunk] = field(default_factory=list)


class DocumentStore:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentRecord] = {}

    def add(self, filename: str, chunks: list[Chunk], pages: list[int]) -> DocumentRecord:
        record = DocumentRecord(
            document_id=uuid.uuid4().hex,
            filename=filename,
            pages=pages,
            chunks=chunks,
        )
        self._documents[record.document_id] = record
        return record

    def get(self, document_id: str) -> DocumentRecord | None:
        return self._documents.get(document_id)

    def delete(self, document_id: str) -> None:
        self._documents.pop(document_id, None)

    def clear(self) -> None:
        self._documents.clear()


store = DocumentStore()
