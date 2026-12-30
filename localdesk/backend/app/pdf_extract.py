from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.config import INVALID_PDF_ERROR, MAX_EXTRACTED_CHARS, SCANNED_PDF_ERROR


class PdfExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class PageText:
    page: int
    text: str


def extract_pdf_pages(path: Path) -> list[PageText]:
    header = path.read_bytes()[:1024]
    if b"%PDF-" not in header:
        raise PdfExtractionError(INVALID_PDF_ERROR)

    try:
        document = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001 - untrusted PDF input
        raise PdfExtractionError(INVALID_PDF_ERROR) from exc

    pages: list[PageText] = []
    total_chars = 0
    try:
        for index, page in enumerate(document, start=1):
            text = page.get_text("text", sort=True) or ""
            if len(text.strip()) < 20:
                blocks = page.get_text("blocks", sort=True) or []
                block_text = "\n".join(
                    str(block[4]).strip()
                    for block in blocks
                    if len(block) > 4 and str(block[4]).strip()
                )
                if len(block_text) > len(text.strip()):
                    text = block_text
            cleaned = text.strip()
            total_chars += len(cleaned)
            if total_chars > MAX_EXTRACTED_CHARS:
                remaining = MAX_EXTRACTED_CHARS - (total_chars - len(cleaned))
                cleaned = cleaned[: max(remaining, 0)]
            pages.append(PageText(page=index, text=cleaned))
            if total_chars >= MAX_EXTRACTED_CHARS:
                break
    finally:
        document.close()

    if not any(page.text for page in pages):
        raise PdfExtractionError(SCANNED_PDF_ERROR)
    return pages
