from __future__ import annotations

from pathlib import Path

from app.config import MAX_EXTRACTED_CHARS
from app.pdf_extract import ExtractionResult, PageText, PdfExtractionError


class OfficeExtractionError(ValueError):
    pass


def extract_docx(path: Path) -> ExtractionResult:
    try:
        from docx import Document
    except ImportError as exc:
        raise OfficeExtractionError("Word dosyası okunamadı.") from exc
    try:
        document = Document(path)
    except Exception as exc:  # noqa: BLE001 - untrusted office input
        raise OfficeExtractionError("Word dosyası okunamadı.") from exc

    blocks: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            blocks.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))
    return _pages_from_blocks(blocks, empty_message="Word dosyasından metin çıkarılamadı.")


def extract_xlsx(path: Path) -> ExtractionResult:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise OfficeExtractionError("Excel dosyası okunamadı.") from exc
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - untrusted office input
        raise OfficeExtractionError("Excel dosyası okunamadı.") from exc

    pages: list[PageText] = []
    empty_pages: list[int] = []
    total_chars = 0
    truncated = False
    try:
        for index, sheet in enumerate(workbook.worksheets, start=1):
            rows: list[str] = [f"Sayfa: {sheet.title}"]
            for row in sheet.iter_rows(values_only=True):
                values = [str(value).strip() for value in row if value is not None and str(value).strip()]
                if values:
                    rows.append(" | ".join(values))
            text = "\n".join(rows).strip()
            empty = len(rows) <= 1
            if empty:
                empty_pages.append(index)
                text = ""
            if not truncated:
                total_chars += len(text)
                if total_chars > MAX_EXTRACTED_CHARS:
                    remaining = MAX_EXTRACTED_CHARS - (total_chars - len(text))
                    text = text[: max(remaining, 0)]
                    truncated = True
            elif text:
                text = ""
                truncated = True
            pages.append(PageText(page=index, text=text, empty=empty and not text, source="text"))
    finally:
        workbook.close()

    if not any(page.text for page in pages):
        raise OfficeExtractionError("Excel dosyasından metin çıkarılamadı.")
    return ExtractionResult(
        pages=pages,
        empty_pages=empty_pages,
        truncated=truncated,
        page_count=len(pages),
    )


def extract_office(path: Path, file_format: str) -> ExtractionResult:
    if file_format == "docx":
        return extract_docx(path)
    if file_format == "xlsx":
        return extract_xlsx(path)
    raise OfficeExtractionError("Desteklenmeyen ofis dosyası.")


def _pages_from_blocks(blocks: list[str], empty_message: str) -> ExtractionResult:
    text = "\n\n".join(blocks).strip()
    truncated = False
    if len(text) > MAX_EXTRACTED_CHARS:
        text = text[:MAX_EXTRACTED_CHARS]
        truncated = True
    if not text:
        raise OfficeExtractionError(empty_message)
    page = PageText(page=1, text=text, empty=False, source="text")
    return ExtractionResult(pages=[page], empty_pages=[], truncated=truncated, page_count=1)


# Keep PdfExtractionError imported for type checkers that share extraction errors.
_ = PdfExtractionError
