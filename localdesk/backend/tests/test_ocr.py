from pathlib import Path

import pymupdf

from app.ocr import tesseract_available
from app.pdf_extract import extract_pdf
from tests.conftest import _fontfile, write_sample_pdf


def _image_pdf(path: Path, text: str) -> Path:
    source = pymupdf.open()
    page = source.new_page()
    fontfile = _fontfile()
    if fontfile:
        page.insert_font(fontname="tr", fontfile=fontfile)
        page.insert_text((72, 72), text, fontsize=18, fontname="tr")
    else:
        page.insert_text((72, 72), text, fontsize=18)
    pixmap = page.get_pixmap(dpi=200)
    source.close()

    scanned = pymupdf.open()
    image_page = scanned.new_page(width=pixmap.width, height=pixmap.height)
    image_page.insert_image(image_page.rect, pixmap=pixmap)
    scanned.save(path)
    scanned.close()
    return path


def test_ocr_reads_scanned_turkish_page(tmp_path: Path):
    if not tesseract_available():
        raise AssertionError("Tesseract OCR bu test ortamında kurulu olmalıdır.")
    path = _image_pdf(tmp_path / "taranmis-kdv.pdf", "Genel KDV oranı yüzde 20 olarak uygulanır.")
    result = extract_pdf(path)
    assert result.ocr_used is True
    assert result.ocr_pages == [1]
    joined = " ".join(page.text for page in result.pages).lower()
    assert "kdv" in joined
    assert "20" in joined
    assert result.pages[0].ocr_confidence is None or result.pages[0].ocr_confidence >= 0


def test_digital_pdf_does_not_use_ocr(sample_pdf: Path):
    result = extract_pdf(sample_pdf)
    assert result.ocr_used is False
    assert result.ocr_pages == []
    assert all(page.source == "text" for page in result.pages)


def test_mixed_pdf_ocrs_only_image_page(tmp_path: Path):
    if not tesseract_available():
        raise AssertionError("Tesseract OCR bu test ortamında kurulu olmalıdır.")
    path = tmp_path / "karisik.pdf"
    document = pymupdf.open()
    text_page = document.new_page()
    text_page.insert_text((72, 72), "Birinci sayfada dijital metin vardır.")
    image_source = pymupdf.open()
    image_page = image_source.new_page()
    image_page.insert_text((72, 72), "Ikinci sayfada KDV orani yuzde 20 yazilidir.", fontsize=18)
    pixmap = image_page.get_pixmap(dpi=200)
    image_source.close()
    scanned = document.new_page(width=pixmap.width, height=pixmap.height)
    scanned.insert_image(scanned.rect, pixmap=pixmap)
    document.save(path)
    document.close()

    result = extract_pdf(path)
    assert result.page_count == 2
    assert result.pages[0].source == "text"
    assert result.ocr_pages == [2]
    assert "kdv" in result.pages[1].text.lower()
    assert "20" in result.pages[1].text
