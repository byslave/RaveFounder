from pathlib import Path

from app.pdf_extract import extract_pdf_pages
from tests.conftest import write_sample_pdf


def test_extract_accepts_pdf_with_leading_bytes(tmp_path: Path):
    source = write_sample_pdf(tmp_path / "kaynak.pdf")
    padded = tmp_path / "padding.pdf"
    padded.write_bytes(b"\x00\x00" + source.read_bytes())
    pages = extract_pdf_pages(padded)
    assert pages[0].page == 1
    assert pages[1].text
