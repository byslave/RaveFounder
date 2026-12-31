from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.main import app
from app.pdf_extract import extract_pdf, extract_pdf_pages
from app.retrieval import chunks_from_pages, retrieve
from tests.conftest import _fontfile, write_sample_pdf


client = TestClient(app, base_url="http://127.0.0.1")


def _write_pdf(path: Path, pages: list[str]) -> Path:
    document = pymupdf.open()
    fontfile = _fontfile()
    for text in pages:
        page = document.new_page()
        if fontfile:
            page.insert_font(fontname="tr", fontfile=fontfile)
            page.insert_text((72, 72), text, fontsize=12, fontname="tr")
        else:
            page.insert_text((72, 72), text, fontsize=12)
    document.save(path)
    document.close()
    return path


def test_extraction_preserves_turkish_characters(sample_pdf: Path):
    pages = extract_pdf_pages(sample_pdf)
    joined = " ".join(page.text for page in pages)
    assert "Şirket" in joined
    assert "Kadıköy" in joined
    assert "çalışan" in joined


def test_empty_pages_are_reported_not_silently_dropped(tmp_path: Path):
    path = tmp_path / "bos-sayfa.pdf"
    document = pymupdf.open()
    first = document.new_page()
    first.insert_text((72, 72), "Birinci sayfada metin vardır.")
    document.new_page()
    document.save(path)
    document.close()

    result = extract_pdf(path)
    assert result.page_count == 2
    assert result.empty_pages == [2]
    assert result.pages[1].page == 2


def test_large_document_keeps_last_page_retrievable(tmp_path: Path):
    pages = [f"Sayfa {index} genel açıklama metnidir." for index in range(1, 25)]
    pages.append("Son sayfada özel denetim kodu LD-9041 olarak yazılmıştır.")
    path = _write_pdf(tmp_path / "buyuk.pdf", pages)
    extracted = extract_pdf_pages(path)
    assert [page.page for page in extracted] == list(range(1, 26))
    chunks = chunks_from_pages(extracted, document_id="doc", filename="buyuk.pdf")
    hits = retrieve("özel denetim kodu LD-9041", chunks, limit=3)
    assert hits
    assert hits[0].page == 25
    assert hits[0].filename == "buyuk.pdf"


def test_missing_model_returns_clear_error(monkeypatch):
    async def fake_status():
        return {"ollama_available": True, "model_available": False, "model": "qwen3:4b"}

    monkeypatch.setattr("app.ollama_client.get_ollama_status", fake_status)
    response = client.post("/chat", json={"message": "Merhaba"})
    assert response.status_code == 503
    assert "qwen3:4b" in response.json()["detail"]


def test_multiple_pdf_uploads_stay_separate(sample_pdf: Path, tmp_path: Path, monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "Belgede KDV oranı yüzde 20 olarak belirtilmiştir."

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)
    other = _write_pdf(
        tmp_path / "ikinci.pdf",
        ["Bu ikinci belgede yalnızca ofis içi not vardır. KDV oranı yazılmaz."],
    )

    with sample_pdf.open("rb") as handle:
        first = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    with other.open("rb") as handle:
        second = client.post("/documents", files={"file": ("ikinci.pdf", handle, "application/pdf")})
    assert first.status_code == 200
    assert second.status_code == 200

    listed = client.get("/documents")
    names = {item["filename"] for item in listed.json()["documents"]}
    assert names == {"ornek-belge.pdf", "ikinci.pdf"}

    answer = client.post("/ask", json={"question": "2025 yılı genel KDV oranı nedir?"})
    payload = answer.json()
    assert payload["sources"][0]["filename"] == "ornek-belge.pdf"
    assert payload["sources"][0]["page"] == 2
    assert "ikinci.pdf" not in payload["answer"]


def test_conflicting_documents_are_reported(tmp_path: Path, monkeypatch):
    async def fake_chat(messages, **_kwargs):
        raise AssertionError("çelişkide model çağrılmamalı")

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)
    first = _write_pdf(tmp_path / "kdv-a.pdf", ["Genel KDV oranı yüzde 20 olarak uygulanır."])
    second = _write_pdf(tmp_path / "kdv-b.pdf", ["Genel KDV oranı yüzde 18 olarak uygulanır."])
    with first.open("rb") as handle:
        client.post("/documents", files={"file": ("kdv-a.pdf", handle, "application/pdf")})
    with second.open("rb") as handle:
        client.post("/documents", files={"file": ("kdv-b.pdf", handle, "application/pdf")})

    answer = client.post("/ask", json={"question": "KDV oranı kaç?"})
    payload = answer.json()
    assert payload["conflict"] is True
    assert "çelişen" in payload["answer"]
    filenames = {source["filename"] for source in payload["sources"]}
    assert filenames == {"kdv-a.pdf", "kdv-b.pdf"}


def test_remove_document_and_reset_chat(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    deleted = client.delete(f"/documents/{document_id}")
    assert deleted.status_code == 200
    listed = client.get("/documents")
    assert listed.json()["documents"] == []
    reset = client.post("/chat/reset")
    assert reset.status_code == 200
