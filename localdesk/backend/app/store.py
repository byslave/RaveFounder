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
    empty_pages: list[int] = field(default_factory=list)
    ocr_pages: list[int] = field(default_factory=list)
    ocr_confidence: dict[int, float] = field(default_factory=dict)
    truncated: bool = False


class DocumentStore:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentRecord] = {}

    def add(
        self,
        filename: str,
        chunks: list[Chunk],
        pages: list[int],
        empty_pages: list[int] | None = None,
        truncated: bool = False,
        ocr_pages: list[int] | None = None,
    ) -> DocumentRecord:
        record = DocumentRecord(
            document_id=uuid.uuid4().hex,
            filename=filename,
            pages=pages,
            chunks=chunks,
            empty_pages=empty_pages or [],
            ocr_pages=ocr_pages or [],
            truncated=truncated,
        )
        self._documents[record.document_id] = record
        return record

    def get(self, document_id: str) -> DocumentRecord | None:
        return self._documents.get(document_id)

    def list(self) -> list[DocumentRecord]:
        return list(self._documents.values())

    def all_chunks(self) -> list[Chunk]:
        chunks: list[Chunk] = []
        for record in self._documents.values():
            chunks.extend(record.chunks)
        return chunks

    def delete(self, document_id: str) -> None:
        self._documents.pop(document_id, None)

    def clear(self) -> None:
        self._documents.clear()


store = DocumentStore()
