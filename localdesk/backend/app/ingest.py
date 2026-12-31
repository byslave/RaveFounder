from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import hashlib
import json
import logging
import shutil

from app.config import (
    DOCUMENTS_DIR_ERROR,
    EMBED_MODEL,
    INTERRUPTED_ERROR,
    MAX_UPLOAD_BYTES,
    MISSING_ORIGINAL_ERROR,
    documents_dir,
)
from app.db import utc_now
from app.office_extract import OfficeExtractionError, extract_office
from app.ollama_client import embed_texts
from app.pdf_extract import ExtractionResult, PdfExtractionError, extract_pdf
from app.retrieval import chunks_from_pages
from app.store import DocumentRecord, store


logger = logging.getLogger("localdesk.ingest")
ALLOWED_UPDATE_FIELDS = {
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
}


class IngestError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def detect_format(filename: str, header: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" or b"%PDF-" in header[:1024]:
        if b"%PDF-" not in header[:1024]:
            raise IngestError("Yalnızca geçerli PDF dosyaları yüklenebilir.")
        return "pdf"
    if suffix == ".docx" and header.startswith(b"PK"):
        return "docx"
    if suffix == ".xlsx" and header.startswith(b"PK"):
        return "xlsx"
    raise IngestError("Yalnızca PDF, Word (.docx) veya Excel (.xlsx) dosyaları yüklenebilir.")


def safe_stored_path(document_id: str, file_format: str) -> Path:
    root = documents_dir().resolve()
    target = (root / document_id / f"original.{file_format}").resolve()
    if root not in target.parents:
        raise IngestError(DOCUMENTS_DIR_ERROR)
    return target


async def process_document(document_id: str) -> DocumentRecord:
    record = store.get(document_id)
    if record is None:
        raise IngestError("Belge bulunamadı.")
    path = Path(record.stored_path)
    if not path.exists():
        store.update_document(
            document_id,
            status="failed",
            error_message=MISSING_ORIGINAL_ERROR,
        )
        failed = store.get(document_id)
        if failed is None:
            raise IngestError(MISSING_ORIGINAL_ERROR)
        return failed

    store.update_document(document_id, status="processing", error_message=None)
    logger.info("document_processing_started document_id=%s format=%s", document_id, record.file_format)
    try:
        extracted = _extract(path, record.file_format)
        store.replace_pages(
            document_id,
            [
                {
                    "page": page.page,
                    "text": page.text,
                    "empty": page.empty,
                    "source": page.source,
                    "ocr_confidence": page.ocr_confidence,
                }
                for page in extracted.pages
            ],
        )
        chunks = chunks_from_pages(
            extracted.pages,
            document_id=document_id,
            filename=record.filename,
        )
        vectors = await embed_texts([chunk.text for chunk in chunks]) if chunks else None
        if vectors and len(vectors) == len(chunks):
            chunks = [
                replace(chunk, embedding=tuple(vector))
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
        store.replace_chunks(document_id, chunks)
        confidences = {
            str(page.page): page.ocr_confidence
            for page in extracted.pages
            if page.ocr_confidence is not None
        }
        store.update_document(
            document_id,
            status="ready",
            error_message=None,
            page_count=len(extracted.pages),
            empty_pages=json.dumps(extracted.empty_pages),
            ocr_pages=json.dumps(extracted.ocr_pages),
            ocr_confidence=json.dumps(confidences),
            ocr_status="completed" if extracted.ocr_used else "not_needed",
            truncated=int(extracted.truncated),
            extracted_chars=sum(len(page.text) for page in extracted.pages),
            processed_at=utc_now(),
        )
        logger.info("document_processing_finished document_id=%s status=ready", document_id)
    except (PdfExtractionError, OfficeExtractionError, IngestError) as exc:
        store.update_document(document_id, status="failed", error_message=str(exc), processed_at=utc_now())
        logger.info("document_processing_finished document_id=%s status=failed", document_id)
    except Exception:
        store.update_document(
            document_id,
            status="failed",
            error_message="Belge işlenemedi.",
            processed_at=utc_now(),
        )
        logger.info("document_processing_finished document_id=%s status=failed", document_id)
        raise
    updated = store.get(document_id)
    if updated is None:
        raise IngestError("Belge kaydı kayboldu.")
    return updated


def delete_document_files(record: DocumentRecord) -> None:
    root = documents_dir().resolve()
    folder = (root / record.document_id).resolve()
    if root not in folder.parents and folder != root:
        raise IngestError(DOCUMENTS_DIR_ERROR)
    if folder.exists() and folder.is_dir():
        shutil.rmtree(folder)


def recover_interrupted_documents() -> int:
    return store.mark_interrupted()


def _extract(path: Path, file_format: str) -> ExtractionResult:
    if path.stat().st_size > MAX_UPLOAD_BYTES:
        raise IngestError("Dosya boyutu 15 MB sınırını aşıyor.")
    if file_format == "pdf":
        return extract_pdf(path)
    return extract_office(path, file_format)


_ = (EMBED_MODEL, INTERRUPTED_ERROR)
