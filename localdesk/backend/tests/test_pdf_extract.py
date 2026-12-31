from pathlib import Path

import pytest

from app.pdf_extract import PdfExtractionError, extract_pdf_pages


def test_extract_pdf_pages_preserves_page_numbers(sample_pdf: Path):
    pages = extract_pdf_pages(sample_pdf)
    assert [page.page for page in pages] == [1, 2, 3, 4, 5]
    assert "yüzde 20" in pages[1].text
    assert "Kadıköy" in pages[3].text


def test_extract_pdf_pages_rejects_scanned_pdf(scanned_pdf: Path):
    with pytest.raises(PdfExtractionError, match="okunabilir metin"):
        extract_pdf_pages(scanned_pdf)


def test_extract_pdf_pages_rejects_non_pdf(tmp_path: Path):
    fake = tmp_path / "notlar.txt"
    fake.write_text("bu bir pdf değil", encoding="utf-8")
    with pytest.raises(PdfExtractionError, match="PDF"):
        extract_pdf_pages(fake)
