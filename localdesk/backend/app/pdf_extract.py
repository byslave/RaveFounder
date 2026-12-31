from dataclasses import dataclass, field
from pathlib import Path
import re

import pymupdf

from app.config import (
    ENCRYPTED_PDF_ERROR,
    INVALID_PDF_ERROR,
    MAX_EXTRACTED_CHARS,
    MIN_PAGE_TEXT_CHARS,
    OCR_LANGUAGE_ERROR,
    OCR_UNAVAILABLE_ERROR,
    SCANNED_PDF_ERROR,
)
from app.ocr import OcrError, missing_ocr_languages, ocr_page, ocr_ready, tesseract_available


class PdfExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class PageText:
    page: int
    text: str
    empty: bool = False
    source: str = "text"
    ocr_confidence: float | None = None


@dataclass
class ExtractionResult:
    pages: list[PageText]
    empty_pages: list[int] = field(default_factory=list)
    ocr_pages: list[int] = field(default_factory=list)
    truncated: bool = False
    page_count: int = 0
    ocr_used: bool = False


_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")


def extract_pdf_pages(path: Path) -> list[PageText]:
    return extract_pdf(path).pages


def extract_pdf(path: Path) -> ExtractionResult:
    header = path.read_bytes()[:1024]
    if b"%PDF-" not in header:
        raise PdfExtractionError(INVALID_PDF_ERROR)

    try:
        document = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001 - untrusted PDF input
        raise PdfExtractionError(INVALID_PDF_ERROR) from exc

    if document.is_encrypted or document.needs_pass:
        document.close()
        raise PdfExtractionError(ENCRYPTED_PDF_ERROR)

    pages: list[PageText] = []
    empty_pages: list[int] = []
    ocr_pages: list[int] = []
    total_chars = 0
    truncated = False
    ocr_attempted = False
    try:
        page_count = document.page_count
        for index, page in enumerate(document, start=1):
            text = _extract_page_text(page)
            cleaned = _clean_text(text)
            source = "text"
            confidence = None
            if len(cleaned) < MIN_PAGE_TEXT_CHARS:
                ocr_attempted = True
                try:
                    ocr = ocr_page(page)
                    ocr_cleaned = _clean_text(ocr.text)
                    if len(ocr_cleaned) > len(cleaned):
                        cleaned = ocr_cleaned
                        source = "ocr"
                        confidence = ocr.confidence
                        ocr_pages.append(index)
                except OcrError as exc:
                    if not cleaned:
                        document.close()
                        raise PdfExtractionError(str(exc)) from exc
            empty = not cleaned
            if empty:
                empty_pages.append(index)
            if not truncated:
                total_chars += len(cleaned)
                if total_chars > MAX_EXTRACTED_CHARS:
                    remaining = MAX_EXTRACTED_CHARS - (total_chars - len(cleaned))
                    cleaned = cleaned[: max(remaining, 0)]
                    truncated = True
            elif cleaned:
                cleaned = ""
                truncated = True
            pages.append(
                PageText(
                    page=index,
                    text=cleaned,
                    empty=empty and not cleaned,
                    source=source,
                    ocr_confidence=confidence,
                )
            )
    finally:
        if not document.is_closed:
            document.close()

    if not any(page.text for page in pages):
        if ocr_attempted and not tesseract_available():
            raise PdfExtractionError(OCR_UNAVAILABLE_ERROR)
        if ocr_attempted and missing_ocr_languages():
            raise PdfExtractionError(OCR_LANGUAGE_ERROR)
        if ocr_attempted and not ocr_ready():
            raise PdfExtractionError(OCR_UNAVAILABLE_ERROR)
        raise PdfExtractionError(SCANNED_PDF_ERROR)
    return ExtractionResult(
        pages=pages,
        empty_pages=empty_pages,
        ocr_pages=ocr_pages,
        truncated=truncated,
        page_count=page_count,
        ocr_used=bool(ocr_pages),
    )


def _extract_page_text(page: pymupdf.Page) -> str:
    text = page.get_text("text", sort=True) or ""
    if len(text.strip()) >= MIN_PAGE_TEXT_CHARS:
        return text
    blocks = page.get_text("blocks", sort=True) or []
    block_text = "\n".join(
        str(block[4]).strip()
        for block in blocks
        if len(block) > 4 and str(block[4]).strip()
    )
    if len(block_text) > len(text.strip()):
        return block_text
    words = page.get_text("words", sort=True) or []
    word_text = " ".join(str(word[4]).strip() for word in words if len(word) > 4 and str(word[4]).strip())
    return word_text or text


def _clean_text(value: str) -> str:
    cleaned = value.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _SPACE_RE.sub(" ", cleaned)
    cleaned = _MULTI_NL_RE.sub("\n\n", cleaned)
    return cleaned.strip()
